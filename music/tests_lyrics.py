import json
from pathlib import Path
import subprocess
import uuid
from unittest.mock import patch
from django.conf import settings
from django.contrib.auth import get_user_model
from django.test import TestCase, Client
from django.urls import reverse
from django.utils import timezone
from .audio_editing import EditError, digest, private_path
from .lyrics import ensure_sheet, queue_job, validate_words, subtitles
from .models import AudioFile, LyricJob, LyricSheet


WORDS = [{'text': 'Private draft', 'start': .2, 'end': .8}, {'text': 'music', 'start': 1, 'end': 2}]


class LyricsTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        users = get_user_model()
        cls.owner = users.objects.create_user(email='lyric-owner@example.test', password='fictional-test-only')
        cls.other = users.objects.create_user(email='lyric-other@example.test', password='fictional-test-only')
        cls.staff = users.objects.create_user(email='lyric-staff@example.test', password='fictional-test-only')
        cls.staff.is_staff = cls.staff.is_admin = True
        for user in (cls.owner, cls.other, cls.staff):
            user.is_active = True
            user.save()
        Path(settings.MEDIA_ROOT).mkdir(parents=True, exist_ok=True)
        cls.source = Path(settings.MEDIA_ROOT) / 'lyric-test.mp3'
        subprocess.run(['ffmpeg', '-v', 'error', '-y', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=3', str(cls.source)], check=True)
        cls.audio = AudioFile.objects.create(title='Lyric test', artist='Fictional artist', munk=cls.owner,
                    up_date=timezone.now(), audio_file='lyric-test.mp3', duration=3)

    def setUp(self):
        self.client.force_login(self.owner)
        self.base = reverse('music:lyric-state', args=[self.audio.pk])

    def post(self, path, data):
        return self.client.post(self.base + path, json.dumps(data), content_type='application/json')

    def saved(self):
        response = self.post('save/', {'revision': 0, 'words': WORDS})
        self.assertEqual(response.status_code, 200, response.content)
        return LyricSheet.objects.get(audio=self.audio)

    def test_editor_permissions(self):
        self.assertEqual(self.client.get(self.base).status_code, 200)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.base).status_code, 403)
        self.assertEqual(self.post('save/', {'revision': 0, 'words': WORDS}).status_code, 403)
        self.client.force_login(self.staff)
        self.assertEqual(self.client.get(self.base).status_code, 200)
        self.client.logout()
        self.assertEqual(self.client.get(self.base).status_code, 302)

    def test_csrf_required(self):
        client = Client(enforce_csrf_checks=True)
        client.force_login(self.owner)
        self.assertEqual(client.post(self.base + 'save/', json.dumps({'revision': 0, 'words': WORDS}), content_type='application/json').status_code, 403)

    def test_private_save_publish_and_unpublish(self):
        self.saved()
        detail = reverse('music:music-detail', args=[self.audio.pk])
        self.client.logout()
        response = self.client.get(detail)
        self.assertEqual(response.status_code, 200)
        self.assertNotContains(response, 'Private draft')
        self.assertNotContains(response, 'id="lyricEditor"')
        self.client.force_login(self.owner)
        response = self.client.get(detail)
        self.assertContains(response, 'id="lyricEditor"')
        self.assertNotContains(response, 'id="stemToggle"')
        self.assertEqual(self.post('publish/', {'revision': 1, 'publish': True}).status_code, 200)
        self.client.logout()
        self.assertContains(self.client.get(detail), 'Private draft')
        self.client.force_login(self.owner)
        self.assertEqual(self.post('publish/', {'revision': 1, 'publish': False}).status_code, 200)
        self.assertEqual(LyricSheet.objects.get(audio=self.audio).words, WORDS)

    def test_revision_conflict_does_not_overwrite(self):
        self.saved()
        response = self.post('save/', {'revision': 0, 'words': []})
        self.assertEqual(response.status_code, 409)
        self.assertTrue(response.json()['conflict'])
        self.assertEqual(LyricSheet.objects.get(audio=self.audio).words, WORDS)

    def test_invalid_timing(self):
        for value in (float('nan'), float('inf'), -1, 4):
            with self.assertRaises(EditError):
                validate_words([{'text': 'test', 'start': value, 'end': 2}], 3)
        for rows in ([{'text': 'x', 'start': 0, 'end': .0001}], [{'text': 'x', 'start': 0, 'end': 2}, {'text': 'y', 'start': 1, 'end': 3}], [{'text': None, 'start': 0, 'end': 1}]):
            with self.assertRaises(EditError):
                validate_words(rows, 3)

    def test_subtitles_use_phrases_and_break_at_silence(self):
        words = WORDS + [{'text': '<next>', 'start': 4, 'end': 5}]
        srt = subtitles(words)
        self.assertIn('00:00:00,200 --> 00:00:02,000\nPrivate draft music', srt)
        self.assertIn('00:00:04,000 --> 00:00:05,000\n[next]', srt)
        self.assertEqual(srt.count(' --> '), 2)
        self.assertTrue(subtitles(words, True).startswith('WEBVTT'))

    def test_subtitles_limit_phrase_length(self):
        words = [{'text': 'word', 'start': i, 'end': i + .5} for i in range(10)]
        self.assertEqual(subtitles(words).count(' --> '), 2)
        self.assertEqual(subtitles([]), '')

    def test_exports_and_vocal_ranges_are_private(self):
        sheet = self.saved()
        private_path('test-vocal.mp3').write_bytes(self.source.read_bytes())
        sheet.vocals_path = 'test-vocal.mp3'
        sheet.save()
        self.assertContains(self.client.get(self.base + 'export/vtt/'), 'WEBVTT')
        self.assertContains(self.client.get(self.base + 'export/srt/'), '00:00:00,200')
        response = self.client.get(self.base + 'vocals/', HTTP_RANGE='bytes=0-9')
        self.assertEqual(response.status_code, 206)
        self.assertEqual(len(b''.join(response.streaming_content)), 10)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(self.base + 'export/json/').status_code, 403)
        self.assertEqual(self.client.get(self.base + 'vocals/').status_code, 403)

    def test_changed_source_preserves_draft(self):
        sheet = self.saved()
        sheet.source_hash = 'f' * 64
        sheet.save()
        response = self.post('save/', {'revision': 1, 'words': []})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(LyricSheet.objects.get(pk=sheet.pk).words, WORDS)

    @patch('music.lyrics.worker_online', return_value=False)
    def test_offline_processing_does_not_queue(self, mock):
        self.saved()
        response = self.post('jobs/', {'revision': 1, 'kind': 'transcribe'})
        self.assertEqual(response.status_code, 409)
        self.assertFalse(LyricJob.objects.exists())

    @patch('music.lyrics.worker_online', return_value=True)
    def test_queue_snapshot_and_limits(self, mock):
        self.saved()
        job = queue_job(self.audio, self.owner, 'transcribe', 1)
        self.assertEqual(job.words, WORDS)
        self.assertEqual(digest(private_path(job.source_path)), digest(self.source))
        with self.assertRaises(EditError):
            queue_job(self.audio, self.owner, 'transcribe', 1)
        self.assertEqual(LyricSheet.objects.get(audio=self.audio).words, WORDS)

    @patch('music.lyrics.worker_online', return_value=True)
    def test_karaoke_requires_stems(self, mock):
        self.saved()
        with self.assertRaises(EditError):
            queue_job(self.audio, self.owner, 'karaoke', 1)
        self.assertEqual(queue_job(self.audio, self.owner, 'teleprompter', 1).kind, 'teleprompter')
