"""Isolated full-track analysis; never writes audio or connects to a service."""
import json
import math
import os
import sys

for variable in ('OPENBLAS_NUM_THREADS', 'OMP_NUM_THREADS', 'MKL_NUM_THREADS', 'NUMBA_NUM_THREADS'):
    os.environ[variable] = '1'

MAX_SECONDS = 1200
SAMPLE_RATE = 11025
HOP_LENGTH = 256


def analyze_file(path):
    import librosa
    import numpy as np

    # Downsample for rhythm analysis and bound memory even for oversized uploads.
    samples, rate = librosa.load(path, sr=SAMPLE_RATE, mono=True, duration=MAX_SECONDS + 1)
    duration = len(samples) / rate
    if duration < 1 or duration > MAX_SECONDS:
        raise ValueError('Analysis supports tracks between 1 second and 20 minutes.')
    if not np.isfinite(samples).all():
        raise ValueError('Audio contains non-finite samples.')
    onset = librosa.onset.onset_strength(
        y=samples, sr=rate, hop_length=HOP_LENGTH, n_fft=1024, n_mels=64
    )
    bpm = None
    if float(np.max(np.abs(samples))) > 1e-6 and np.count_nonzero(onset > 0.1) >= 4:
        tempo = librosa.feature.tempo(onset_envelope=onset, sr=rate, hop_length=HOP_LENGTH)
        value = float(np.asarray(tempo).reshape(-1)[0])
        if math.isfinite(value) and value > 0:
            bpm = round(value, 2)
    hop = max(512, math.ceil(len(samples) / 1999))
    rms = librosa.feature.rms(y=samples, frame_length=1024, hop_length=hop)[0]
    peak = float(rms.max())
    waveform = (rms / peak if peak > 0 else np.zeros_like(rms)).round(5).tolist()
    return {'bpm': bpm, 'duration': round(duration, 3), 'rms_data': waveform}


if __name__ == '__main__':
    try:
        os.nice(10)
        print(json.dumps(analyze_file(sys.argv[1]), allow_nan=False))
    except Exception as exc:
        print(str(exc), file=sys.stderr)
        raise SystemExit(1)
