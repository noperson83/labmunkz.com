"""Account-scoped outbound helper protocol. Device tokens never authorize publication."""
from functools import wraps
import hashlib
import json
import os
import re
import secrets
import subprocess
import uuid
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_GET, require_POST
from .audio_editing import EditError, digest, edit_lock, media_path, private_path, probe, room_required
from .edit_views import can_manage_audio
from .lyrics import expire_jobs, validate_words
from .models import LyricDevice, LyricPairing, LyricJob, LyricSheet

MAX_OUTPUT = 95 * 1024**2


def hashed(value):
    return hashlib.sha256(value.encode()).hexdigest()


def document(request):
    if int(request.META.get('CONTENT_LENGTH') or 0) > 8192:
        raise EditError('Request is too large.')
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict):
            raise ValueError()
        return data
    except (ValueError, TypeError) as exc:
        raise EditError('Invalid request.') from exc


def guarded(view):
    @wraps(view)
    @never_cache
    def wrapper(request, *args, **kwargs):
        try:
            return view(request, *args, **kwargs)
        except EditError as exc:
            return JsonResponse({'error': str(exc)}, status=409)
        except (OSError, subprocess.SubprocessError):
            return JsonResponse({'error': 'Private processing storage is unavailable. Try again later.'}, status=503)
    return wrapper


@login_required
@never_cache
@require_GET
def page(request):
    return render(request, 'music/helper.html', {'devices': LyricDevice.objects.filter(user=request.user, revoked=False).order_by('-created_at')})


@login_required
@require_POST
@guarded
def pairing(request):
    if not request.user.is_active:
        return JsonResponse({'error': 'An active account is required.'}, status=403)
    data = document(request)
    label = str(data.get('label', '')).strip()
    if not label or len(label) > 80 or any(ord(c) < 32 for c in label):
        raise EditError('Name this computer using 1-80 characters.')
    now = timezone.now()
    with edit_lock(f'lyric-pair-{request.user.pk}'), transaction.atomic():
        LyricPairing.objects.filter(expires_at__lt=now).delete()
        if LyricDevice.objects.filter(user=request.user, revoked=False, expires_at__gt=now).count() >= 5:
            raise EditError('Disconnect an old computer before pairing another one.')
        if LyricPairing.objects.filter(user=request.user).count() >= 3:
            raise EditError('Use an existing pairing code or wait ten minutes.')
        code = secrets.token_urlsafe(24)
        LyricPairing.objects.create(user=request.user, label=label, code_hash=hashed(code), expires_at=now+timezone.timedelta(minutes=10))
    return JsonResponse({'code': code, 'expires_in': 600})


@login_required
@require_POST
@guarded
def revoke(request, device_id):
    with transaction.atomic():
        device = get_object_or_404(LyricDevice.objects.select_for_update(), pk=device_id, user=request.user)
        device.revoked, device.running = True, False
        device.save(update_fields=['revoked', 'running'])
        LyricJob.objects.filter(device=device, status='processing').update(status='cancelled', error='This computer was disconnected.')
    return JsonResponse({'ok': True})


@csrf_exempt
@require_POST
@guarded
def connect(request):
    code = document(request).get('code', '')
    if not isinstance(code, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32}', code):
        return JsonResponse({'error': 'Pairing code is invalid or expired.'}, status=401)
    now = timezone.now()
    with transaction.atomic():
        pair = LyricPairing.objects.select_for_update().filter(code_hash=hashed(code), expires_at__gt=now, user__is_active=True).first()
        if not pair:
            return JsonResponse({'error': 'Pairing code is invalid or expired.'}, status=401)
        # Serialize device-count checks with all connect requests for this artist.
        pair.user.__class__.objects.select_for_update().get(pk=pair.user_id)
        if LyricDevice.objects.filter(user=pair.user, revoked=False, expires_at__gt=now).count() >= 5:
            raise EditError('Five computers are already paired.')
        token = secrets.token_urlsafe(32)
        device = LyricDevice.objects.create(user=pair.user, label=pair.label, token_hash=hashed(token), expires_at=now+timezone.timedelta(days=90))
        pair.delete()
    return JsonResponse({'token': token, 'device': str(device.pk), 'label': device.label, 'expires_at': device.expires_at.isoformat()})


def device_access(view):
    @wraps(view)
    @csrf_exempt
    @guarded
    def wrapper(request, *args, **kwargs):
        authorization = request.headers.get('Authorization', '')
        if not re.fullmatch(r'Bearer [A-Za-z0-9_-]{43}', authorization):
            return JsonResponse({'error': 'Pair this helper with your account.'}, status=401)
        device = LyricDevice.objects.select_related('user').filter(token_hash=hashed(authorization[7:]),
            revoked=False, expires_at__gt=timezone.now(), user__is_active=True).first()
        if not device:
            return JsonResponse({'error': 'Pairing expired or this computer was disconnected.'}, status=401)
        request.lyric_device = device
        return view(request, *args, **kwargs)
    return wrapper


def owned_job(request, job_id, lock=False):
    jobs = LyricJob.objects.select_for_update() if lock else LyricJob.objects
    job = get_object_or_404(jobs.select_related('sheet__audio'), pk=job_id,
        device=request.lyric_device, created_by=request.lyric_device.user, status='processing')
    if str(job.lease) != request.headers.get('X-Job-Lease'):
        raise EditError('Job lease expired.')
    if not can_manage_audio(request.lyric_device.user, job.sheet.audio):
        raise EditError('You no longer have permission to process this song.')
    return job


def input_paths(job):
    sheet = job.sheet
    values = {'source': private_path(job.source_path)}
    for name, value in [('vocals', sheet.vocals_path), ('instrumental', sheet.instrumental_path)]:
        if value and private_path(value).is_file():
            values[name] = private_path(value)
    if sheet.audio.album_art and media_path(sheet.audio.album_art.name).is_file():
        values['cover'] = media_path(sheet.audio.album_art.name)
    return values


@device_access
@require_POST
def claim(request):
    expire_jobs()
    device = request.lyric_device
    room_required()
    with transaction.atomic():
        device = LyricDevice.objects.select_for_update().get(pk=device.pk)
        if device.revoked or not device.user.is_active:
            raise EditError('This computer was disconnected.')
        device.last_seen, device.running = timezone.now(), True
        device.save(update_fields=['last_seen', 'running'])
        if LyricJob.objects.filter(device=device, status='processing').exists():
            return JsonResponse({'job': None})
        job = LyricJob.objects.select_for_update(skip_locked=True).filter(created_by=device.user, status='queued').order_by('created_at').first()
        if not job:
            return JsonResponse({'job': None})
        if not can_manage_audio(device.user, job.sheet.audio) or digest(private_path(job.source_path)) != job.source_hash:
            job.status, job.error = 'failed', 'Song permission or source verification changed.'
            job.save(update_fields=['status', 'error'])
            return JsonResponse({'job': None})
        job.device, job.lease, job.status, job.heartbeat = device, uuid.uuid4(), 'processing', timezone.now()
        job.save(update_fields=['device', 'lease', 'status', 'heartbeat', 'updated_at'])
        inputs = {name: {'url': reverse('music:helper-input', args=[job.pk, name]), 'sha256': digest(path), 'size': path.stat().st_size}
                  for name, path in input_paths(job).items()}
        return JsonResponse({'job': {'id': str(job.pk), 'lease': str(job.lease), 'kind': job.kind,
            'title': job.sheet.audio.title, 'words': job.words, 'inputs': inputs, 'source_hash': job.source_hash,
            'language': job.language, 'duration': job.sheet.duration}})


@device_access
@require_POST
def offline(request):
    LyricDevice.objects.filter(pk=request.lyric_device.pk).update(running=False)
    return JsonResponse({'ok': True})


@device_access
@require_POST
def ping(request, job_id):
    job = owned_job(request, job_id)
    now = timezone.now()
    LyricJob.objects.filter(pk=job.pk, status='processing').update(heartbeat=now)
    LyricDevice.objects.filter(pk=request.lyric_device.pk).update(last_seen=now, running=True)
    return JsonResponse({'ok': True})


@device_access
@require_GET
def source(request, job_id, name):
    job = owned_job(request, job_id)
    path = input_paths(job).get(name)
    if not path or not path.is_file():
        return JsonResponse({'error': 'Input unavailable.'}, status=404)
    return FileResponse(path.open('rb'), content_type='application/octet-stream')


def output_names(job):
    return ['words.json', 'vocals.mp3', 'instrumental.mp3'] if job.kind == 'transcribe' else ['render.mp4']


@device_access
@require_POST
def upload(request, job_id, name):
    job = owned_job(request, job_id)
    if name not in output_names(job):
        raise EditError('Invalid output name.')
    try:
        size = int(request.META.get('CONTENT_LENGTH') or 0)
    except ValueError:
        raise EditError('Invalid output length.')
    limit = 1500000 if name == 'words.json' else MAX_OUTPUT
    expected = request.headers.get('X-Content-SHA256', '')
    if not 0 < size <= limit or not re.fullmatch(r'[a-f0-9]{64}', expected):
        raise EditError('Output length or checksum is invalid.')
    room_required()
    folder = private_path(f'lyrics/{job.pk}')
    folder.mkdir(parents=True, mode=0o700, exist_ok=True)
    temporary = folder / (name + '.' + uuid.uuid4().hex + '.part')
    try:
        with edit_lock(f'lyric-upload-{job.pk}'), temporary.open('xb') as handle:
            checksum, received = hashlib.sha256(), 0
            while received < size:
                chunk = request.read(min(65536, size-received))
                if not chunk:
                    raise EditError('Upload was interrupted.')
                received += len(chunk)
                checksum.update(chunk)
                handle.write(chunk)
            handle.flush()
            os.fsync(handle.fileno())
            if checksum.hexdigest() != expected:
                raise EditError('Output checksum failed.')
            temporary.chmod(0o600)
            with transaction.atomic():
                owned_job(request, job_id, lock=True)
                if LyricDevice.objects.get(pk=request.lyric_device.pk).revoked:
                    raise EditError('This computer was disconnected.')
                os.replace(temporary, folder / name)
        return JsonResponse({'ok': True, 'sha256': expected})
    finally:
        temporary.unlink(missing_ok=True)


@device_access
@require_POST
def finish(request, job_id):
    data = document(request)
    with transaction.atomic():
        job = owned_job(request, job_id, lock=True)
        if data.get('action') == 'fail':
            job.status, job.error = 'failed', 'Helper processing stopped or failed. Saved lyrics and the original song are unchanged.'
            job.save(update_fields=['status', 'error', 'updated_at'])
            return JsonResponse({'ok': True})
        sheet = LyricSheet.objects.select_for_update().get(pk=job.sheet_id)
        if sheet.source_hash != job.source_hash or digest(media_path(sheet.audio.audio_file.name)) != job.source_hash:
            raise EditError('The song changed during processing.')
        folder = private_path(f'lyrics/{job.pk}')
        for name in output_names(job):
            path = folder / name
            if not path.is_file() or path.stat().st_size > MAX_OUTPUT or digest(path) != data.get('hashes', {}).get(name):
                raise EditError('Output verification failed.')
        if job.kind == 'transcribe':
            path = folder / 'words.json'
            if path.stat().st_size > 1500000:
                raise EditError('Transcript is too large.')
            try:
                result = json.loads(path.read_text(encoding='utf-8'))
                job.result_words = validate_words(result['words'], sheet.duration)
            except (ValueError, KeyError, TypeError) as exc:
                raise EditError('Invalid transcript.') from exc
            if not job.result_words:
                raise EditError('No words were recognized.')
            for name in ('vocals.mp3', 'instrumental.mp3'):
                if abs(probe(folder / name) - sheet.duration) > .5:
                    raise EditError('Stem duration differs from the source.')
            sheet.vocals_path, sheet.instrumental_path = f'lyrics/{job.pk}/vocals.mp3', f'lyrics/{job.pk}/instrumental.mp3'
            sheet.save(update_fields=['vocals_path', 'instrumental_path'])
        else:
            if abs(probe(folder / 'render.mp4') - sheet.duration) > 1:
                raise EditError('Video duration differs from the source.')
            result = subprocess.check_output(['ffprobe', '-v', 'error', '-protocol_whitelist', 'file,pipe', '-select_streams', 'v:0', '-show_entries', 'stream=codec_name', '-of', 'json', str(folder/'render.mp4')], timeout=20)
            if not json.loads(result).get('streams') or json.loads(result)['streams'][0].get('codec_name') != 'h264':
                raise EditError('A valid H.264 MP4 is required.')
            job.output_path = f'lyrics/{job.pk}/render.mp4'
        job.status, job.error = 'ready', ''
        job.save()
    return JsonResponse({'ok': True})
