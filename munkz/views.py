from django.shortcuts import render, get_object_or_404, redirect
from django.contrib.auth.decorators import login_required
from django.views.generic import DetailView, ListView, CreateView, UpdateView, DeleteView
from django.urls import reverse, reverse_lazy
from .models import ArtistProfile
from .forms import ArtistProfileForm, ArtistChangeForm, ArtistCreationForm, ArtistClockInForm, ArtistClockOutForm
from django.utils.timezone import now
from django.contrib.sites.shortcuts import get_current_site
from django.template.loader import render_to_string
from django.core.mail import send_mail
from django.contrib.auth.tokens import default_token_generator
from django.utils.http import urlsafe_base64_encode, urlsafe_base64_decode
from django.utils.encoding import force_bytes
from django.contrib.auth import get_user_model, logout
from django.contrib import messages
from django.db.models import Count, Q
from schedule.models import Calendar, Event
from posts.models import Post, Share
from group.models import Album, Group
from music.models import AudioFile
from music.profile_playlist import profile_playlist

def upcoming_events(request):
    events = Event.objects.filter(start__gte=now()).order_by("start")[:5]
    return render(request, "schedule/upcoming_events.html", {"events": events})

def activate_account(request, uidb64, token):
    User = get_user_model()
    try:
        uid = urlsafe_base64_decode(uidb64).decode()
        user = User.objects.get(pk=uid)
    except (TypeError, ValueError, OverflowError, User.DoesNotExist):
        user = None

    if user and default_token_generator.check_token(user, token):
        user.is_active = True
        user.save()
        messages.success(request, "Your account has been activated! You can now log in.")
        return redirect("login")
    else:
        messages.error(request, "Invalid activation link.")
        return redirect("signup")

def index(request):
    """
    View function for hr page of site.
    """
    template = 'base_hr.html'
    
    num_workers = ArtistProfile.objects.all().count()

    return render(
        request,
        template,
        context={
            'num_workers':num_workers
            },
    )

def register_artist(request):
    messages.info(request, "Public signup is closed. Contact Lab Munkz for account access.")
    return redirect("login")

def artist_logout(request):
    logout(request)
    return render(request, "registration/logged_out.html")

@login_required
def artist_dashboard(request):
    artist = request.user
    personal_calendar = Calendar.objects.get_or_create_calendar_for_object(
        artist,
        name=f"{artist.display_name()} Calendar",
    )
    fields_to_save = []
    if artist.calendar_id != personal_calendar.id:
        artist.calendar = personal_calendar
        fields_to_save.append("calendar")
    if not artist.has_calendar_access:
        artist.has_calendar_access = True
        fields_to_save.append("has_calendar_access")
    if fields_to_save:
        artist.save(update_fields=fields_to_save)

    profile_checks = [
        ("Stage name", artist.stage_name),
        ("Bio", artist.bio),
        ("Profile photo", artist.profile_pic),
        ("Cover photo", artist.cover_photo),
        ("Website", artist.website),
        ("Phone", artist.phone_number),
        ("Instagram", artist.instagram_url),
        ("YouTube", artist.youtube_url),
        ("Spotify", artist.spotify_url),
    ]
    completed_profile_items = sum(1 for _, value in profile_checks if value)
    profile_completion = round((completed_profile_items / len(profile_checks)) * 100)
    missing_profile_items = [label for label, value in profile_checks if not value]

    artist_post_stats = Post.objects.filter(author=artist).aggregate(
        post_count=Count("id", distinct=True),
        total_likes=Count("likes", distinct=True),
        total_comments=Count("comments", distinct=True),
    )
    artist_posts = Post.objects.filter(author=artist).prefetch_related("likes", "comments").order_by("-created_at")
    recent_posts = artist_posts[:5]
    post_count = artist_post_stats["post_count"]
    total_likes = artist_post_stats["total_likes"]
    total_comments = artist_post_stats["total_comments"]
    total_shares = Share.objects.filter(post__author=artist).count()

    upcoming_events = Event.objects.filter(
        Q(calendar=personal_calendar) |
        Q(creator=artist) |
        Q(lead=artist) |
        Q(artist=artist),
        start__gte=now(),
    ).distinct().order_by("start")[:5]

    context = {
        "artist": artist,
        "personal_calendar": personal_calendar,
        "calendar_url": personal_calendar.get_absolute_url(),
        "calendar_create_url": reverse("schedule:calendar_create_event", kwargs={"calendar_slug": personal_calendar.slug}),
        "profile_completion": profile_completion,
        "missing_profile_items": missing_profile_items,
        "post_count": post_count,
        "total_likes": total_likes,
        "total_comments": total_comments,
        "total_shares": total_shares,
        "recent_posts": recent_posts,
        "upcoming_events": upcoming_events,
        "public_profile_url": request.build_absolute_uri(reverse("munkz:artist-detail", args=[artist.id])),
    }
    return render(request, "dashboard.html", context)

@login_required
def edit_artist_profile(request):
    artist = request.user
    if request.method == "POST":
        form = ArtistChangeForm(request.POST, request.FILES, instance=artist)
        if form.is_valid():
            form.save()
            return redirect("munkz:artist-dashboard")
    else:
        form = ArtistChangeForm(instance=artist)
    return render(request, "edit_profile.html", {"form": form})

@login_required
def artist_edit(request, pk):
    """
    View function for editing the artist's profile.
    """
    artist = get_object_or_404(ArtistProfile, pk=pk)

    # Ensure the logged-in user is editing their own profile
    if request.user != artist:
        return redirect("munkz:artist-detail", id=artist.pk)

    if request.method == "POST":
        form = ArtistProfileForm(request.POST, request.FILES, instance=artist)
        if form.is_valid():
            form.save()
            return redirect("munkz:artist-detail", id=artist.pk)
    else:
        form = ArtistProfileForm(instance=artist)

    return render(request, "artist_edit.html", {"form": form, "artist": artist})

@login_required
def clock_in(request):
    artist = request.user
    if request.method == "POST":
        form = ArtistClockInForm(request.POST)
        if form.is_valid():
            artist.clock_in(now())
            return redirect("munkz:artist-dashboard")
    else:
        form = ArtistClockInForm()
    return render(request, "clock_in.html", {"form": form})


@login_required
def clock_out(request):
    artist = request.user
    if request.method == "POST":
        form = ArtistClockOutForm(request.POST)
        if form.is_valid():
            artist.clock_out(now())
            return redirect("munkz:artist-dashboard")
    else:
        form = ArtistClockOutForm()
    return render(request, "clock_out.html", {"form": form})


@login_required
def artist_calendar(request):
    artist = request.user
    events = artist.artistevent_set.all()
    return render(request, "artist_calendar.html", {"artist": artist, "events": events})


@login_required
def artist_task_list(request):
    artist = request.user
    tasks = artist.artisttask_set.all()
    return render(request, "artist_tasks.html", {"artist": artist, "tasks": tasks})

def artist_profile(request, pk):
    """
    View function for displaying the artist's public profile.
    """
    artist = get_object_or_404(ArtistProfile, pk=pk)
    return render(request, "artist_profile.html", {"artist": artist})


def _artist_credit_terms(artist):
    terms = []
    for value in (
        artist.stage_name,
        artist.first_name,
        artist.last_name,
        artist.display_name(),
    ):
        if not value:
            continue
        clean = value.strip()
        if len(clean) >= 4 or clean.lower() in {"dom"}:
            terms.append(clean)

    if artist.stage_name:
        for part in artist.stage_name.replace(".", " ").split():
            clean = part.strip()
            if len(clean) >= 4 or clean.lower() in {"dom"}:
                terms.append(clean)

    return sorted(set(terms), key=str.lower)


def _credited_track_filter(terms):
    query = Q()
    for term in terms:
        query |= Q(title__icontains=term) | Q(comment__icontains=term) | Q(discript__icontains=term)
    return query


def ArtistProfileView(request, id):
    template_name = 'artist_detail.html'
    artist_detail = get_object_or_404(ArtistProfile, id=id)
    artist_group = artist_detail.group
    credit_terms = _artist_credit_terms(artist_detail)
    credit_query = _credited_track_filter(credit_terms)
    credited_tracks = AudioFile.objects.none()
    if credit_terms:
        credited_tracks = AudioFile.objects.filter(credit_query, is_playlist_hidden=False).select_related("group_album", "group_album__group")

    if artist_group:
        groups = Group.objects.filter(pk=artist_group.pk)
        group_members = ArtistProfile.objects.filter(group=artist_group).order_by("stage_name", "first_name")
        album_filter = Q(group=artist_group)
        if credit_terms:
            album_filter |= Q(id__in=credited_tracks.exclude(group_album__isnull=True).values_list("group_album_id", flat=True))
        albums = Album.objects.filter(album_filter).prefetch_related("genre").distinct().order_by("-release_date", "title")
        track_filter = Q(group_album__group=artist_group)
        if credit_terms:
            track_filter |= credit_query
        tracks = AudioFile.objects.filter(track_filter, is_playlist_hidden=False).select_related("group_album", "group_album__group").distinct().order_by(
            "group_album__group__group_name",
            "group_album__release_date",
            "group_album__title",
            "track_number",
            "title",
        )
        calendars = []
        try:
            calendars.append(
                Calendar.objects.get_or_create_calendar_for_object(
                    artist_group,
                    name=f"{artist_group.group_name} Calendar",
                )
            )
        except Exception:
            calendars = []
    else:
        groups = Group.objects.all().order_by("group_name")
        group_members = ArtistProfile.objects.exclude(pk=artist_detail.pk).filter(group__isnull=False).order_by(
            "group__group_name",
            "stage_name",
            "first_name",
        )
        albums = Album.objects.select_related("group").prefetch_related("genre").order_by("-release_date", "title")
        tracks = AudioFile.objects.filter(is_playlist_hidden=False).select_related("group_album", "group_album__group").order_by(
            "group_album__group__group_name",
            "group_album__release_date",
            "track_number",
            "title",
        )
        calendars = [
            Calendar.objects.get_or_create_calendar_for_object(group, name=f"{group.group_name} Calendar")
            for group in groups
        ]

    calendar_ids = [calendar.id for calendar in calendars]
    public_events = Event.objects.filter(calendar_id__in=calendar_ids, visibility="public").order_by("start")
    upcoming_events = public_events.filter(start__gte=now())[:5]
    past_events = public_events.filter(start__lt=now()).order_by("-start")[:10]
    posts = Post.objects.filter(author=artist_detail).prefetch_related("likes", "comments").order_by("-created_at")
    attached = Q(munk=artist_detail)
    if artist_group:
        attached |= Q(group_album__group=artist_group)
    if credit_terms:
        attached |= credit_query
    hero_tracks = profile_playlist(AudioFile.objects.filter(attached, is_playlist_hidden=False).distinct())
    featured_tracks = tracks.exclude(audio_file="")[:8]
    stats = {
        "groups": groups.count(),
        "albums": albums.count(),
        "tracks": tracks.count(),
        "events": public_events.count(),
    }

    return render(
        request,
        template_name,
        context={
            'artist': artist_detail,
            'artist_group': artist_group,
            'groups': groups,
            'group_members': group_members,
            'albums': albums,
            'tracks': tracks,
            'featured_tracks': featured_tracks,
            'hero_tracks': hero_tracks,
            'public_events': public_events,
            'upcoming_events': upcoming_events,
            'past_events': past_events,
            'posts': posts,
            'stats': stats,
             }, 
    )

class ArtistView(DetailView):
    model = ArtistProfile
    template_name = "artist_detail.html"
    context_object_name = "artist"


class ArtistList(ListView):
    model = ArtistProfile
    template_name = "artist_list.html"
    context_object_name = "artists"
    ordering = ['first_name']


class ArtistCreate(CreateView):
    model = ArtistProfile
    form_class = ArtistProfileForm
    template_name = "artist_form.html"
    success_url = reverse_lazy("artist_dashboard")


class ArtistUpdate(UpdateView):
    model = ArtistProfile
    form_class = ArtistProfileForm
    template_name = "artist_form.html"
    success_url = reverse_lazy("artist_dashboard")


class ArtistDelete(DeleteView):
    model = ArtistProfile
    template_name = "artist_confirm_delete.html"
    success_url = reverse_lazy("artist_list")
