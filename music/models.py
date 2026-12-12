import datetime
from django.conf import settings
from django.db import models
from django.utils import timezone
from django.contrib import admin
from django.urls import reverse #Used to generate URLs by reversing the URL patterns
from group.models import Album, Group
import os
import subprocess
import uuid

def upload_to_artist_folder(instance, filename):
    # Normalize the artist name to be used as a folder name
    artist_name = instance.group_album.group.group_name.replace(' ', '_').lower()
    # Generate the folder path
    folder_name = f'media/{artist_name}/'
    # Return the full path to the file
    return os.path.join(folder_name, filename)

def upload_to_artist_folder2(instance, filename):
    # Normalize the artist name to be used as a folder name
    artist_name = instance.group_album.group.group_name.replace(' ', '_').lower()
    # Generate the folder path
    folder_name = f'music/{artist_name}/'
    # Return the full path to the file
    return os.path.join(folder_name, filename)

def upload_to_artist_folder3(instance, filename):
    # Normalize the artist name to be used as a folder name
    artist_name = instance.group.group_name.replace(' ', '_').lower()
    # Generate the folder path
    folder_name = f'video/{artist_name}/'
    # Return the full path to the file
    return os.path.join(folder_name, filename)

class AudioFile(models.Model):
    #  user adds_ 
    title = models.CharField(max_length=255, default='Unknown Title', help_text='Song Title')
    artist = models.CharField(max_length=255, default='Unknown Artist', help_text='Song Artist')
    album = models.CharField(max_length=255, default='Unknown Album', help_text='Song Album')
    G_STATUS = (
        ('q', 'Unknown Genre'),('a', 'Hip-Hop'),('b', 'Rock'),('c', 'Pop'),('d', 'Jazz'),('e', 'Classical'),('f', 'Electronic'),    
        ('g', 'Country'),('h', 'Reggae'),('i', 'Blues'),('j', 'R&B/Soul'),('k', 'Metal'),('l', 'Folk'),('m', 'Rock'),('n', 'Punk'),('o', 'Funk'),
        ('p', 'Disco'),('r', 'Gospel'),('s', 'Ska'),('t', 'Latin'),('u', 'Alternative'),('v', 'K-Pop'))
    genre = models.CharField(max_length=1, choices=G_STATUS, blank=True, default='a', help_text='Song Genre')
    year = models.CharField(max_length=4, default='2000', help_text='Song Year')    
    track_number = models.CharField(max_length=255, default='Unknown Track Number', help_text='Song Track Number')
    comment = models.CharField(max_length=255, default='No Comment', help_text='Song Comment')
    composer = models.CharField(max_length=255, default='Unknown Composer', help_text='Song Composer')
    lyrics = models.CharField(max_length=4320, default='No Lyrics', help_text='Song Lyrics')
    album_artist = models.CharField(max_length=255, default='Unknown Album Artist', help_text='Song Album Artist')
    disc_number = models.CharField(max_length=255, default='Unknown Disc Number', help_text='Song Disc Number')
    publisher = models.CharField(max_length=255, default='Unknown Publisher', help_text='Song Publisher')
    original_artist = models.CharField(max_length=255, default='Unknown Original Artist', help_text='Song Original Artist')
    encoded_by = models.CharField(max_length=255, default='Unknown Encoder', help_text='Song Encoder')
    contact_email = models.EmailField(max_length=254, blank=True, help_text='Contact@email.com')
    album_art = models.ImageField(upload_to=upload_to_artist_folder, null=True, blank=True, max_length=60, help_text='albumcover.jpg')
    audio_file = models.FileField(upload_to=upload_to_artist_folder2, null=True, blank=True, max_length=180, help_text='TrackName.mp3') 
    is_playlist_hidden = models.BooleanField(default=False, db_index=True, verbose_name='Hide from playlists')
    bpm = models.FloatField(null=True, blank=True, help_text='Detected beats per minute')
    bpm2 = models.CharField(max_length=255, default='Unknown BPM', help_text='Displayed BPM')
    analyzed = models.BooleanField(default=False)
    duration = models.FloatField(null=True, blank=True)
    key = models.CharField(max_length=10, null=True, blank=True)
    rms_data = models.JSONField(null=True, blank=True)
    rms_list = models.CharField(max_length=1200000, default='Unknown RMS', help_text='Song RMS')
    rms_bass = models.CharField(max_length=1200000, default='Unknown Bass RMS', help_text='Song Bass')
    rms_mid = models.CharField(max_length=1200000, default='Unknown Mids RMS', help_text='Song Mids')
    rms_treble = models.CharField(max_length=1200000, default='Unknown Treb', help_text='Song Treb')  
    discript = models.CharField(max_length=1200, default='Unknown User Discription', help_text='Song User Discription')
    up_date = models.DateTimeField('date published', default='03/11/2002')
    #  fan adds_    
    heard = models.BigIntegerField(default=1)
    likes = models.BigIntegerField(default=1)
    nots = models.BigIntegerField(default=1)
    dls = models.BigIntegerField(default=1)
    group_album = models.ForeignKey(Album, on_delete=models.SET_NULL, blank=True, null=True, help_text='Album')
    munk = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, related_name="audiofile", related_query_name="audiofile", on_delete=models.SET_NULL)

    def __str__(self):
        return self.title
    
    def was_published_recently(self):
        return self.up_date >= timezone.now() - datetime.timedelta(days=1)
    
    @admin.display(
        boolean=True,
        ordering='up_date',
        description='Published recently?',)

    def get_absolute_url(self):
        
            """Returns the url to access a detail record for this install."""
            
            return reverse('audiofile', args=[str(self.pk)])


class AudioEdit(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    audio = models.ForeignKey(AudioFile, on_delete=models.PROTECT, related_name='edits')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    source_name = models.CharField(max_length=180)
    source_hash = models.CharField(max_length=64)
    source_path = models.CharField(max_length=240)
    filename = models.CharField(max_length=120, blank=True)
    sample_path = models.CharField(max_length=240, blank=True)
    regions = models.JSONField(default=list)
    status = models.CharField(max_length=16, default='queued', choices=[
        (v, v.title()) for v in ('queued', 'rendering', 'ready', 'publishing', 'published', 'failed')])
    output_hash = models.CharField(max_length=64, blank=True)
    duration = models.FloatField(null=True)
    waveform = models.JSONField(default=list)
    error = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    published_at = models.DateTimeField(null=True)

    class Meta:
        ordering = ['-created_at']


class LyricSheet(models.Model):
    audio = models.OneToOneField(AudioFile, on_delete=models.CASCADE, related_name='lyric_sheet')
    words = models.JSONField(default=list)
    revision = models.PositiveIntegerField(default=0)
    published_words = models.JSONField(default=list)
    published_at = models.DateTimeField(null=True, blank=True)
    source_name = models.CharField(max_length=180, blank=True)
    source_hash = models.CharField(max_length=64, blank=True)
    duration = models.FloatField(default=0)
    vocals_path = models.CharField(max_length=240, blank=True)
    instrumental_path = models.CharField(max_length=240, blank=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    updated_at = models.DateTimeField(auto_now=True)


class LyricDevice(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    label = models.CharField(max_length=80)
    token_hash = models.CharField(max_length=64, unique=True)
    expires_at = models.DateTimeField()
    revoked = models.BooleanField(default=False)
    running = models.BooleanField(default=False)
    last_seen = models.DateTimeField(null=True)
    created_at = models.DateTimeField(auto_now_add=True)


class LyricPairing(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    code_hash = models.CharField(max_length=64, unique=True)
    label = models.CharField(max_length=80)
    expires_at = models.DateTimeField()


class LyricJob(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    sheet = models.ForeignKey(LyricSheet, on_delete=models.CASCADE, related_name='jobs')
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    device = models.ForeignKey(LyricDevice, null=True, on_delete=models.SET_NULL)
    kind = models.CharField(max_length=16, choices=[('transcribe', 'Transcribe'), ('karaoke', 'Karaoke'), ('teleprompter', 'Teleprompter')])
    status = models.CharField(max_length=16, default='queued')
    revision = models.PositiveIntegerField(default=0)
    words = models.JSONField(default=list)
    result_words = models.JSONField(default=list)
    source_path = models.CharField(max_length=240)
    source_hash = models.CharField(max_length=64)
    language = models.CharField(max_length=8, default='en')
    output_path = models.CharField(max_length=240, blank=True)
    error = models.CharField(max_length=300, blank=True)
    lease = models.UUIDField(null=True, blank=True)
    heartbeat = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at']


class Stem(models.Model):
    STEM_TYPES = (
        ('vocals', 'Vocals'),
        ('drums', 'Drums'),
        ('bass', 'Bass'),
        ('music', 'Music'),
        ('other', 'Other'),
    )
    audio = models.ForeignKey(AudioFile, on_delete=models.CASCADE, related_name='stems')
    stem_type = models.CharField(max_length=20, choices=STEM_TYPES, default='other')
    audio_file = models.FileField(upload_to='stems/')
    volume = models.FloatField(default=1.0)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['stem_type', 'id']

    def __str__(self):
        return f'{self.audio.title} - {self.get_stem_type_display()}'
    
def upload_to_videos_folder(instance, filename):
    """Upload videos to /media/videos/"""
    return os.path.join('videos', filename)

class Video(models.Model):
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True, null=True)
    group = models.ForeignKey(
        Group,  # Changed from 'Group' to Group (no quotes)
        on_delete=models.SET_NULL, 
        null=True,
        blank=True,  # Add this
        help_text='Group'
    )
    video_file = models.FileField(
        upload_to=upload_to_videos_folder,
        max_length=255,
        blank=True,  # Add this
        null=True,   # Add this
        help_text='Upload video file (mp4, mov, webm, ogg)'
    )
    thumbnail = models.ImageField(
        upload_to='videos/thumbnails/',
        blank=True,
        null=True,
        help_text='Auto-generated thumbnail'
    )
    published_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-published_date']

    def __str__(self):
        return self.title

    def save(self, *args, **kwargs):
        """Auto-generate thumbnail when video is saved"""
        is_new = self.pk is None
        super().save(*args, **kwargs)
        
        if self.video_file and not self.thumbnail:
            self.generate_thumbnail()

    def generate_thumbnail(self):
        """Generate thumbnail from video file using ffmpeg"""
        if not self.video_file:
            return False

        video_path = self.video_file.path
        
        video_basename = os.path.basename(video_path)
        thumb_filename = os.path.splitext(video_basename)[0] + '_thumb.jpg'
        thumb_relative = os.path.join('videos', 'thumbnails', thumb_filename)
        thumb_path = os.path.join(settings.MEDIA_ROOT, thumb_relative)

        os.makedirs(os.path.dirname(thumb_path), exist_ok=True)

        try:
            subprocess.run([
                'ffmpeg',
                '-i', video_path,
                '-ss', '00:00:01',
                '-vframes', '1',
                '-vf', 'scale=1200:630:force_original_aspect_ratio=decrease',
                '-q:v', '2',
                '-y',
                thumb_path
            ], check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30)

            self.thumbnail = thumb_relative
            super().save(update_fields=['thumbnail'])
            return True

        except subprocess.CalledProcessError as e:
            print(f"Error generating thumbnail for {self.title}: {e}")
            return False
        except Exception as e:
            print(f"Unexpected error generating thumbnail: {e}")
            return False
