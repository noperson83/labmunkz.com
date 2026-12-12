from django.shortcuts import render, redirect
from munkz.models import ArtistProfile
from music.models import AudioFile

from django.contrib import messages
from .forms import SubscriberForm, ContactForm

from django.core.mail import send_mail, BadHeaderError
from django.http import HttpResponse

from .models import Subscriber
from django.contrib.admin.views.decorators import staff_member_required
from .utils import send_mailing_list_email  # Import your utility function

from posts.models import Post, Like
from posts.forms import PostComposeForm
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied, ValidationError
from django.core.paginator import Paginator
from django.db.models import Count, Q
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_http_methods

@never_cache
@ensure_csrf_cookie
@require_http_methods(['GET', 'POST'])
def index(request):
    template_name = 'index.html'
    post_form = PostComposeForm()
    response_status = 200
    if request.method == 'POST':
        if not request.user.is_authenticated:
            return redirect_to_login(reverse('home:home'))
        if not request.user.is_active:
            raise PermissionDenied
        post_form = PostComposeForm(request.POST, request.FILES)
        if post_form.is_valid():
            try:
                published = post_form.save(request.user)
            except ValidationError as error:
                post_form.add_error(None, error)
            else:
                messages.success(request, 'Your post is live.')
                return redirect(reverse('home:home') + f'#post-{published.pk}')
        response_status = 400

    public_posts = (
        Post.objects.filter(is_public=True)
        .select_related("author", "video", "audio")
        .prefetch_related("images")
        .annotate(reaction_count=Count('likes', distinct=True), reply_count=Count('comments', distinct=True))
        .order_by("-created_at", "-pk")
    )
    page_number = request.GET.get('page')
    post_id = request.GET.get('post', '')
    if post_id.isdigit() and len(post_id) < 19:
        target = public_posts.filter(pk=int(post_id)).first()
        if target:
            newer = public_posts.filter(Q(created_at__gt=target.created_at) | Q(created_at=target.created_at, pk__gt=target.pk)).count()
            page_number = newer // 12 + 1
    posts_page = Paginator(public_posts, 12).get_page(page_number)
    posts = list(posts_page.object_list)
    liked_ids = set()
    if request.user.is_authenticated:
        liked_ids = set(Like.objects.filter(user=request.user, post__in=posts).values_list('post_id', flat=True))
    elif request.session.session_key:
        liked_ids = set(Like.objects.filter(anon_id=request.session.session_key, post__in=posts).values_list('post_id', flat=True))
    admin = request.user.is_authenticated and request.user.is_staff and request.user.has_perm('posts.change_post')
    for post in posts:
        post.viewer_liked = post.pk in liked_ids
        post.viewer_can_manage = request.user.is_authenticated and request.user.is_active and (post.author_id == request.user.pk or admin)
    artistprofile_detail = ArtistProfile.objects.filter(id=request.user.id)
    doll_hair = (
        AudioFile.objects.filter(group_album=1, is_playlist_hidden=False)
        .select_related("group_album", "group_album__group")
        .order_by('track_number')
    )

    return render(
                request,
                template_name,
                context={
                'artistprofile_detail':artistprofile_detail,
                'doll_hair':doll_hair,
                "posts": posts,
                'posts_page': posts_page,
                'post_form': post_form,
                'show_pinned': posts_page.number == 1,
                },
                status=response_status,
        )   

def subscribe(request):
    if request.method == "POST":
        form = SubscriberForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, "Thank you for subscribing!")
            return redirect('home:subscribe')
    else:
        form = SubscriberForm()
    return render(request, 'subscribe.html', {'form': form})

def contactView(request):
    if request.method == 'GET':
        form = ContactForm()
    else:
        form = ContactForm(request.POST)
        if form.is_valid():
            subject = form.cleaned_data['subject']
            from_email = form.cleaned_data['from_email']
            message = form.cleaned_data['message']
            try:
                send_mail(subject, message, from_email, ['labmunkzink@gmail.com'])
            except BadHeaderError:
                return HttpResponse('Invalid header found.')
            return redirect('success')
    return render(request, "email.html", {'form': form})

def successView(request):
    return HttpResponse('Success! Thank you for your message.')

@staff_member_required
def send_newsletter(request):
    if request.method == "POST":
        subject = request.POST.get("subject")
        message = request.POST.get("message")
        send_mailing_list_email(subject, message)
        messages.success(request, "Newsletter sent successfully.")
        return redirect('send_newsletter')
    return render(request, 'send_newsletter.html')

def unsubscribe(request, email):
    try:
        subscriber = Subscriber.objects.get(email=email)
        subscriber.delete()
        messages.success(request, "You have been unsubscribed.")
    except Subscriber.DoesNotExist:
        messages.error(request, "Email not found.")
    return redirect('home:home')

def easter_egg(request):
    """Render the playful easter egg page."""
    return render(request, "home/easter_egg.html")

def bpmmunkz_pulse(request):
    """Render the BPM Munkz Pulse product page."""
    return render(request, "home/bpmmunkz_pulse.html")

def bpmmunkz_pulse_privacy(request):
    """Render the BPM Munkz Pulse privacy policy."""
    return render(request, "home/bpmmunkz_pulse_privacy.html")

def munkz_fidget_toy(request):
    """Render the Munkz Fidget Toy product page."""
    return render(request, "home/munkz_fidget_toy.html")

def munkz_fidget_toy_privacy(request):
    """Render the Munkz Fidget Toy privacy policy."""
    return render(request, "home/munkz_fidget_toy_privacy.html")


def quvoretro(request):
    """Render the QuvoRetro product page."""
    return render(request, "home/quvoretro.html")


def quvoretro_privacy(request):
    """Render the QuvoRetro privacy policy."""
    return render(request, "home/quvoretro_privacy.html")
