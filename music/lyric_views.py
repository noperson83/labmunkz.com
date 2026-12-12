import json
from functools import wraps
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.db import transaction
from django.http import FileResponse, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_GET, require_POST
from .audio_editing import EditError, private_path
from .edit_views import audio_response, can_manage_audio
from .models import AudioFile, LyricSheet, LyricJob
from .lyrics import ensure_sheet, job_data, queue_job, sheet_data, subtitles, validate_words


def artist_access(view):
    @wraps(view)
    @login_required
    @never_cache
    def wrapped(request, id, *args, **kwargs):
        audio = get_object_or_404(AudioFile, pk=id)
        if not can_manage_audio(request.user, audio):
            raise PermissionDenied
        try:
            return view(request, audio, *args, **kwargs)
        except EditError as exc:
            return JsonResponse({'error': str(exc)}, status=409)
        except OSError:
            return JsonResponse({'error': 'The audio or private storage is unavailable. Your saved draft is unchanged.'}, status=503)
    return wrapped


def body(request):
    if len(request.body) > 1500000:
        raise EditError('The lyric document is too large.')
    try:
        data = json.loads(request.body)
        if not isinstance(data, dict) or not isinstance(data.get('revision'), int) or isinstance(data['revision'], bool):
            raise ValueError()
        return data
    except (ValueError, TypeError) as exc:
        raise EditError('Invalid lyric document. Reload the page and try again.') from exc


@artist_access
@require_GET
def state(request, audio):
    return JsonResponse(sheet_data(audio, request.user))


@artist_access
@require_POST
def save(request, audio):
    data = body(request)
    with transaction.atomic():
        initial = ensure_sheet(audio)
        sheet = LyricSheet.objects.select_for_update().get(pk=initial.pk)
        if data['revision'] != sheet.revision:
            return JsonResponse({'error': 'A newer revision exists. Your unsaved edits are kept here; reload to compare.', 'conflict': True}, status=409)
        sheet.words = validate_words(data.get('words'), sheet.duration)
        sheet.revision += 1
        sheet.updated_by = request.user
        sheet.save(update_fields=['words', 'revision', 'updated_by', 'updated_at'])
    return JsonResponse(sheet_data(audio, request.user))


@artist_access
@require_POST
def publish(request, audio):
    data = body(request)
    with transaction.atomic():
        initial = ensure_sheet(audio)
        sheet = LyricSheet.objects.select_for_update().get(pk=initial.pk)
        if data['revision'] != sheet.revision:
            raise EditError('A newer revision exists. Reload before publishing.')
        sheet.published_words = validate_words(sheet.words, sheet.duration) if data.get('publish') is True else []
        sheet.published_at = timezone.now() if sheet.published_words else None
        sheet.save(update_fields=['published_words', 'published_at', 'updated_at'])
    return JsonResponse(sheet_data(audio, request.user))


@artist_access
@require_POST
def cancel_job(request, audio, job_id):
    job = get_object_or_404(LyricJob, pk=job_id, sheet__audio=audio, created_by=request.user)
    LyricJob.objects.filter(pk=job.pk, status__in=['queued', 'processing']).update(status='cancelled', error='Cancelled by the artist.')
    return JsonResponse({'ok': True})


@artist_access
@require_POST
def create_job(request, audio):
    data = body(request)
    job = queue_job(audio, request.user, data.get('kind'), data['revision'], data.get('language', 'en'))
    return JsonResponse(job_data(job), status=202)


@artist_access
@require_GET
def generated(request, audio, job_id):
    job = get_object_or_404(LyricJob, pk=job_id, sheet__audio=audio, status='ready', kind='transcribe')
    return JsonResponse({'words': job.result_words, 'revision': job.revision})


@artist_access
@require_GET
def export(request, audio, kind):
    sheet = get_object_or_404(LyricSheet, audio=audio)
    if kind == 'json':
        payload, mime = json.dumps({'version': 1, 'duration': sheet.duration, 'words': sheet.words}, ensure_ascii=False, indent=2), 'application/json'
    elif kind in {'srt', 'vtt'}:
        payload, mime = subtitles(sheet.words, kind == 'vtt'), 'text/vtt' if kind == 'vtt' else 'application/x-subrip'
    else:
        return HttpResponse(status=404)
    response = HttpResponse(payload, content_type=mime + '; charset=utf-8')
    response['Content-Disposition'] = f'attachment; filename="song-{audio.pk}-lyrics.{kind}"'
    return response


@artist_access
@require_GET
def video(request, audio, job_id):
    job = get_object_or_404(LyricJob, pk=job_id, sheet__audio=audio, status='ready', kind__in=['karaoke', 'teleprompter'])
    path = private_path(job.output_path)
    if not path.is_file():
        return HttpResponse(status=404)
    return FileResponse(path.open('rb'), as_attachment=True, filename=f'song-{audio.pk}-{job.kind}-r{job.revision}.mp4', content_type='video/mp4')


@artist_access
@require_GET
def vocal_preview(request, audio):
    sheet = get_object_or_404(LyricSheet, audio=audio)
    if not sheet.vocals_path:
        return HttpResponse(status=404)
    path = private_path(sheet.vocals_path)
    return audio_response(path, request)
