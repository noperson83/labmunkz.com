import json
import re
from functools import wraps

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import FileResponse, HttpResponse, JsonResponse, StreamingHttpResponse
from django.shortcuts import get_object_or_404, render
from django.urls import reverse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.http import require_GET, require_POST
from .models import AudioFile, AudioEdit
from .audio_editing import EditError, create_draft, edited_filename, media_path, private_path, probe


def can_edit_audio(user):
    return user.is_authenticated and user.is_active


def is_audio_admin(user):
    return can_edit_audio(user) and user.is_staff and user.has_perm('music.change_audiofile')


def can_manage_audio(user, audio):
    return can_edit_audio(user) and (is_audio_admin(user) or audio.munk_id == user.pk)


def visible_edits(user):
    edits = AudioEdit.objects.select_related('audio')
    return edits if is_audio_admin(user) else edits.filter(created_by=user)


def editor_access(view):
    @wraps(view)
    @login_required
    @never_cache
    def guarded(request, *args, **kwargs):
        if not can_edit_audio(request.user):
            raise PermissionDenied
        return view(request, *args, **kwargs)
    return guarded


def job_data(edit):
    return {'id': str(edit.pk), 'status': edit.status, 'error': edit.error,
            'duration': edit.duration, 'regions': edit.regions,
            'created': edit.created_at.isoformat(),
            'status_url': reverse('music:audio-edit-status', args=[edit.audio_id, edit.pk]),
            'preview_url': reverse('music:audio-edit-preview', args=[edit.audio_id, edit.pk]),
            'download_url': reverse('music:audio-edit-download', args=[edit.audio_id, edit.pk]),
            'publish_url': reverse('music:audio-edit-publish', args=[edit.audio_id, edit.pk])}


@editor_access
@ensure_csrf_cookie
@require_GET
def editor(request, id):
    audio = get_object_or_404(AudioFile, pk=id)
    try:
        duration = probe(media_path(audio.audio_file.name))
    except (EditError, OSError):
        return render(request, 'music/audio_editor.html', {'audio': audio, 'unavailable': True}, status=422)
    history = list(visible_edits(request.user).filter(audio=audio).order_by('-created_at')[:8])
    can_manage = can_manage_audio(request.user, audio)
    data = {'source': reverse('music:audio-edit-source', args=[id]),
            'source_name': audio.audio_file.name, 'duration': duration,
            'peaks': audio.rms_data or [], 'jobs': [job_data(e) for e in history],
            'render_url': reverse('music:audio-edit-render', args=[id]),
            'visibility_url': reverse('music:audio-playlist-visibility', args=[id]),
            'can_publish': can_manage,
            'detail_url': reverse('music:music-detail', args=[id])}
    return render(request, 'music/audio_editor.html', {'audio': audio, 'editor_data': data, 'can_manage_audio': can_manage})


@editor_access
@require_GET
def source_audio(request, id):
    audio = get_object_or_404(AudioFile, pk=id)
    return audio_response(media_path(audio.audio_file.name), request)


def audio_response(path, request):
    try:
        size = path.stat().st_size
        requested = request.headers.get('Range')
        if not requested:
            response = FileResponse(path.open('rb'), content_type='audio/mpeg')
        else:
            match = re.fullmatch(r'bytes=(\d{0,18})-(\d{0,18})', requested)
            if not match or not any(match.groups()):
                response = HttpResponse(status=416)
                response['Content-Range'] = f'bytes */{size}'
            else:
                first, last = match.groups()
                start = int(first) if first else max(0, size-int(last))
                end = min(size-1, int(last)) if first and last else size-1
                if start > end or start >= size:
                    response = HttpResponse(status=416)
                    response['Content-Range'] = f'bytes */{size}'
                else:
                    def chunks():
                        with path.open('rb') as handle:
                            handle.seek(start)
                            left = end-start+1
                            while left:
                                chunk = handle.read(min(left, 65536))
                                if not chunk:
                                    break
                                left -= len(chunk)
                                yield chunk
                    response = StreamingHttpResponse(chunks(), status=206, content_type='audio/mpeg')
                    response['Content-Length'] = str(end-start+1)
                    response['Content-Range'] = f'bytes {start}-{end}/{size}'
    except FileNotFoundError:
        return JsonResponse({'error': 'Audio is unavailable.'}, status=404)
    response['Accept-Ranges'] = 'bytes'
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@editor_access
@require_POST
def render_edit(request, id):
    audio = get_object_or_404(AudioFile, pk=id)
    try:
        raw = request.POST.get('regions', '')
        if len(raw) > 20000:
            raise EditError('Too many edits.')
        regions = json.loads(raw)
        edit = create_draft(audio, request.user, regions, request.FILES.get('sound'), request.POST.get('source_name'))
    except (ValueError, EditError, OSError) as exc:
        message = str(exc) if isinstance(exc, EditError) else 'The audio or edit request could not be read.'
        return JsonResponse({'error': message}, status=400)
    return JsonResponse(job_data(edit), status=202)


@editor_access
@require_GET
def edit_status(request, id, edit_id):
    return JsonResponse(job_data(get_object_or_404(visible_edits(request.user), pk=edit_id, audio_id=id)))


@editor_access
@require_GET
def preview_audio(request, id, edit_id):
    edit = get_object_or_404(visible_edits(request.user), pk=edit_id, audio_id=id)
    if edit.status not in {'ready', 'publishing', 'published'}:
        return JsonResponse({'error': 'The preview is not ready.'}, status=409)
    return audio_response(private_path(f'jobs/{edit.pk}/preview.mp3'), request)


@editor_access
@require_POST
def publish_edit(request, id, edit_id):
    edit = get_object_or_404(visible_edits(request.user), pk=edit_id, audio_id=id)
    if not can_manage_audio(request.user, edit.audio):
        raise PermissionDenied
    if request.POST.get('confirm') != 'publish':
        return JsonResponse({'error': 'Publication requires confirmation.'}, status=400)
    if edit.status == 'ready':
        AudioEdit.objects.filter(pk=edit.pk, status='ready').update(status='publishing')
        edit.refresh_from_db()
    elif edit.status not in {'publishing', 'published'}:
        return JsonResponse({'error': 'Render a preview before publishing.'}, status=409)
    return JsonResponse(job_data(edit), status=202)


@editor_access
@require_GET
def download_edit(request, id, edit_id):
    edit = get_object_or_404(visible_edits(request.user), pk=edit_id, audio_id=id)
    if edit.status not in {'ready', 'publishing', 'published'}:
        return JsonResponse({'error': 'The edited MP3 is not ready.'}, status=409)
    try:
        response = FileResponse(private_path(f'jobs/{edit.pk}/preview.mp3').open('rb'), as_attachment=True,
            filename=edit.filename or edited_filename(edit.audio), content_type='audio/mpeg')
    except FileNotFoundError:
        return JsonResponse({'error': 'The edited MP3 is unavailable.'}, status=404)
    response['Cache-Control'] = 'private, no-store'
    response['X-Content-Type-Options'] = 'nosniff'
    return response


@editor_access
@require_POST
def playlist_visibility(request, id):
    audio = get_object_or_404(AudioFile, pk=id)
    if not can_manage_audio(request.user, audio):
        raise PermissionDenied
    value = request.POST.get('hidden')
    if value not in {'true', 'false'}:
        return JsonResponse({'error': 'Choose a playlist visibility value.'}, status=400)
    audio.is_playlist_hidden = value == 'true'
    audio.save(update_fields=['is_playlist_hidden'])
    return JsonResponse({'hidden': audio.is_playlist_hidden})
