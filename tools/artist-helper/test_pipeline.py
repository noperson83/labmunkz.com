import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from lyric_pipeline import ass_document, duration, ffmpeg_path, normalize, render, timestamp


class PipelineTests(unittest.TestCase):
    def test_legacy_import(self):
        words = normalize([{'words': [{'word': ' Hello', 'start': 1, 'end': 2}]}])
        self.assertEqual(words, [{'text': 'Hello', 'start': 1.0, 'end': 2.0}])

    def test_invalid_timings(self):
        for start, end in [(2, 1), (float('nan'), 2), (0, .00001)]:
            with self.assertRaises(ValueError):
                normalize({'words': [{'text': 'hello', 'start': start, 'end': end}]}, 3)

    def test_ass_has_karaoke_and_safe_text(self):
        result = ass_document([{'text': '{hello}\\n', 'start': 1, 'end': 2}, {'text': 'music', 'start': 2.5, 'end': 3}])
        self.assertIn('{\\kf100}', result)
        self.assertIn('{\\k50}', result)
        self.assertNotIn('{hello}', result)
        self.assertEqual(timestamp(3661.23, True), '1:01:01.23')

    def test_real_mp4_render_and_no_overwrite(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            audio, words, video = folder/'audio.wav', folder/'words.json', folder/'render.mp4'
            subprocess.run([ffmpeg_path(), '-v', 'error', '-f', 'lavfi', '-i', 'sine=frequency=440:duration=3', str(audio)], check=True)
            original = audio.read_bytes()
            words.write_text(json.dumps({'words': [{'text': 'Lab Munkz', 'start': .2, 'end': 1.4}, {'text': 'Network', 'start': 1.6, 'end': 2.8}]}))
            render(words, audio, video)
            self.assertGreater(video.stat().st_size, 10000)
            self.assertAlmostEqual(duration(video), 3, delta=.1)
            self.assertEqual(audio.read_bytes(), original)
            with self.assertRaises(FileExistsError):
                render(words, audio, video)


if __name__ == '__main__':
    unittest.main()
