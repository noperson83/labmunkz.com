import time
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from music.audio_editing import process_next, EditError


class Command(BaseCommand):
    help = 'Process private manual audio edits with one bounded worker.'

    def add_arguments(self, parser):
        parser.add_argument('--loop', action='store_true')

    def handle(self, *args, **options):
        while True:
            close_old_connections()
            try:
                worked = process_next()
            except EditError:
                worked = False
            if not options['loop']:
                break
            time.sleep(2 if worked else 4)
