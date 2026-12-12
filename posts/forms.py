import shutil
from urllib.parse import urlparse
from uuid import uuid4

from django import forms
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone

from .models import Image, Post
from .templatetags.youtube_embed import _youtube_video_id


class MultipleImageInput(forms.ClearableFileInput):
    allow_multiple_selected = True


class PostImagesField(forms.ImageField):
    def clean(self, data, initial=None):
        uploads = data if isinstance(data, (list, tuple)) else ([data] if data else [])
        if len(uploads) > 4:
            raise ValidationError('Choose up to 4 photos.')
        if sum(upload.size for upload in uploads) > 20 * 1024 * 1024:
            raise ValidationError('Photos must total 20 MB or less.')
        result = []
        for upload in uploads:
            if upload.size > 10 * 1024 * 1024:
                raise ValidationError('Each photo must be 10 MB or less.')
            image = super().clean(upload, initial)
            if image.image.format not in {'JPEG', 'PNG', 'WEBP', 'GIF'}:
                raise ValidationError('Use JPG, PNG, WebP, or GIF photos.')
            if image.image.width * image.image.height > 24000000:
                raise ValidationError('Photos must be 24 megapixels or smaller.')
            result.append(image)
        return result


class PostComposeForm(forms.Form):
    text = forms.CharField(required=False, max_length=2000, strip=True,
        widget=forms.Textarea(attrs={'rows': 3, 'placeholder': "What's happening at the Lab?",
            'id': 'post-text', 'maxlength': 2000, 'aria-describedby': 'post-text-errors'}))
    images = PostImagesField(required=False, widget=MultipleImageInput(attrs={
        'id': 'post-images', 'accept': 'image/jpeg,image/png,image/webp,image/gif',
        'aria-describedby': 'post-images-errors photo-limits'}))
    youtube_url = forms.URLField(required=False, max_length=200, assume_scheme='https',
        widget=forms.URLInput(attrs={'id': 'post-youtube', 'placeholder': 'https://www.youtube.com/watch?v=...',
            'aria-describedby': 'post-youtube-errors'}))

    def clean_youtube_url(self):
        value = self.cleaned_data['youtube_url']
        if not value:
            return ''
        host = (urlparse(value).hostname or '').lower()
        if host not in {'youtu.be', 'youtube.com', 'www.youtube.com', 'm.youtube.com',
                        'youtube-nocookie.com', 'www.youtube-nocookie.com'} or not _youtube_video_id(value):
            raise ValidationError('Enter a valid YouTube video link.')
        return value

    def clean(self):
        cleaned = super().clean()
        if not self.errors and not any(cleaned.get(key) for key in ('text', 'images', 'youtube_url')):
            raise ValidationError('Add some text, a photo, or a YouTube video.')
        return cleaned

    def save(self, author):
        saved_files = []
        try:
            with transaction.atomic():
                author = get_user_model().objects.select_for_update().filter(pk=author.pk, is_active=True).first()
                if author is None:
                    raise ValidationError('Please sign in with an active account before posting.')
                if Post.objects.filter(author=author, created_at__gte=timezone.now()-timezone.timedelta(hours=1)).count() >= 10:
                    raise ValidationError('You have reached 10 posts this hour. Please try again later.')
                if self.cleaned_data['images'] and shutil.disk_usage(settings.MEDIA_ROOT).free < 1024**3:
                    raise ValidationError('Photo uploads are temporarily unavailable. You can still post text or a video link.')
                post = Post.objects.create(author=author, text=self.cleaned_data['text'],
                    youtube_url=self.cleaned_data['youtube_url'], is_public=True)
                for upload in self.cleaned_data['images']:
                    extension = {'JPEG': 'jpg', 'PNG': 'png', 'WEBP': 'webp', 'GIF': 'gif'}[upload.image.format]
                    image = Image(author=author)
                    # Keep the original image bytes, with a safe unique public filename.
                    image.image.save(f'post-{uuid4().hex}.{extension}', upload, save=False)
                    saved_files.append((image.image.storage, image.image.name))
                    image.save()
                    post.images.add(image)
                return post
        except Exception:
            for storage, name in saved_files:
                storage.delete(name)
            raise
