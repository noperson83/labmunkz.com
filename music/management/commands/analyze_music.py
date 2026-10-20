import json

from django.core.management.base import BaseCommand, CommandError

from music.audio_analysis import (AnalysisBusy, AnalysisFailed, analysis_lock,
                                  analyze_in_worker, has_analysis, save_analysis)
from music.models import AudioFile


class Command(BaseCommand):
    help = 'Resume bounded, local BPM/duration/waveform analysis without modifying audio files.'

    def add_arguments(self, parser):
        parser.add_argument('--ids', nargs='+', type=int)
        parser.add_argument('--force', action='store_true', help='Explicitly replace existing BPM estimates.')

    def handle(self, *args, **options):
        songs = AudioFile.objects.order_by('pk')
        if options['ids']:
            songs = songs.filter(pk__in=options['ids'])
        complete = skipped = failed = 0
        try:
            with analysis_lock():
                for audio in songs.iterator():
                    if has_analysis(audio) and not options['force']:
                        skipped += 1
                        continue
                    try:
                        if not audio.audio_file:
                            raise AnalysisFailed('No audio file.')
                        data = analyze_in_worker(audio.audio_file.path)
                        save_analysis(audio, data, force=options['force'])
                        complete += 1
                        self.stdout.write(json.dumps({'id': audio.pk, 'status': 'complete',
                            'bpm': audio.bpm, 'duration': audio.duration}))
                    except (AnalysisFailed, OSError, ValueError) as exc:
                        failed += 1
                        self.stderr.write(json.dumps({'id': audio.pk, 'status': 'failed', 'error': str(exc)}))
                    self.stdout.flush()
        except AnalysisBusy as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(json.dumps({'completed': complete, 'skipped': skipped, 'failed': failed}))
        if failed:
            raise CommandError(f'{failed} songs need attention. Completed results are saved; rerun to resume.')
