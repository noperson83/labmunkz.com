from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404
from django.views.decorators.http import require_POST
from mutagen.id3 import COMM, ID3, ID3NoHeaderError, TCON, TCOM, TDRC, TENC, TIT2, TALB, TOPE, TPUB, TRCK, TPE1, TPE2, TPOS, TBPM, USLT
from .audio_analysis import (AnalysisBusy, AnalysisFailed, analysis_lock,
                             analyze_in_worker, has_analysis, save_analysis)

from .models import AudioFile

FIELD_TAGS = {
    'title': TIT2, 'artist': TPE1, 'album': TALB, 'year': TDRC,
    'track_number': TRCK, 'disc_number': TPOS, 'album_artist': TPE2,
    'composer': TCOM, 'publisher': TPUB, 'original_artist': TOPE,
    'encoded_by': TENC, 'bpm': TBPM,
}
SYNC_FIELDS = tuple(FIELD_TAGS) + ('genre', 'comment', 'lyrics')


def _unknown(value):
    text = str(value or '').strip().lower()
    return not text or text.startswith('unknown') or text.startswith('no ')


def _text(frame):
    if frame is None:
        return ''
    if hasattr(frame, 'text'):
        return str(frame.text[0]) if frame.text else ''
    return str(frame)


def _tags_and_values(audio):
    try:
        tags = ID3(audio.audio_file.path)
    except ID3NoHeaderError:
        tags = ID3()
    values = {field: _text(tags.get(tag.__name__)) for field, tag in FIELD_TAGS.items()}
    comments = tags.getall('COMM')
    lyrics = tags.getall('USLT')
    values['genre'] = _text(tags.get('TCON'))
    values['comment'] = str(comments[0].text[0]) if comments and comments[0].text else ''
    values['lyrics'] = str(lyrics[0].text) if lyrics else ''
    return tags, values


def _db_value(audio, field):
    if field == 'genre':
        return audio.get_genre_display() if audio.genre else ''
    return getattr(audio, field, '')


def _genre_key(value):
    value = str(value or '').strip()
    for key, label in dict(AudioFile.G_STATUS).items():
        if value.lower() in {key.lower(), label.lower()}:
            return key
    return value[:1].lower() if len(value) == 1 else ''


def _preview(audio, values):
    return [
        {'field': field, 'database': str(_db_value(audio, field) or ''), 'mp3': values.get(field, ''),
         'different': str(_db_value(audio, field) or '').strip() != str(values.get(field, '') or '').strip()}
        for field in SYNC_FIELDS
    ]


def _from_mp3(audio, values, only_missing=False):
    changed = []
    for field in SYNC_FIELDS:
        incoming = str(values.get(field, '') or '').strip()
        if not incoming or (only_missing and not _unknown(_db_value(audio, field))):
            continue
        if field == 'genre':
            incoming = _genre_key(incoming)
        elif field == 'bpm':
            try:
                incoming = float(incoming)
            except ValueError:
                continue
        if incoming and str(getattr(audio, field, '') or '').strip() != incoming:
            setattr(audio, field, incoming)
            changed.append(field)
    if changed:
        audio.save(update_fields=changed)
    return changed


def _to_mp3(audio, tags):
    for field, tag in FIELD_TAGS.items():
        tags.delall(tag.__name__)
        value = str(getattr(audio, field, '') or '').strip()
        if field == 'genre' and audio.genre:
            value = audio.get_genre_display()
        if value and not _unknown(value):
            tags.add(tag(encoding=3, text=value))
    tags.delall('TCON')
    if audio.genre:
        tags.add(TCON(encoding=3, text=audio.get_genre_display()))
    tags.delall('COMM')
    if audio.comment and not _unknown(audio.comment):
        tags.add(COMM(encoding=3, lang='eng', desc='', text=audio.comment))
    tags.delall('USLT')
    if audio.lyrics and not _unknown(audio.lyrics):
        tags.add(USLT(encoding=3, lang='eng', desc='', text=audio.lyrics))
    tags.save(audio.audio_file.path, v2_version=3)


@login_required
@require_POST
def analyze_bpm(request, pk):
    if not request.user.is_staff:
        return JsonResponse({'error': 'BPM analysis is limited to staff users.'}, status=403)
    audio = get_object_or_404(AudioFile, pk=pk)
    if not audio.audio_file:
        return JsonResponse({'error': 'This song has no MP3 file.'}, status=400)
    try:
        if not has_analysis(audio):
            with analysis_lock():
                data = analyze_in_worker(audio.audio_file.path, timeout=25)
                save_analysis(audio, data)
        message = f'Estimated BPM: {audio.bpm:.2f}.' if audio.bpm else 'Analysis complete; no reliable beat detected.'
        return JsonResponse({'ok': True, 'bpm': audio.bpm, 'duration': audio.duration, 'message': message})
    except AnalysisBusy as exc:
        return JsonResponse({'error': str(exc)}, status=409)
    except (AnalysisFailed, OSError, ValueError) as exc:
        return JsonResponse({'error': str(exc)}, status=422)


@login_required
@require_POST
def metadata_sync(request, pk):
    if not request.user.is_staff:
        return JsonResponse({'error': 'Metadata sync is limited to staff users.'}, status=403)
    audio = get_object_or_404(AudioFile, pk=pk)
    if not audio.audio_file:
        return JsonResponse({'error': 'This song has no MP3 file.'}, status=400)
    try:
        tags, values = _tags_and_values(audio)
        operation = request.POST.get('operation', 'preview')
        if operation == 'preview':
            return JsonResponse({'ok': True, 'rows': _preview(audio, values)})
        if operation == 'from_mp3':
            changed = _from_mp3(audio, values)
            return JsonResponse({'ok': True, 'changed': changed, 'message': 'MP3 metadata saved to the database.'})
        if operation == 'repair':
            changed = _from_mp3(audio, values, only_missing=True)
            _to_mp3(audio, tags)
            return JsonResponse({'ok': True, 'changed': changed, 'message': 'Missing metadata was repaired in both places.'})
        if operation == 'to_mp3':
            _to_mp3(audio, tags)
            return JsonResponse({'ok': True, 'message': 'Database metadata was written to the MP3.'})
        return JsonResponse({'error': 'Unknown metadata operation.'}, status=400)
    except Exception as exc:
        return JsonResponse({'error': f'Metadata sync failed: {exc}'}, status=500)
