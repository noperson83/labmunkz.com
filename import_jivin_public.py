from datetime import date, datetime, time, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse
from urllib.request import Request, urlopen
import os

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from group.models import Album, Genre, Group
from music.models import AudioFile
from schedule.models import Calendar, Event


SOURCE_BASE = os.environ.get("LABMUNKZ_SOURCE_BASE", "https://labmunkz.com")
GROUP_SOURCE_URL = f"{SOURCE_BASE}/group/group-detail/2"
MEDIA_ROOT = Path(settings.MEDIA_ROOT)


GROUP_SUMMARY = (
    "Jivin Scientists are a Tucson, Arizona hip-hop group formed in 1998. "
    "The music is built like research: study the foundation, understand the "
    "craft, then push it forward with honest work and original perspective. "
    "The group has moved through Tucson and Southwest stages including Club "
    "Congress, Hotel Congress, 191 Toole, The Rialto Theatre, Gallup events, "
    "and Strange Famous-connected bills."
)


ALBUMS = [
    {
        "title": "Jivin Wonderland",
        "source_url": f"{SOURCE_BASE}/group/album-detail/12",
        "release_date": date(2011, 3, 1),
        "duration": "1:17:56",
        "total_tracks": 20,
        "record_label": "",
        "cover_url": f"{SOURCE_BASE}/media/jivin_scientist/album_covers/WLcover.JPG",
    },
    {
        "title": "Thirsty",
        "source_url": f"{SOURCE_BASE}/group/album-detail/11",
        "release_date": date(2015, 3, 1),
        "duration": "0:45:45",
        "total_tracks": 18,
        "record_label": "",
        "cover_url": f"{SOURCE_BASE}/media/jivin_scientist/album_covers/Thirsty-Cover.png",
    },
    {
        "title": "The Paragraph",
        "source_url": f"{SOURCE_BASE}/group/album-detail/10",
        "release_date": date(2003, 2, 26),
        "duration": "0:45:45",
        "total_tracks": 13,
        "record_label": "",
        "cover_url": f"{SOURCE_BASE}/media/jivin_scientist/album_covers/para_cover.png",
    },
    {
        "title": "Monsters",
        "source_url": f"{SOURCE_BASE}/group/album-detail/9",
        "release_date": date(2006, 2, 26),
        "duration": "0:45:45",
        "total_tracks": 13,
        "record_label": "",
        "cover_url": "",
    },
    {
        "title": "Good 4 Nothing",
        "source_url": f"{SOURCE_BASE}/group/album-detail/4",
        "release_date": date(2001, 8, 12),
        "duration": "1:02:02",
        "total_tracks": 13,
        "record_label": "Jivin Music",
        "cover_url": f"{SOURCE_BASE}/media/album_covers/goodfornothing.jpg",
        "spotify_link": "https://open.spotify.com/artist/5SdRCIt3iPcBfBSd1CzfmZ",
        "apple_music_link": "https://music.apple.com/us/artist/jivin-scientists/306808054",
    },
]


EVENTS = [
    ("2025-07-12", "The Strange Famous Beach Bash", "South Kingstown", "RI"),
    ("2025-03-05", "191 Toole", "Tucson", "AZ"),
    ("2024-08-03", "Levitt AMP Gallup Music Series", "Gallup", "NM"),
    ("2023-09-01", "Hotel Congress", "Tucson", "AZ"),
    ("2023-04-15", "Quarters Arcade Bar - Downtown", "Salt Lake City", "UT"),
    ("2019-10-26", "El Morro Theatre", "Gallup", "NM"),
    ("2019-08-08", "Talib Kweli @ The Rialto Theatre", "Tucson", "AZ"),
    ("2018-10-29", "Four Fists (P.O.S/ Astronautalis) @ 191 Toole", "Tucson", "AZ"),
    ("2013-01-28", "Jugg Show", "Gallup", "NM"),
    ("2012-01-25", "Jivin Show", "Gallup", "NM"),
]


class TrackParser(HTMLParser):
    def __init__(self, page_url):
        super().__init__()
        self.page_url = page_url
        self.tracks = []
        self.current_track = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "li" and attr.get("data-src"):
            self.current_track = {
                "title": attr.get("songtitle", "").strip(),
                "album": attr.get("songalbum", "").strip(),
                "artist": attr.get("songartist", "").strip(),
                "audio_url": urljoin(self.page_url, attr["data-src"]),
                "cover_url": urljoin(self.page_url, attr.get("songart", "")) if attr.get("songart") else "",
                "text": "",
            }
            self.tracks.append(self.current_track)

    def handle_endtag(self, tag):
        if tag == "li":
            self.current_track = None

    def handle_data(self, data):
        if self.current_track:
            self.current_track["text"] += " ".join(data.split()) + " "


def fetch(url):
    req = Request(url, headers={"User-Agent": "LabMunkzCatalogImporter/1.0"})
    with urlopen(req, timeout=30) as response:
        return response.read()


def media_relative_path(url):
    if not url:
        return ""
    parsed = urlparse(url)
    path = unquote(parsed.path)
    if not path.startswith("/media/"):
        return ""
    return path.removeprefix("/media/").lstrip("/")


def download_media(url):
    rel_path = media_relative_path(url)
    if not rel_path:
        return ""

    target = MEDIA_ROOT / rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size > 0:
        return rel_path

    data = fetch(url)
    target.write_bytes(data)
    return rel_path


def parse_duration(value):
    hours, minutes, seconds = [int(part) for part in value.split(":")]
    return timedelta(hours=hours, minutes=minutes, seconds=seconds)


def clean_track_title(track):
    if track["title"]:
        return track["title"]
    stem = Path(media_relative_path(track["audio_url"])).stem
    stem = stem.replace("_", " ").replace("-", " ")
    return stem.lstrip("0123456789 .-").strip() or "Untitled"


def import_group():
    logo_path = download_media(f"{SOURCE_BASE}/media/jivin_scientist/OIP_1_mSgxrbo.jpg")
    hero_path = download_media(f"{SOURCE_BASE}/media/jivin_scientist/1200x630cw.png")
    background_path = download_media(f"{SOURCE_BASE}/media/jivin_scientist/481158541_1281981660120534_77496_J3ZrKPj.jpg")
    group, _ = Group.objects.update_or_create(
        group_name="Jivin Scientists",
        defaults={
            "group_url": "http://www.jivinmusic.com",
            "logo": hero_path or logo_path or "home/images/LMNlogo.jpg",
            "button": logo_path or "home/images/LMNlogo.jpg",
            "background_image": background_path or "",
            "first_name": "Jivin Music",
            "last_name": "",
            "contact_email": "",
            "contact_phone": "",
            "billing_address_city": "Tucson",
            "billing_address_state": "AZ",
            "summary": GROUP_SUMMARY,
            "date_of_contact": date.today(),
            "facebook_url": "https://www.facebook.com/jivinscientists",
            "instagram_url": "https://www.instagram.com/jivinscientists/",
            "twitter_url": "https://twitter.com/jivinscientists",
            "youtube_url": "https://www.youtube.com/channel/UCMIwYm-_UBiA9-O6kti7n5g",
            "spotify_url": "https://open.spotify.com/artist/5SdRCIt3iPcBfBSd1CzfmZ",
            "apple_music_url": "https://music.apple.com/us/artist/jivin-scientists/306808054",
            "soundcloud_url": "https://soundcloud.com/jivin-scientists-1",
            "bandcamp_url": "https://jivinscientists1.bandcamp.com/",
            "tidal_url": "https://www.bandsintown.com/a/1331429-jivin-scientists?came_from=251&utm_medium=web&utm_source=artist_event_page&utm_campaign=artist",
            "shazam_url": "https://www.shazam.com/artist/-/306808054?utm_source=bandsintown",
        },
    )
    return group


def import_artist(email, stage_name, first_name, profile_url, bio, group):
    User = get_user_model()
    profile_path = download_media(profile_url)
    artist, created = User.objects.update_or_create(
        email=email,
        defaults={
            "stage_name": stage_name,
            "first_name": first_name,
            "last_name": "JS",
            "bio": bio,
            "profile_pic": profile_path,
            "website": "http://www.jivinmusic.com",
            "group": group,
            "instagram_url": "https://www.instagram.com/jivinscientists/",
            "youtube_url": "https://www.youtube.com/channel/UCMIwYm-_UBiA9-O6kti7n5g",
            "spotify_url": "https://open.spotify.com/artist/5SdRCIt3iPcBfBSd1CzfmZ",
            "is_active": False,
            "has_calendar_access": False,
            "has_task_management": False,
        },
    )
    if created or not artist.password:
        artist.set_unusable_password()
        artist.save(update_fields=["password"])
    return artist


def import_album(group, genre, album_data, owner):
    cover_path = download_media(album_data.get("cover_url", ""))
    fallback_cover = group.logo.name if group.logo else ""
    album, _ = Album.objects.update_or_create(
        group=group,
        title=album_data["title"],
        defaults={
            "release_date": album_data["release_date"],
            "cover_art": cover_path or fallback_cover or "home/images/LMNlogo.jpg",
            "description": f"Imported from the LabMunkzInk Jivin catalog. Source: {album_data['source_url']}",
            "record_label": album_data.get("record_label", ""),
            "total_tracks": album_data["total_tracks"],
            "duration": parse_duration(album_data["duration"]),
            "spotify_link": album_data.get("spotify_link", ""),
            "apple_music_link": album_data.get("apple_music_link", ""),
        },
    )
    album.genre.set([genre])

    html = fetch(album_data["source_url"]).decode("utf-8", "replace")
    parser = TrackParser(album_data["source_url"])
    parser.feed(html)

    imported = 0
    for index, track in enumerate(parser.tracks, start=1):
        title = clean_track_title(track)
        audio_path = download_media(track["audio_url"])
        album_art_path = download_media(track.get("cover_url", "")) or cover_path or fallback_cover
        AudioFile.objects.update_or_create(
            group_album=album,
            track_number=f"{index:02d}",
            defaults={
                "title": title,
                "artist": "Jivin Scientists",
                "album": album.title,
                "genre": "a",
                "year": str(album.release_date.year),
                "comment": f"Imported from {track['audio_url']}",
                "album_artist": "Jivin Scientists",
                "publisher": album.record_label or "Jivin Music",
                "contact_email": "",
                "album_art": album_art_path,
                "audio_file": audio_path,
                "discript": f"{album.title} track imported from the LabMunkzInk catalog.",
                "up_date": timezone.now(),
                "group_album": album,
                "munk": owner,
            },
        )
        imported += 1
    return album, imported


def import_events(group, artists, owner):
    calendar = Calendar.objects.get_or_create_calendar_for_object(
        group,
        name=f"{group.group_name} Calendar",
    )
    imported = 0
    for day, title, city, state in EVENTS:
        event_date = datetime.strptime(day, "%Y-%m-%d").date()
        start = timezone.make_aware(datetime.combine(event_date, time(20, 0)))
        event, _ = Event.objects.update_or_create(
            calendar=calendar,
            title=title,
            start=start,
            defaults={
                "end": start + timedelta(hours=3),
                "text": f"{city}, {state}",
                "details": f"{title} - {city}, {state}. Imported from {GROUP_SOURCE_URL}",
                "description": f"{group.group_name} event in {city}, {state}.",
                "creator": owner,
                "lead": owner,
                "visibility": "public",
                "color_event": "#7f2325",
            },
        )
        event.artist.set(artists)
        for artist in artists:
            artist.events.add(event)
        imported += 1
    return imported


def run():
    owner = get_user_model().objects.order_by("id").first()
    group = import_group()
    phen = import_artist(
        "phen-js@labmunkz.local",
        "Phen JS",
        "Phen",
        f"{SOURCE_BASE}/media/jivin_scientist/phennone/profile_pics/para_cover.png",
        "Phen JS is a Jivin Scientists member tied to the group's Tucson hip-hop catalog and live history.",
        group,
    )
    runt = import_artist(
        "runt-js@labmunkz.local",
        "Runt JS",
        "Runt",
        f"{SOURCE_BASE}/media/jivin_scientist/runtnone/profile_pics/WLcover.JPG",
        "Runt JS is a Jivin Scientists member tied to the group's Tucson hip-hop catalog and live history.",
        group,
    )
    genre, _ = Genre.objects.get_or_create(name="Hip-Hop", defaults={"description": "Hip-Hop"})

    total_tracks = 0
    for album_data in ALBUMS:
        album, imported = import_album(group, genre, album_data, owner)
        print(f"album: {album.title} tracks: {imported}")
        total_tracks += imported

    event_count = import_events(group, [phen, runt], owner)
    print(f"group_id={group.id}")
    print(f"phen_id={phen.id} runt_id={runt.id}")
    print(f"albums={len(ALBUMS)} tracks={total_tracks} events={event_count}")


run()
