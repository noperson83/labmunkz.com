from django.contrib import admin
from .models import AudioFile, Stem, Video


class StemInline(admin.TabularInline):
    model = Stem
    extra = 0
    fields = ('stem_type', 'audio_file', 'volume')


class AudioFileAdmin(admin.ModelAdmin):
    list_display = ('title', 'artist', 'album', 'genre', 'group_album', 'track_number', 'munk', 'is_playlist_hidden', 'up_date')
    list_filter = ('is_playlist_hidden',)
    
    fieldsets = [
        (None,               {'fields': ['title', 'artist', 'album', 'genre', 'group_album', 'track_number', 'munk', 'contact_email', 'up_date']}),
        ('file',             {'fields': ['audio_file', 'album_art', 'is_playlist_hidden']}),
        ('information',      {'fields': ['year', 'comment', 'composer', 'lyrics', 'album_artist', 
                                         'disc_number', 'publisher', 'original_artist', 'encoded_by', 
                                         'discript', 'rms_list', 'rms_bass', 'rms_mid', 'rms_treble', 'heard','likes', 'nots', 'dls'], 'classes': ['collapse']}),
    ]
    search_fields = ['title', 'group_album', 'track_number']
    inlines = [StemInline]


@admin.register(Video)
class VideoAdmin(admin.ModelAdmin):
    list_display = ['title', 'group', 'published_date']
    list_filter = ['group', 'published_date']
    search_fields = ['title', 'description']
    readonly_fields = ['thumbnail', 'published_date']


# Register AudioFile
admin.site.register(AudioFile, AudioFileAdmin)


@admin.register(Stem)
class StemAdmin(admin.ModelAdmin):
    list_display = ('audio', 'stem_type', 'audio_file', 'volume', 'created_at')
    list_filter = ('stem_type',)
    search_fields = ('audio__title', 'audio__artist')
