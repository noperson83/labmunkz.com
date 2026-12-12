from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace

from PIL import Image as PILImage
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase
from django.urls import reverse

from posts.forms import PostComposeForm
from posts.models import Image, Post


def photo(name='test.png'):
    data = BytesIO()
    PILImage.new('RGB', (80, 120), '#a36235').save(data, 'PNG')
    return SimpleUploadedFile(name, data.getvalue(), content_type='image/png')


class HomepageTests(TestCase):
    def setUp(self):
        self.owner = get_user_model().objects.create_user(email='owner@example.test', password='test-only')
        self.owner.is_active = True
        self.owner.stage_name = 'Test Artist'
        self.owner.save()
        self.other = get_user_model().objects.create_user(email='other@example.test', password='test-only')
        self.other.is_active = True
        self.other.save()
        self.home = reverse('home:home')

    def test_public_page_pinned_and_private_excluded(self):
        Post.objects.create(author=self.owner, text='Public test')
        Post.objects.create(author=self.owner, text='PRIVATE TEST', is_public=False)
        response = self.client.get(self.home)
        self.assertContains(response, 'Pinned post')
        self.assertContains(response, 'Public test')
        self.assertNotContains(response, 'PRIVATE TEST')
        self.assertContains(response, 'Log in to post')
        self.assertNotContains(response, 'id="composer"')
        self.assertIn('no-store', response.headers['Cache-Control'])

    def test_authenticated_composer_and_create_with_server_author(self):
        self.client.force_login(self.owner)
        self.assertContains(self.client.get(self.home), 'id="composer"')
        response = self.client.post(self.home, {'text': 'A new post', 'author': self.other.pk, 'is_public': 'false'})
        post = Post.objects.get()
        self.assertEqual(response.status_code, 302)
        self.assertEqual(post.author, self.owner)
        self.assertTrue(post.is_public)
        self.assertEqual(response.url, self.home + '#post-' + str(post.pk))

    def test_anonymous_cannot_publish(self):
        self.assertEqual(self.client.post(self.home, {'text': 'blocked'}).status_code, 302)
        self.assertFalse(Post.objects.exists())

    def test_inactive_author_cannot_save(self):
        self.owner.is_active = False
        self.owner.save()
        form = PostComposeForm({'text': 'Blocked'})
        self.assertTrue(form.is_valid())
        with self.assertRaises(ValidationError):
            form.save(self.owner)
        self.assertFalse(Post.objects.exists())

    def test_csrf_required(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        self.assertEqual(client.post(self.home, {'text': 'blocked'}).status_code, 403)
        self.assertFalse(Post.objects.exists())

    def test_empty_and_overlong_and_invalid_video_rejected(self):
        self.client.force_login(self.owner)
        for data in ({}, {'text': ' '}, {'text': 'a'*2001}, {'youtube_url': 'https://evilyoutube.com/watch?v=j638DFcmCI4'}, {'youtube_url': 'https://example.com/'}):
            self.assertEqual(self.client.post(self.home, data).status_code, 400)
        self.assertFalse(Post.objects.exists())

    def test_youtube_only_and_text_escaping(self):
        self.client.force_login(self.owner)
        self.assertEqual(self.client.post(self.home, {'youtube_url': 'https://youtu.be/j638DFcmCI4'}).status_code, 302)
        Post.objects.create(author=self.owner, text='<script>alert(1)</script>')
        response = self.client.get(self.home)
        self.assertContains(response, '&lt;script&gt;alert(1)&lt;/script&gt;')
        self.assertContains(response, 'www.youtube.com/embed/j638DFcmCI4')

    def test_multiple_images_preserve_bytes_safe_filename(self):
        self.client.force_login(self.owner)
        first = photo('../../unsafe.png')
        expected = first.read()
        first.seek(0)
        response = self.client.post(self.home, {'images': [first, photo('second.png')]})
        self.assertEqual(response.status_code, 302)
        post = Post.objects.get()
        self.assertEqual(post.images.count(), 2)
        saved = post.images.order_by('pk').first().image
        self.assertEqual(Path(saved.path).read_bytes(), expected)
        self.assertRegex(saved.name, r'uploads/posts/images/post-[0-9a-f]{32}\.png')

    def test_invalid_or_excess_images_rejected(self):
        self.client.force_login(self.owner)
        bad = SimpleUploadedFile('fake.jpg', b'not an image', content_type='image/jpeg')
        self.assertEqual(self.client.post(self.home, {'images': [photo(), bad]}).status_code, 400)
        self.assertEqual(self.client.post(self.home, {'images': [photo() for _ in range(5)]}).status_code, 400)
        self.assertFalse(Post.objects.exists())
        self.assertFalse(Image.objects.exists())

    def test_photo_size_limits(self):
        from posts.forms import PostImagesField
        for uploads in ([SimpleNamespace(size=11*1024*1024)], [SimpleNamespace(size=8*1024*1024) for _ in range(3)]):
            with self.assertRaises(ValidationError):
                PostImagesField().clean(uploads)

    def test_disk_guard_and_rate_limit(self):
        form = PostComposeForm({}, {'images': [photo()]})
        self.assertTrue(form.is_valid(), form.errors)
        with patch('posts.forms.shutil.disk_usage', return_value=SimpleNamespace(free=100)):
            with self.assertRaises(ValidationError):
                form.save(self.owner)
        self.assertFalse(Post.objects.exists())
        for index in range(10):
            Post.objects.create(author=self.owner, text=str(index))
        self.client.force_login(self.owner)
        response = self.client.post(self.home, {'text': 'eleventh'})
        self.assertContains(response, '10 posts this hour', status_code=400)
        self.assertEqual(Post.objects.count(), 10)

    def test_storage_cleanup_when_database_save_fails(self):
        form = PostComposeForm({}, {'images': [photo()]})
        self.assertTrue(form.is_valid(), form.errors)
        before = set(Path(settings.MEDIA_ROOT).rglob('*.png'))
        with patch('posts.models.Image.save', side_effect=RuntimeError('simulated failure')):
            with self.assertRaises(RuntimeError):
                form.save(self.owner)
        self.assertEqual(before, set(Path(settings.MEDIA_ROOT).rglob('*.png')))
        self.assertFalse(Post.objects.exists())

    def test_pagination_and_stable_post_link(self):
        oldest = Post.objects.create(author=self.owner, text='Oldest post')
        for index in range(13):
            Post.objects.create(author=self.owner, text='Newer ' + str(index))
        first = self.client.get(self.home)
        self.assertContains(first, 'Pinned post')
        self.assertNotContains(first, 'Oldest post')
        second = self.client.get(self.home, {'page': 2})
        self.assertContains(second, 'Oldest post')
        self.assertNotContains(second, 'Pinned post')
        self.assertContains(self.client.get(self.home, {'post': oldest.pk}), 'Oldest post')
        self.assertEqual(self.client.get(self.home, {'post': '9'*100}).status_code, 200)

    def test_remove_permissions_and_media_preserved(self):
        post = Post.objects.create(author=self.owner, text='To remove')
        image = Image.objects.create(author=self.owner, image=photo())
        post.images.add(image)
        url = reverse('posts:unpublish_post', args=[post.pk])
        self.assertEqual(self.client.post(url).status_code, 302)
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(url).status_code, 403)
        self.client.force_login(self.owner)
        self.assertEqual(self.client.get(url).status_code, 405)
        self.assertEqual(self.client.post(url).status_code, 302)
        post.refresh_from_db()
        self.assertFalse(post.is_public)
        self.assertTrue(Path(image.image.path).exists())
        self.assertEqual(post.images.count(), 1)

    def test_admin_can_remove(self):
        post = Post.objects.create(author=self.owner, text='Moderate')
        self.other.is_staff = self.other.is_admin = True
        self.other.save()
        self.client.force_login(self.other)
        self.assertEqual(self.client.post(reverse('posts:unpublish_post', args=[post.pk])).status_code, 302)
        post.refresh_from_db()
        self.assertFalse(post.is_public)

    def test_like_state(self):
        post = Post.objects.create(author=self.owner, text='Like test')
        self.client.force_login(self.other)
        url = reverse('posts:post_like', args=[post.pk])
        self.assertTrue(self.client.post(url).json()['liked'])
        self.assertContains(self.client.get(self.home), 'aria-pressed="true"')
        self.assertFalse(self.client.post(url).json()['liked'])
