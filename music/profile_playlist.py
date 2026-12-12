def profile_playlist(tracks):
    def order(song):
        album = song.group_album
        number = str(song.track_number).split('/', 1)[0].strip()
        return (-(album.release_date.toordinal() if album and album.release_date else 0),
                -(song.group_album_id or 0), int(number) if number.isdecimal() else 9999, song.pk)
    return sorted(tracks.exclude(audio_file='').exclude(audio_file__isnull=True).select_related('group_album'), key=order)
