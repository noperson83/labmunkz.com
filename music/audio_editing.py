"""Private manual audio drafts. FFmpeg handles decoding, effects, and encoding."""
from contextlib import contextmanager
from copy import deepcopy
import hashlib
import json
import math
import os
import re
from pathlib import Path
import shutil
import subprocess
import tempfile
import time
import wave

from django.conf import settings
from django.db import DatabaseError, transaction
from django.utils import timezone
from django.utils.text import get_valid_filename
from .models import AudioEdit, AudioFile, Stem

RATE = 44100
MAX_BYTES = 100 * 1024 * 1024
EFFECTS = {'bleep', 'low_bleep', 'reverse', 'mute', 'noise', 'custom'}


class EditError(Exception):
    pass


def edited_filename(audio):
    title = str(audio.title or 'Song').strip()
    title = re.sub(r'(?i)(?:\s*-\s*edited)+$', '', title)
    try:
        stem = get_valid_filename(title).strip(' .') or 'Song'
    except Exception:
        stem = 'Song'
    stem = stem[:64].encode('utf-8')[:160].decode('utf-8', errors='ignore').rstrip(' .')
    return f'{stem or "Song"} - Edited.mp3'


def private_root():
    root = Path(getattr(settings, 'AUDIO_EDIT_ROOT', '/var/lib/labmunkz/audio-edits')).resolve()
    if root.is_relative_to(Path(settings.MEDIA_ROOT).resolve()) or root.is_relative_to(Path(settings.BASE_DIR).resolve()):
        raise EditError('Private audio storage must be outside the website directory.')
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    return root


def private_path(name):
    root = private_root()
    path = (root / name).resolve()
    if not name or not path.is_relative_to(root) or path == root:
        raise EditError('Invalid private audio path.')
    return path


def media_path(name):
    root = Path(settings.MEDIA_ROOT).resolve()
    path = root / name
    if not name or Path(name).is_absolute() or not path.resolve().is_relative_to(root):
        raise EditError('Invalid public audio path.')
    return path


def digest(path):
    with open(path, 'rb') as handle:
        return hashlib.file_digest(handle, 'sha256').hexdigest()


@contextmanager
def edit_lock(name):
    import fcntl
    with (private_root() / (name + '.lock')).open('a') as handle:
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise EditError('Another edit is in progress. Please try again shortly.') from exc
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def room_required():
    if shutil.disk_usage(private_root()).free < 1024 ** 3:
        raise EditError('Audio editing is paused until more storage is available.')


def ffmpeg(args, timeout=90):
    try:
        subprocess.run(['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y',
                        '-threads', '1', '-filter_threads', '1', *map(str, args)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=timeout)
    except (subprocess.SubprocessError, OSError) as exc:
        raise EditError('Audio processing failed or timed out. The published song was not changed.') from exc


def probe(path, limit=1200):
    try:
        result = subprocess.run(['ffprobe', '-v', 'error', '-protocol_whitelist', 'file,pipe',
            '-show_entries', 'format=duration,format_name:stream=codec_type', '-of', 'json', str(path)],
            check=True, capture_output=True, timeout=15)
        info = json.loads(result.stdout)
        duration = float(info['format']['duration'])
        if not set(info['format']['format_name'].split(',')).intersection({'mp3', 'wav', 'ogg', 'mov', 'mp4', 'm4a', 'flac'}):
            raise ValueError('Unsupported audio container')
        if not math.isfinite(duration) or not 0.02 <= duration <= limit:
            raise ValueError()
        if not any(s['codec_type'] == 'audio' for s in info['streams']):
            raise ValueError()
        return duration
    except (subprocess.SubprocessError, ValueError, KeyError, OSError) as exc:
        raise EditError('Use a valid audio file within the duration limit.') from exc


def validate_regions(value, duration, has_sample=False):
    if not isinstance(value, list) or not 1 <= len(value) <= 80:
        raise EditError('Choose between 1 and 80 sections.')
    result = []
    for item in value:
        try:
            start, end, gain = float(item['start']), float(item['end']), float(item.get('gain', 0.6))
            effect = item['effect']
            if not all(math.isfinite(v) for v in (start, end, gain)):
                raise ValueError()
            if not 0 <= start < end <= duration + 0.001 or not 0.02 <= end - start <= 30 or not 0 <= gain <= 1:
                raise ValueError()
            if effect not in EFFECTS or (effect == 'custom' and not has_sample):
                raise ValueError()
        except (ValueError, TypeError, KeyError) as exc:
            raise EditError('Each section needs valid times, an effect, and a level. Custom effects need a sound file.') from exc
        result.append({'start': round(start, 6), 'end': round(min(end, duration), 6), 'effect': effect, 'gain': gain})
    result.sort(key=lambda r: r['start'])
    if any(b['start'] < a['end'] for a, b in zip(result, result[1:])):
        raise EditError('Sections cannot overlap.')
    return result


def snapshot(source, song_id):
    if source.stat().st_size > MAX_BYTES:
        raise EditError('The song exceeds the 100 MB editing limit.')
    source_hash = digest(source)
    name = f'sources/{song_id}/{source_hash}.mp3'
    target = private_path(name)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if not target.exists():
        with tempfile.NamedTemporaryFile(dir=target.parent, delete=False) as temp:
            temp_name = Path(temp.name)
        try:
            shutil.copyfile(source, temp_name)
            if digest(temp_name) != source_hash or digest(source) != source_hash:
                raise EditError('The source changed. Reload the editor before trying again.')
            os.chmod(temp_name, 0o600)
            os.replace(temp_name, target)
        finally:
            temp_name.unlink(missing_ok=True)
    if digest(target) != source_hash:
        raise EditError('Private source verification failed.')
    return name, source_hash


def create_draft(audio, user, regions, upload=None, expected_name=None):
    room_required()
    with edit_lock('submit'):
        audio.refresh_from_db()
        if expected_name != audio.audio_file.name:
            raise EditError('The published song changed. Reload the editor.')
        if AudioEdit.objects.filter(status__in=['queued', 'rendering', 'publishing']).count() >= 3:
            raise EditError('The render queue is full. Please wait for the current edits.')
        daily_limit = 50 if user.is_staff and user.has_perm('music.change_audiofile') else 10
        if AudioEdit.objects.filter(created_by=user, created_at__gte=timezone.now()-timezone.timedelta(days=1)).count() >= daily_limit:
            raise EditError('The daily preview limit has been reached.')
        source = media_path(audio.audio_file.name)
        if source.suffix.lower() != '.mp3' or not source.is_file():
            raise EditError('This song needs an available MP3 file.')
        duration = probe(source)
        clean = validate_regions(regions, duration, bool(upload))
        if upload and (upload.size > 8 * 1024 * 1024 or Path(upload.name).suffix.lower() not in {'.mp3', '.wav', '.ogg', '.m4a'}):
            raise EditError('The replacement sound must be MP3, WAV, OGG, or M4A, up to 8 MB and 30 seconds.')
        source_path, source_hash = snapshot(source, audio.pk)
        edit = AudioEdit(audio=audio, created_by=user, source_name=audio.audio_file.name, filename=edited_filename(audio),
                         source_path=source_path, source_hash=source_hash, regions=clean)
        job = private_path(f'jobs/{edit.pk}')
        job.mkdir(parents=True, mode=0o700)
        if upload:
            raw = job / ('upload' + Path(upload.name).suffix.lower())
            try:
                with raw.open('wb') as handle:
                    for chunk in upload.chunks():
                        handle.write(chunk)
                probe(raw, limit=30)
                ffmpeg(['-protocol_whitelist', 'file,pipe', '-i', raw, '-t', '30', '-vn', '-map_metadata', '-1',
                        '-ar', str(RATE), '-ac', '2', '-c:a', 'pcm_s16le', job / 'sample.wav'])
                edit.sample_path = f'jobs/{edit.pk}/sample.wav'
            finally:
                raw.unlink(missing_ok=True)
        edit.save()
        return edit


def copy_frames(source, dest, count):
    while count > 0:
        data = source.readframes(min(count, 16384))
        if not data:
            raise EditError('An audio segment ended unexpectedly.')
        dest.writeframesraw(data)
        count -= len(data) // 4


def render_draft(edit):
    room_required()
    source = private_path(edit.source_path)
    if digest(source) != edit.source_hash:
        raise EditError('The private source did not pass verification.')
    job = private_path(f'jobs/{edit.pk}')
    deadline = time.monotonic() + 600
    with tempfile.TemporaryDirectory(dir=job, prefix='render-') as tmp:
        tmp = Path(tmp)
        decoded, joined = tmp / 'decoded.wav', tmp / 'joined.wav'
        ffmpeg(['-protocol_whitelist', 'file,pipe', '-i', source, '-vn', '-t', '1201',
                '-ar', RATE, '-ac', '2', '-c:a', 'pcm_s16le', decoded], timeout=180)
        with wave.open(str(decoded), 'rb') as original, wave.open(str(joined), 'wb') as output:
            output.setparams(original.getparams())
            frames = original.getnframes()
            duration = frames / RATE
            # Container duration may include a small amount of MP3 encoder padding.
            if any(r['end'] > duration + 0.15 for r in edit.regions):
                raise EditError('A selected section is outside the decoded audio.')
            bounded = [{**r, 'end': min(r['end'], duration)} for r in edit.regions]
            regions = validate_regions(bounded, duration, bool(edit.sample_path))
            cursor = 0
            for region in regions:
                if time.monotonic() > deadline:
                    raise EditError('Preview timed out; reduce the number of sections.')
                start, end = round(region['start'] * RATE), min(frames, round(region['end'] * RATE))
                original.setpos(cursor)
                copy_frames(original, output, start - cursor)
                length = (end - start) / RATE
                effect = region['effect']
                segment = tmp / 'effect.wav'
                if effect == 'reverse':
                    inputs = ['-ss', f'{start / RATE:.9f}', '-t', f'{length:.9f}', '-i', decoded]
                    filters = ['areverse']
                elif effect == 'custom':
                    inputs = ['-stream_loop', '-1', '-i', private_path(edit.sample_path)]
                    filters = []
                else:
                    generator = {'bleep': f'sine=frequency=1000:sample_rate={RATE}',
                        'low_bleep': f'sine=frequency=440:sample_rate={RATE}',
                        'mute': f'anullsrc=r={RATE}:cl=stereo',
                        'noise': f'anoisesrc=color=pink:amplitude=0.15:seed=42:r={RATE}'}[effect]
                    inputs, filters = ['-f', 'lavfi', '-i', generator], []
                filters.extend([f'volume={region["gain"]}', 'afade=t=in:d=0.003',
                                f'afade=t=out:st={max(0, length-0.003):.9f}:d=0.003',
                                f'apad=whole_len={end-start}', f'atrim=end_sample={end-start}'])
                ffmpeg([*inputs, '-t', f'{length:.9f}', '-af', ','.join(filters),
                        '-ar', RATE, '-ac', '2', '-c:a', 'pcm_s16le', segment])
                with wave.open(str(segment), 'rb') as replacement:
                    copy_frames(replacement, output, end - start)
                cursor = end
            original.setpos(cursor)
            copy_frames(original, output, frames - cursor)
        rendered = job / 'preview.mp3'
        ffmpeg(['-i', joined, '-vn', '-c:a', 'libmp3lame', '-b:a', '256k', rendered], timeout=180)
        from mutagen.id3 import ID3, ID3NoHeaderError
        try:
            tags = deepcopy(ID3(source))
            tags.save(rendered, v2_version=3)
        except ID3NoHeaderError:
            pass
        import numpy as np
        peaks = []
        with wave.open(str(joined), 'rb') as audio:
            block_size = max(1, math.ceil(audio.getnframes() / 1800))
            while data := audio.readframes(block_size):
                values = np.frombuffer(data, dtype='<i2').astype(np.float32) / 32768
                peaks.append(float(np.sqrt(np.mean(values ** 2))))
        top = max(peaks, default=1) or 1
        edit.waveform = [round(v / top, 6) for v in peaks]
        edit.duration = duration
        edit.output_hash = digest(rendered)
        edit.status = 'ready'
        edit.error = ''
        edit.save(update_fields=['waveform', 'duration', 'output_hash', 'status', 'error', 'updated_at'])


def publish_draft(edit):
    """Old URLs become aliases of the edit; originals exist only in private storage.

    A persistent publishing state permits roll-forward after a worker interruption
    between the filesystem switch and the database transaction commit.
    """
    source = private_path(edit.source_path)
    preview = private_path(f'jobs/{edit.pk}/preview.mp3')
    if digest(source) != edit.source_hash or digest(preview) != edit.output_hash:
        raise EditError('Verification failed. Nothing was published.')
    new_name = f'music/editions/{edit.audio_id}/{edit.pk}/{edit.filename}' if edit.filename else f'music/editions/{edit.audio_id}/{edit.pk}.mp3'
    new_path = media_path(new_name)
    new_path.parent.mkdir(parents=True, exist_ok=True)
    if not new_path.exists():
        with tempfile.NamedTemporaryFile(dir=new_path.parent, delete=False) as handle:
            temp = Path(handle.name)
        try:
            shutil.copyfile(preview, temp)
            if digest(temp) != edit.output_hash:
                raise EditError('The public copy failed verification.')
            os.chmod(temp, 0o644)
            os.replace(temp, new_path)
        finally:
            temp.unlink(missing_ok=True)
    if digest(new_path) != edit.output_hash:
        raise EditError('The public edition failed verification.')
    with transaction.atomic():
        audio = AudioFile.objects.select_for_update().get(pk=edit.audio_id)
        if audio.audio_file.name not in {edit.source_name, new_name}:
            raise EditError('A newer song version exists. Create a new preview.')
        if AudioFile.objects.filter(audio_file=edit.source_name).exclude(pk=audio.pk).exists():
            raise EditError('This file is shared by another song. Staff must resolve the shared file first.')
        if Stem.objects.filter(audio=audio).exists():
            raise EditError('This song has public stems. Staff must review them before replacing the full mix.')
        old_path = media_path(edit.source_name)
        # A symlink to this exact output is evidence of our interrupted publication.
        recovering = old_path.is_symlink() and old_path.resolve() == new_path.resolve()
        if not recovering:
            if digest(old_path) != edit.source_hash:
                raise EditError('The source changed since preview. Create a new preview.')
            alias = old_path.with_name('.' + str(edit.pk) + '.link')
            alias.unlink(missing_ok=True)
            alias.symlink_to(os.path.relpath(new_path, old_path.parent))
            os.replace(alias, old_path)
        # Flatten older aliases so repeated releases never build a symlink chain.
        for name in AudioEdit.objects.filter(audio_id=audio.pk, status='published').values_list('source_name', flat=True):
            previous = media_path(name)
            if previous != old_path and previous.is_symlink() and previous.resolve() == new_path.resolve():
                alias = previous.with_name('.' + str(edit.pk) + '.link')
                alias.unlink(missing_ok=True)
                alias.symlink_to(os.path.relpath(new_path, previous.parent))
                os.replace(alias, previous)
        audio.audio_file.name = new_name
        audio.duration = edit.duration
        audio.rms_data = edit.waveform
        audio.analyzed = True
        audio.save(update_fields=['audio_file', 'duration', 'rms_data', 'analyzed'])
        edit.status = 'published'
        edit.published_at = timezone.now()
        edit.error = ''
        edit.save(update_fields=['status', 'published_at', 'error', 'updated_at'])


def process_next():
    with edit_lock('worker'):
        # Recover incomplete work left by a terminated worker before taking new jobs.
        edit = AudioEdit.objects.filter(status='publishing').order_by('created_at').first()
        if not edit:
            edit = AudioEdit.objects.filter(status__in=['queued', 'rendering']).order_by('created_at').first()
        if not edit:
            return False
        try:
            if edit.status == 'publishing':
                publish_draft(edit)
            else:
                edit.status = 'rendering'
                edit.save(update_fields=['status', 'updated_at'])
                render_draft(edit)
        except DatabaseError:
            # Keep the durable state so the worker can finish after DB recovery.
            raise
        except Exception as exc:
            import logging
            logging.getLogger(__name__).exception('Audio edit failed: %s', edit.pk)
            edit.status = 'failed'
            edit.error = str(exc)[:300] if isinstance(exc, EditError) else 'Processing failed. Your source is retained privately; contact staff.'
            edit.save(update_fields=['status', 'error', 'updated_at'])
        return True
