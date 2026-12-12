"""Timed lyric drafts and bounded, private processing jobs."""
import json
import math
from pathlib import Path
from django.db import transaction
from django.utils import timezone
from .audio_editing import EditError, digest, edit_lock, media_path, private_path, probe, room_required, snapshot
from .models import LyricSheet, LyricJob, LyricDevice

LANGUAGES = {'en', 'es', 'auto'}


def validate_words(value, duration):
    if not isinstance(value, list) or len(value) > 5000:
        raise EditError('Use up to 5,000 timed words or short phrases.')
    clean, previous = [], 0
    for item in value:
        try:
            text = item['text'].strip()
            start, end = round(float(item['start']), 3), round(float(item['end']), 3)
            if not isinstance(text, str) or not text or len(text) > 120 or any(ord(c) < 32 for c in text):
                raise ValueError()
            if not all(math.isfinite(v) for v in (start, end)) or not 0 <= start < end <= duration + .05:
                raise ValueError()
            if start < previous:
                raise ValueError()
        except (KeyError, ValueError, TypeError, AttributeError) as exc:
            raise EditError('Each row needs text and ordered, non-overlapping start/end times within the song.') from exc
        clean.append({'text': text, 'start': round(start, 3), 'end': round(end, 3)})
        previous = end
    return clean


def worker_online(user=None):
    if not user or not user.is_authenticated:
        return False
    now = timezone.now()
    return LyricDevice.objects.filter(user=user, revoked=False, running=True,
        expires_at__gt=now, last_seen__gt=now-timezone.timedelta(seconds=90)).exists()


def expire_jobs():
    now = timezone.now()
    LyricJob.objects.filter(status='processing', heartbeat__lt=now-timezone.timedelta(minutes=15)).update(
        status='failed', error='The helper disconnected. Saved lyrics are unchanged; start a new job to retry.')
    LyricJob.objects.filter(status='queued', created_at__lt=now-timezone.timedelta(hours=24)).update(
        status='failed', error='The queued job expired. Start a new job when your helper is connected.')


def sheet_for(audio):
    return LyricSheet.objects.filter(audio=audio).first()


def ensure_sheet(audio):
    source = media_path(audio.audio_file.name)
    duration = probe(source)
    source_hash = digest(source)
    sheet, _ = LyricSheet.objects.get_or_create(audio=audio, defaults={
        'source_name': audio.audio_file.name, 'source_hash': source_hash, 'duration': duration})
    if sheet.source_name != audio.audio_file.name or sheet.source_hash != source_hash:
        raise EditError('The song file has changed since this lyric draft. Keep this draft; ask an administrator to rebind it before editing.')
    return sheet


def job_data(job):
    return {'id': str(job.pk), 'kind': job.kind, 'status': job.status, 'revision': job.revision,
            'error': job.error, 'has_result': bool(job.result_words), 'has_video': bool(job.output_path),
            'created': job.created_at.isoformat()}


def sheet_data(audio, user=None):
    expire_jobs()
    sheet = sheet_for(audio)
    return {'words': sheet.words if sheet else [], 'revision': sheet.revision if sheet else 0,
            'duration': sheet.duration if sheet else audio.duration or 0,
            'published': bool(sheet and sheet.published_at),
            'stale': bool(sheet and sheet.source_name != audio.audio_file.name),
            'has_vocals': bool(sheet and sheet.vocals_path),
            'has_instrumental': bool(sheet and sheet.instrumental_path),
            'worker_online': worker_online(user),
            'jobs': [job_data(job) for job in sheet.jobs.all()[:8]] if sheet else []}


def queue_job(audio, user, kind, revision, language='en'):
    if kind not in {'transcribe', 'karaoke', 'teleprompter'} or language not in LANGUAGES:
        raise EditError('Choose a valid job and language.')
    expire_jobs()
    if not worker_online(user):
        raise EditError('The processing computer is offline. You can still edit and save lyrics.')
    room_required()
    with edit_lock('lyrics-submit'), transaction.atomic():
        sheet = ensure_sheet(audio)
        sheet = LyricSheet.objects.select_for_update().get(pk=sheet.pk)
        if revision != sheet.revision:
            raise EditError('This draft changed in another tab. Reload before starting a job.')
        if LyricJob.objects.filter(status__in=['queued', 'processing']).count() >= 3:
            raise EditError('Three jobs are already queued. Please wait for one to finish.')
        if sheet.jobs.filter(status__in=['queued', 'processing']).exists():
            raise EditError('This song already has a job in progress.')
        if LyricJob.objects.filter(created_by=user, created_at__gte=timezone.now()-timezone.timedelta(days=1)).count() >= 20:
            raise EditError('The daily processing limit has been reached.')
        words = validate_words(sheet.words, sheet.duration)
        if kind != 'transcribe' and not words:
            raise EditError('Save timed lyrics before exporting a video.')
        if kind == 'karaoke' and not sheet.instrumental_path:
            raise EditError('Generate the vocal and instrumental stems first.')
        path, source_hash = snapshot(media_path(audio.audio_file.name), audio.pk)
        job = LyricJob.objects.create(sheet=sheet, created_by=user, kind=kind, revision=revision,
            words=words, source_path=path, source_hash=source_hash, language=language)
        private_path(f'lyrics/{job.pk}').mkdir(parents=True, mode=0o700)
        return job


def timestamp(value, separator=','):
    millis = round(float(value) * 1000)
    return f'{millis//3600000:02}:{millis//60000%60:02}:{millis//1000%60:02}{separator}{millis%1000:03}'


def subtitles(words, webvtt=False):
    blocks = ['WEBVTT\n'] if webvtt else []
    groups, line, length = [], [], 0
    for word in words:
        if line and (len(line) >= 8 or length + len(word['text']) > 48 or word['start'] - line[-1]['end'] > 1.2):
            groups.append(line)
            line, length = [], 0
        line.append(word)
        length += len(word['text']) + 1
    if line:
        groups.append(line)
    for index, line in enumerate(groups, 1):
        text = ' '.join(word['text'] for word in line).replace('-->', '- >').replace('<', '[').replace('>', ']')
        sep = '.' if webvtt else ','
        blocks.append(f'{index}\n{timestamp(line[0]["start"], sep)} --> {timestamp(line[-1]["end"], sep)}\n{text}\n')
    return '\n'.join(blocks)
