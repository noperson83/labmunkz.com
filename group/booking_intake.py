from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from .models import Group, BookingInquiry


class IntakeForm(forms.ModelForm):
    class Meta:
        model = BookingInquiry
        fields = ['event_name', 'contact_name', 'reply_to', 'source', 'requested_date', 'venue', 'status', 'notes']
        labels = {'reply_to': 'Reply email or social handle', 'notes': 'Private notes'}
        widgets = {'requested_date': forms.DateInput(format='%Y-%m-%d', attrs={'type': 'date'}),
                   'notes': forms.Textarea(attrs={'rows': 5, 'maxlength': 4000})}


@never_cache
@login_required
@require_http_methods(['GET', 'POST'])
def booking_intake(request, pk, inquiry_id=None):
    user = request.user
    if not (user.is_active and (user.is_admin or (user.is_staff and user.group_id == pk))):
        raise PermissionDenied
    group = get_object_or_404(Group, pk=pk)
    inquiries = BookingInquiry.objects.filter(group=group)
    entry = get_object_or_404(inquiries, pk=inquiry_id) if inquiry_id else BookingInquiry(group=group)
    form = IntakeForm(request.POST if request.method == 'POST' else None, instance=entry)
    if request.method == 'POST' and form.is_valid():
        form.save()
        return redirect('group:booking-intake', pk=pk)
    return render(request, 'group_booking_intake.html', {'group': group, 'form': form,
        'editing': inquiry_id is not None, 'inquiries': inquiries.order_by('-created_at')[:50]})
