import json
import math
import subprocess
import sys
from contextlib import contextmanager
from pathlib import Path

from django.conf import settings


class AnalysisBusy(Exception):
    pass


class AnalysisFailed(Exception):
    pass


@contextmanager
def analysis_lock():
    import fcntl

    with (Path(settings.BASE_DIR) / '.music-analysis.lock').open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise AnalysisBusy('Another song is being analyzed. Please try again shortly.') from exc
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def analyze_in_worker(path, timeout=180):
    try:
        result = subprocess.run(
            [sys.executable, '-m', 'music.analysis_worker', str(path)],
            cwd=settings.BASE_DIR, capture_output=True, text=True, timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        raise AnalysisFailed('Analysis timed out; no song data was changed.') from exc
    if result.returncode:
        raise AnalysisFailed('Audio could not be analyzed; no song data was changed.')
    try:
        data = json.loads(result.stdout)
        duration = float(data['duration'])
        bpm = data['bpm']
        waveform = data['rms_data']
        if not math.isfinite(duration) or not 1 <= duration <= 1200:
            raise ValueError('Invalid duration')
        if bpm is not None and (not math.isfinite(float(bpm)) or float(bpm) <= 0):
            raise ValueError('Invalid tempo')
        if not 1 <= len(waveform) <= 2001 or not all(math.isfinite(v) and 0 <= v <= 1 for v in waveform):
            raise ValueError('Invalid waveform')
    except (ValueError, TypeError, KeyError) as exc:
        raise AnalysisFailed('Analysis returned invalid measurements; nothing was saved.') from exc
    return {'bpm': bpm, 'duration': duration, 'rms_data': waveform}


def save_analysis(audio, data, force=False):
    # Preserve an existing artist/staff BPM unless a rescan was explicitly requested.
    bpm = data['bpm'] if force or not audio.bpm or audio.bpm <= 0 else audio.bpm
    changes = {'duration': data['duration'], 'rms_data': data['rms_data'], 'analyzed': True,
               'bpm': bpm, 'bpm2': f'{bpm:.2f}' if bpm else 'Unknown BPM'}
    updated = type(audio).objects.filter(
        pk=audio.pk, audio_file=audio.audio_file.name, bpm=audio.bpm, analyzed=audio.analyzed
    ).update(**changes)
    if not updated:
        raise AnalysisFailed('The song changed during analysis; please try again.')
    for field, value in changes.items():
        setattr(audio, field, value)


def has_analysis(audio):
    return bool(audio.analyzed and audio.duration and audio.duration > 0 and audio.rms_data)
