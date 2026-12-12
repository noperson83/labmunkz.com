"""Local-only successor to the NAS lyric and karaoke scripts. Originals are read-only."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def ffmpeg_path():
    path = os.environ.get('FFMPEG_BINARY') or shutil.which('ffmpeg')
    if path:
        return path
    import imageio_ffmpeg
    return imageio_ffmpeg.get_ffmpeg_exe()


def run(args, **kwargs):
    subprocess.run([str(a) for a in args], check=True, **kwargs)


def duration(path):
    probe = shutil.which('ffprobe')
    if probe:
        result = subprocess.check_output([probe, '-v', 'error', '-show_entries', 'format=duration', '-of', 'json', str(path)])
        return float(json.loads(result)['format']['duration'])
    result = subprocess.check_output([ffmpeg_path(), '-v', 'error', '-i', str(path), '-map', '0:a:0',
                                      '-progress', 'pipe:1', '-f', 'null', '-'], text=True)
    times = [int(line.partition('=')[2]) for line in result.splitlines() if line.startswith('out_time_us=') and line.partition('=')[2].isdigit()]
    if not times:
        raise ValueError('No audio duration found.')
    return max(times) / 1000000


def normalize(document, length=None):
    rows = document.get('words', []) if isinstance(document, dict) else [w for s in document for w in s.get('words', [s])]
    if len(rows) > 5000:
        raise ValueError('Transcript exceeds 5,000 rows.')
    words, previous = [], 0
    for row in rows:
        text = str(row.get('text', row.get('word', ''))).strip()
        start, end = round(float(row['start']), 3), round(float(row['end']), 3)
        if not text or len(text) > 120 or any(ord(c) < 32 for c in text):
            raise ValueError('Invalid lyric text.')
        if not all(math.isfinite(v) for v in (start, end)) or start < previous or end <= start or (length and end > length + .05):
            raise ValueError('Invalid or overlapping word timing. Correct the timing in the editor.')
        words.append({'text': text, 'start': start, 'end': end})
        previous = end
    return words


def timestamp(seconds, ass=False):
    units = round(seconds * (100 if ass else 1000))
    divisor = 100 if ass else 1000
    whole, fraction = divmod(units, divisor)
    return f'{whole//3600:01}' + f':{whole//60%60:02}:{whole%60:02}.{fraction:02}' if ass else f'{whole//3600:02}:{whole//60%60:02}:{whole%60:02},{fraction:03}'


def write_captions(words, folder):
    blocks = [f'{i}\n{timestamp(w["start"])} --> {timestamp(w["end"])}\n{w["text"].replace("<", "[").replace(">", "]")}\n' for i, w in enumerate(words, 1)]
    (folder / 'lyrics.srt').write_text('\n'.join(blocks), encoding='utf-8')
    (folder / 'lyrics.txt').write_text(' '.join(w['text'] for w in words) + '\n', encoding='utf-8')


def mp3(source, output):
    run([ffmpeg_path(), '-v', 'error', '-nostdin', '-n', '-i', source, '-vn', '-c:a', 'libmp3lame', '-b:a', '192k', output])


def transcribe(source, output, model='small', device='cpu', language='en', vocals=None, instrumental=None):
    source, output = Path(source).resolve(), Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    original_hash = hashlib.sha256(source.read_bytes()).hexdigest()
    length = duration(source)
    if length <= 0 or length > 1200:
        raise ValueError('Use an audio recording of up to 20 minutes.')
    if not vocals or not instrumental:
        # Always separate from the complete mix; never subtract unrelated stems.
        with tempfile.TemporaryDirectory(prefix='labmunkz-stems-') as temporary:
            run([sys.executable, '-m', 'demucs', '--two-stems', 'vocals', '-n', 'htdemucs',
                 '--segment', '7', '--shifts', '1', '-d', device, '-o', temporary, source])
            stem_dir = Path(temporary) / 'htdemucs' / source.stem
            mp3(stem_dir / 'vocals.wav', output / 'vocals.mp3')
            mp3(stem_dir / 'no_vocals.wav', output / 'instrumental.mp3')
    else:
        for path in (vocals, instrumental):
            if abs(duration(path) - length) > .5:
                raise ValueError('Existing stem duration does not match the mix.')
        mp3(vocals, output / 'vocals.mp3')
        mp3(instrumental, output / 'instrumental.mp3')
    from faster_whisper import WhisperModel
    recognizer = WhisperModel(model, device=device, compute_type='float16' if device == 'cuda' else 'int8', cpu_threads=4)
    segments, info = recognizer.transcribe(str(output / 'vocals.mp3'), language=None if language == 'auto' else language,
        word_timestamps=True, beam_size=5, condition_on_previous_text=False)
    words, previous = [], 0
    adjustments = 0
    for segment in segments:
        for word in segment.words or []:
            text = word.word.strip()
            if not text:
                continue
            start = round(max(previous, word.start, 0), 3)
            end = round(min(length, max(start + .01, word.end)), 3)
            if end <= start:
                raise ValueError('Recognition produced out-of-range timing. Try a different model.')
            adjustments += int(start != round(word.start, 3) or end != round(word.end, 3))
            words.append({'text': text, 'start': start, 'end': end})
            previous = end
    words = normalize({'words': words}, length)
    if not words:
        raise ValueError('No speech recognized. Original audio and existing lyrics are unchanged.')
    document = {'version': 1, 'duration': length, 'words': words, 'source_sha256': original_hash,
                'model': model, 'language': info.language, 'timing_adjustments': adjustments}
    (output / 'words.json').write_text(json.dumps(document, ensure_ascii=False, indent=2), encoding='utf-8')
    write_captions(words, output)
    if hashlib.sha256(source.read_bytes()).hexdigest() != original_hash:
        raise ValueError('Source changed while processing.')
    return document


def ass_escape(text):
    # Neutralize ASS override syntax without removing the visible lyric text.
    return text.replace('\\', '\u2215').replace('{', '(').replace('}', ')').replace('\n', ' ')


def ass_document(words):
    header = '''[Script Info]
ScriptType: v4.00+
PlayResX: 1280
PlayResY: 720
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Lyrics,Arial,42,&H0000D7FF,&H00FFFFFF,&H00101010,&H90000000,-1,0,0,0,100,100,0,0,1,3,0,2,60,60,55,1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    groups, line = [], []
    for word in words:
        if line and (len(line) >= 8 or sum(len(w['text']) + 1 for w in line) + len(word['text']) > 48 or word['start'] - line[-1]['end'] > 1.2):
            groups.append(line)
            line = []
        line.append(word)
    if line:
        groups.append(line)
    events = []
    for line in groups:
        text, previous = '', round(line[0]['start'] * 100)
        for word in line:
            start, end = round(word['start'] * 100), round(word['end'] * 100)
            if start > previous:
                text += '{\\k' + str(start - previous) + '}\\h'
            text += '{\\kf' + str(max(1, end - start)) + '}' + ass_escape(word['text']) + ' '
            previous = end
        events.append(f'Dialogue: 0,{timestamp(line[0]["start"], True)},{timestamp(line[-1]["end"], True)},Lyrics,,0,0,0,,{text}')
    return header + '\n'.join(events) + '\n'


def render(words_file, audio, output, cover=None):
    audio, output = Path(audio).resolve(), Path(output).resolve()
    if output.exists():
        raise FileExistsError('Refusing to overwrite an existing video.')
    length = duration(audio)
    if not 0 < length <= 1200:
        raise ValueError('Use a recording of up to 20 minutes.')
    words = normalize(json.loads(Path(words_file).read_text(encoding='utf-8')), length)
    if not words:
        raise ValueError('Save timed lyrics before rendering.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='labmunkz-karaoke-') as temporary:
        folder = Path(temporary)
        (folder / 'lyrics.ass').write_text(ass_document(words), encoding='utf-8')
        args = [ffmpeg_path(), '-v', 'warning', '-nostdin', '-n', '-threads', '2']
        if cover:
            args += ['-loop', '1', '-framerate', '24', '-i', str(Path(cover).resolve())]
        else:
            args += ['-f', 'lavfi', '-i', 'color=c=0x171717:s=1280x720:r=24']
        args += ['-i', str(audio), '-map', '0:v:0', '-map', '1:a:0', '-vf',
                 'scale=1280:720:force_original_aspect_ratio=decrease,pad=1280:720:(ow-iw)/2:(oh-ih)/2,setsar=1,drawbox=x=0:y=550:w=iw:h=170:color=black@0.8:t=fill,ass=lyrics.ass',
                 '-t', str(length), '-c:v', 'libx264', '-preset', 'fast', '-crf', '24', '-maxrate', '450k', '-bufsize', '900k',
                 '-threads', '2', '-pix_fmt', 'yuv420p', '-c:a', 'aac', '-b:a', '128k', '-movflags', '+faststart', str(folder / 'render.mp4')]
        run(args, cwd=folder)
        with (folder / 'render.mp4').open('rb') as source, output.open('xb') as target:
            shutil.copyfileobj(source, target)


def main(default=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['transcribe', 'render', 'text'], nargs='?' if default else None, default=default)
    parser.add_argument('--audio', type=Path)
    parser.add_argument('--words', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--vocals', type=Path)
    parser.add_argument('--instrumental', type=Path)
    parser.add_argument('--cover', type=Path)
    parser.add_argument('--model', default='small')
    parser.add_argument('--device', choices=['cpu', 'cuda'], default='cpu')
    parser.add_argument('--language', choices=['en', 'es', 'auto'], default='en')
    args = parser.parse_args()
    if args.action == 'transcribe':
        if not args.audio:
            parser.error('--audio is required')
        transcribe(args.audio, args.output, args.model, args.device, args.language, args.vocals, args.instrumental)
    elif args.action == 'render':
        if not args.audio or not args.words:
            parser.error('--audio and --words are required')
        render(args.words, args.audio, args.output, args.cover)
    else:
        if not args.words:
            parser.error('--words is required')
        words = normalize(json.loads(args.words.read_text(encoding='utf-8')))
        args.output.mkdir(parents=True, exist_ok=False)
        write_captions(words, args.output)


if __name__ == '__main__':
    main()
