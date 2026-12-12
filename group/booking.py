import calendar
import re
from datetime import date, datetime, timedelta, time
from urllib.parse import urlencode, urlsplit

from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views.decorators.http import require_http_methods
from schedule.models import Calendar

from .models import Group, GroupBooking


class SettingsForm(forms.Form):
    enabled = forms.BooleanField(required=False, label='Publish booking page')
    method = forms.ChoiceField(choices=[('instagram', 'Group Instagram'), ('email', 'Email'), ('form', 'External booking form')])
    email = forms.EmailField(required=False, label='Booking email')
    url = forms.URLField(required=False, label='External form URL')
    dates = forms.CharField(required=False, widget=forms.Textarea(attrs={'rows': 5}), label='Open dates (YYYY-MM-DD, one per line)')

    def clean(self):
        data = super().clean()
        if data.get('method') == 'email' and not data.get('email'):
            self.add_error('email', 'Enter a booking email.')
        if data.get('method') == 'form' and urlsplit(data.get('url') or '').scheme != 'https':
            self.add_error('url', 'Enter a secure HTTPS booking form URL.')
        try:
            dates = sorted({date.fromisoformat(d).isoformat() for d in data.get('dates', '').split()})
            if len(dates) > 366: raise ValueError
            data['dates'] = dates
        except ValueError:
            self.add_error('dates', 'Enter up to 366 dates in YYYY-MM-DD format.')
        return data


class InquiryForm(forms.Form):
    name = forms.CharField(max_length=100)
    email = forms.EmailField(label='Reply email')
    show_date = forms.DateField(widget=forms.DateInput(attrs={'type': 'date'}), label='Requested date')
    location = forms.CharField(max_length=150, label='Venue and city')
    details = forms.CharField(max_length=1000, widget=forms.Textarea(attrs={'rows': 4}), label='Event details')


def destination(group, settings):
    if settings.method == 'instagram':
        url = urlsplit(group.instagram_url)
        handle = url.path.strip('/')
        if url.scheme == 'https' and url.hostname in ('www.instagram.com', 'instagram.com') and re.fullmatch(r'[\w.]{1,30}', handle, re.ASCII):
            return f'https://ig.me/m/{handle}'
    elif settings.method == 'email' and settings.email:
        return f'mailto:{settings.email}'
    elif settings.method == 'form' and urlsplit(settings.url).scheme == 'https':
        return settings.url
    return ''


@login_required
@require_http_methods(['GET', 'POST'])
def manage_booking(request, pk):
    group = get_object_or_404(Group, pk=pk)
    user = request.user
    if not (user.is_active and (user.is_admin or (user.is_staff and user.group_id == pk))):
        raise PermissionDenied
    config = GroupBooking.objects.filter(group=group).first() or GroupBooking(group=group)
    form = SettingsForm(request.POST if request.method == 'POST' else None, initial={
        'enabled': config.enabled, 'method': config.method, 'email': config.email,
        'url': config.url, 'dates': '\n'.join(config.open_dates),
    })
    if request.method == 'POST' and form.is_valid():
        values = form.cleaned_data
        proposed = GroupBooking(group=group, enabled=values['enabled'], method=values['method'], email=values['email'], url=values['url'], open_dates=values['dates'])
        if proposed.enabled and not destination(group, proposed):
            form.add_error('method', 'Set a valid contact before publishing.')
        else:
            GroupBooking.objects.update_or_create(group=group, defaults={k: getattr(proposed, k) for k in ('enabled','method','email','url','open_dates')})
            return redirect('group:manage-booking', pk=pk)
    return render(request, 'group_booking_settings.html', {'group':group,'form':form,'config':config})


def occupied_days(group, start, stop):
    try:
        cal = Calendar.objects.get_calendar_for_object(group)
    except Calendar.DoesNotExist:
        return {}
    lo, hi = [timezone.make_aware(datetime.combine(d, time.min)) for d in (start, stop)]
    occupied = {}
    for event in cal.events.filter(start__lt=hi, end__gt=lo):
        day = max(start, timezone.localdate(event.start))
        end = min(stop, timezone.localdate(event.end - timedelta(microseconds=1)) + timedelta(days=1))
        while day < end:
            occupied.setdefault(day, [])
            if event.visibility == 'public': occupied[day].append(event.title)
            day += timedelta(days=1)
    return occupied


@require_http_methods(['GET', 'POST'])
def booking(request, pk):
    config = get_object_or_404(GroupBooking.objects.select_related('group'), group_id=pk, enabled=True)
    group = config.group
    contact = destination(group, config)
    today = timezone.localdate()
    current = today.replace(day=1)
    history_start = (current - timedelta(days=730)).replace(day=1)
    try:
        month = date.fromisoformat(request.GET.get('month', '') + '-01')
        if not history_start <= month <= current + timedelta(days=730): month = current
    except ValueError:
        month = current
    next_month = (month.replace(day=28) + timedelta(days=4)).replace(day=1)
    previous = (month - timedelta(days=1)).replace(day=1)
    occupied = occupied_days(group, month, next_month)
    openings = set(config.open_dates)
    weeks = [[{'day':d,'in_month':d.month==month.month,'titles':occupied.get(d,[]),
               'state':'Booked' if occupied.get(d) else 'Unavailable' if d in occupied else 'Open' if d >= today and d.isoformat() in openings else ''}
              for d in week] for week in calendar.Calendar(firstweekday=6).monthdatescalendar(month.year, month.month)]
    form = InquiryForm(request.POST if request.method=='POST' else None)
    message = ''
    if request.method=='POST' and form.is_valid():
        d = form.cleaned_data
        requested = d['show_date']
        if requested < today or requested > today + timedelta(days=730):
            form.add_error('show_date','Choose a date within the next two years.')
        elif requested in occupied_days(group, requested, requested + timedelta(days=1)):
            form.add_error('show_date','That date is unavailable. Please choose another date.')
        elif contact:
            message = f"Booking inquiry for {group.group_name}\nName: {d['name']}\nReply email: {d['email']}\nDate: {requested}\nVenue and city: {d['location']}\n\n{d['details']}"
            if config.method == 'email':
                contact += '?' + urlencode({'subject':f'Booking inquiry for {group.group_name}', 'body':message}).replace('+','%20')
    return render(request, 'group_booking.html', {'group':group,'config':config,'month':month,'history':month<current,'previous':previous if previous>=history_start else None,'next_month':next_month if next_month<=current+timedelta(days=730) else None,'weeks':weeks,'form':form,'contact':contact,'message':message})
