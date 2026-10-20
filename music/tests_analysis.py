import hashlib
import io
import json
import subprocess
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import RequestFactory, SimpleTestCase
from django.template.loader import render_to_string

from music import audio_analysis, metadata
from music.analysis_worker import analyze_file


class Song:
    objects = MagicMock()

    def __init__(self, bpm=None, analyzed=False, waveform=None):
        self.pk = 65
        self.bpm = bpm
        self.analyzed = analyzed
        self.duration = 12 if analyzed else None
        self.rms_data = waveform
        self.audio_file = SimpleNamespace(name='songs/test.wav', path='/test.wav')


class AnalysisTests(SimpleTestCase):
    def setUp(self):
        Song.objects.reset_mock()
        Song.objects.filter.return_value.update.return_value = 1
        self.data = {'bpm': 120, 'duration': 12, 'rms_data': [0, 1, 0.5]}

    def test_waveform_template_uses_safe_json_and_escaped_title(self):
        song = SimpleNamespace(rms_data=[0, 1, 0.5], title='<script>bad</script>')
        rendered = render_to_string('music/song_analysis.html', {'music_detail': song})
        self.assertIn('type="application/json"', rendered)
        self.assertIn('[0, 1, 0.5]', rendered)
        self.assertIn('&lt;script&gt;bad&lt;/script&gt;', rendered)
        self.assertNotIn('<script>bad</script>', rendered)

    def test_waveform_template_stays_empty_until_analysis(self):
        rendered = render_to_string('music/song_analysis.html', {'music_detail': Song()})
        self.assertNotIn('<canvas', rendered)

    def test_original_audio_is_unchanged_and_click_tempo_is_estimated(self):
        import numpy as np
        import soundfile as sf

        rate = 11025
        samples = np.zeros(rate * 12, dtype=np.float32)
        for offset in range(0, len(samples) - 256, round(rate / 2)):
            samples[offset:offset + 256] = np.hanning(256)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'click.wav'
            sf.write(path, samples, rate)
            before = hashlib.sha256(path.read_bytes()).hexdigest()
            result = analyze_file(path)
            self.assertAlmostEqual(result['bpm'], 120, delta=5)
            self.assertAlmostEqual(result['duration'], 12, delta=0.01)
            self.assertLessEqual(len(result['rms_data']), 2001)
            self.assertEqual(before, hashlib.sha256(path.read_bytes()).hexdigest())

    def test_silence_does_not_invent_bpm_or_nan_waveform(self):
        import numpy as np
        import soundfile as sf

        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'silence.wav'
            sf.write(path, np.zeros(22050), 11025)
            result = analyze_file(path)
        self.assertIsNone(result['bpm'])
        self.assertTrue(all(value == 0 for value in result['rms_data']))
        json.dumps(result, allow_nan=False)

    def test_oversized_audio_is_rejected(self):
        import numpy as np

        with patch('librosa.load', return_value=(np.zeros(1201), 1)):
            with self.assertRaisesRegex(ValueError, '20 minutes'):
                analyze_file('/test.wav')

    @patch('music.audio_analysis.subprocess.run')
    def test_timeout_is_reported_without_saving(self, run):
        run.side_effect = subprocess.TimeoutExpired('analysis', 25)
        with self.assertRaises(audio_analysis.AnalysisFailed):
            audio_analysis.analyze_in_worker('/test.wav', timeout=25)
        Song.objects.filter.assert_not_called()

    @patch('music.audio_analysis.subprocess.run')
    def test_invalid_worker_results_are_rejected(self, run):
        run.return_value = SimpleNamespace(returncode=0, stdout='{"bpm": NaN, "duration": 12, "rms_data": [1]}')
        with self.assertRaises(audio_analysis.AnalysisFailed):
            audio_analysis.analyze_in_worker('/test.wav')

    def test_existing_bpm_is_preserved(self):
        song = Song(bpm=95)
        audio_analysis.save_analysis(song, self.data)
        self.assertEqual(song.bpm, 95)
        self.assertEqual(song.bpm2, '95.00')
        self.assertTrue(song.analyzed)

    def test_explicit_force_can_replace_bpm(self):
        song = Song(bpm=95)
        audio_analysis.save_analysis(song, self.data, force=True)
        self.assertEqual(song.bpm, 120)

    def test_concurrent_song_change_is_not_overwritten(self):
        Song.objects.filter.return_value.update.return_value = 0
        song = Song()
        with self.assertRaises(audio_analysis.AnalysisFailed):
            audio_analysis.save_analysis(song, self.data)
        self.assertFalse(song.analyzed)

    def request(self, staff=True, authenticated=True, method='post'):
        request = getattr(RequestFactory(), method)('/music/metadata/65/analyze-bpm/')
        request.user = SimpleNamespace(is_staff=staff, is_authenticated=authenticated)
        return request

    def test_anonymous_users_must_log_in(self):
        self.assertEqual(metadata.analyze_bpm(self.request(authenticated=False), 65).status_code, 302)

    def test_regular_users_are_forbidden(self):
        self.assertEqual(metadata.analyze_bpm(self.request(staff=False), 65).status_code, 403)

    def test_get_requests_cannot_start_analysis(self):
        self.assertEqual(metadata.analyze_bpm(self.request(method='get'), 65).status_code, 405)

    @patch('music.metadata.analyze_in_worker')
    @patch('music.metadata.get_object_or_404')
    def test_completed_song_returns_cached_result(self, get_song, worker):
        get_song.return_value = Song(bpm=95, analyzed=True, waveform=[0, 1])
        response = metadata.analyze_bpm(self.request(), 65)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(json.loads(response.content)['bpm'], 95)
        worker.assert_not_called()

    @patch('music.metadata.analysis_lock', side_effect=audio_analysis.AnalysisBusy('Busy'))
    @patch('music.metadata.get_object_or_404', return_value=Song())
    def test_busy_analysis_returns_conflict(self, get_song, lock):
        self.assertEqual(metadata.analyze_bpm(self.request(), 65).status_code, 409)

    @patch('music.management.commands.analyze_music.analysis_lock')
    @patch('music.management.commands.analyze_music.AudioFile')
    @patch('music.management.commands.analyze_music.analyze_in_worker')
    def test_rerun_skips_completed_songs(self, worker, model, lock):
        model.objects.order_by.return_value.iterator.return_value = [Song(bpm=95, analyzed=True, waveform=[1])]
        output = io.StringIO()
        call_command('analyze_music', stdout=output)
        self.assertIn('"skipped": 1', output.getvalue())
        worker.assert_not_called()

    @patch('music.management.commands.analyze_music.analysis_lock')
    @patch('music.management.commands.analyze_music.AudioFile')
    @patch('music.management.commands.analyze_music.analyze_in_worker', side_effect=audio_analysis.AnalysisFailed('Bad audio'))
    def test_failed_song_returns_nonzero_command_status(self, worker, model, lock):
        model.objects.order_by.return_value.iterator.return_value = [Song()]
        with self.assertRaises(CommandError):
            call_command('analyze_music', stdout=io.StringIO(), stderr=io.StringIO())
