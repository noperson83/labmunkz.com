from datetime import date, timedelta
from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlparse
from urllib.request import Request, urlopen
import os
import re

from django.conf import settings
from django.contrib.auth import get_user_model
from django.utils import timezone

from group.models import Album, Genre, Group
from music.models import AudioFile


SOURCE_BASE = os.environ.get("LABMUNKZ_SOURCE_BASE", "https://labmunkz.com")
MEDIA_ROOT = Path(settings.MEDIA_ROOT)


LAB_MUNKZ_SUMMARY = (
    "LabMunkzInk has been moving in the underground with loopers, guitars, "
    "turntables, and vocal performances. The sound blends old-school hip-hop "
    "roots with modern experiments, live performance energy, and Tucson "
    "collaboration."
)


ALBUMS = [
    {
        "title": "De La Nada",
        "old_id": 8,
        "release_date": date(2024, 12, 22),
        "duration": "0:36:24",
        "total_tracks": 6,
        "record_label": "",
    },
    {
        "title": "On Big Brothers Radio",
        "old_id": 7,
        "release_date": date(2024, 9, 6),
        "duration": "0:56:52",
        "total_tracks": 19,
        "record_label": "",
        "description": (
            "Andy Big Brother Beats Dominguez project with Lab Munkz, Dj Prado, "
            "Marcus Lovato, St. Dominic, Nesto Equis, Jivin Scientists family, "
            "Moses, and Tucson/ABQ collaborators."
        ),
    },
    {
        "title": "Dowsing",
        "old_id": 6,
        "release_date": date(2024, 8, 12),
        "duration": "2:02:02",
        "total_tracks": 17,
        "record_label": "",
    },
    {
        "title": "Almanac",
        "old_id": 5,
        "release_date": date(2024, 8, 12),
        "duration": "0:54:25",
        "total_tracks": 16,
        "record_label": "",
    },
    {
        "title": "Ravens Nest",
        "old_id": 3,
        "release_date": date(2020, 8, 11),
        "duration": "0:36:05",
        "total_tracks": 11,
        "record_label": "LMI",
    },
    {
        "title": "Donations",
        "old_id": 2,
        "release_date": date(2024, 8, 11),
        "duration": "1:20:09",
        "total_tracks": 24,
        "record_label": "LMI",
        "description": "A Lab Munkz collection connected to the Jivin Scientists family.",
    },
    {
        "title": "The Doll-Hair Show",
        "old_id": 1,
        "release_date": date(2004, 8, 11),
        "duration": "0:36:24",
        "total_tracks": 15,
        "record_label": "LMI",
        "description": "Early Lab Munkz release imported from the LabMunkzInk catalog.",
    },
]


class PageParser(HTMLParser):
    def __init__(self, page_url):
        super().__init__()
        self.page_url = page_url
        self.links = []
        self.assets = []
        self.tracks = []
        self.text_parts = []
        self._href = None
        self._link_text = ""
        self._track = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "a":
            self._href = attr.get("href", "")
            self._link_text = ""
        for key in ("src", "href", "data-src", "songart"):
            if attr.get(key):
                self.assets.append((tag, key, urljoin(self.page_url, attr[key])))
        if tag == "li" and attr.get("data-src"):
            self._track = {
                "title": attr.get("songtitle", "").strip(),
                "album": attr.get("songalbum", "").strip(),
                "artist": attr.get("songartist", "").strip() or "Lab Munkz",
                "audio_url": urljoin(self.page_url, attr["data-src"]),
                "cover_url": urljoin(self.page_url, attr.get("songart", "")) if attr.get("songart") else "",
                "text": "",
            }
            self.tracks.append(self._track)
        if tag in ("h1", "h2", "h3", "p", "li", "td", "th", "tr", "span", "div"):
            self.text_parts.append("\n")

    def handle_data(self, data):
        clean = " ".join(data.split())
        if not clean:
            return
        self.text_parts.append(clean + " ")
        if self._href is not None:
            self._link_text += clean + " "
        if self._track is not None:
            self._track["text"] += clean + " "

    def handle_endtag(self, tag):
        if tag == "a" and self._href is not None:
            self.links.append((self._link_text.strip(), urljoin(self.page_url, self._href)))
            self._href = None
        if tag == "li":
            self._track = None

    @property
    def text(self):
        return " ".join(" ".join(self.text_parts).split())


def fetch(url):
    request = Request(url, headers={"User-Agent": "LabMunkzCatalogImporter/1.0"})
    with urlopen(request, timeout=45) as response:
        return response.read()


def media_relative_path(url):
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
    try:
        target.write_bytes(fetch(url))
    except (HTTPError, URLError, TimeoutError) as exc:
        print(f"media-skip {url} {type(exc).__name__}: {exc}")
        return ""
    return rel_path


def parse_duration(value):
    hours, minutes, seconds = [int(part) for part in value.split(":")]
    return timedelta(hours=hours, minutes=minutes, seconds=seconds)


def parse_page(url):
    html = fetch(url).decode("utf-8", "replace")
    parser = PageParser(url)
    parser.feed(html)
    return parser


def first_media(parser, patterns):
    for _, _, url in parser.assets:
        lowered = url.lower()
        if any(pattern in lowered for pattern in patterns):
            return url
    return ""


def infer_track_number(track, fallback):
    rel = media_relative_path(track["audio_url"])
    stem = Path(rel).stem
    matches = re.findall(r"(?:^|[_-])(\d{1,2})(?=[_-])", stem)
    if not matches:
        start_match = re.match(r"^(\d{1,2})", stem)
        if start_match:
            matches = [start_match.group(1)]
    number = matches[-1] if matches else str(fallback)
    return f"{int(number):02d}" if number.isdigit() else f"{fallback:02d}"


def clean_track_title(track):
    if track["title"]:
        return track["title"]
    rel = media_relative_path(track["audio_url"])
    stem = Path(rel).stem
    stem = re.sub(r"^.*?(\d{1,2})[_-]", "", stem)
    return stem.replace("_", " ").replace("-", " ").strip() or "Untitled"


def create_artist(email, stage_name, first_name, last_name, bio, group, profile_url="", socials=None):
    socials = socials or {}
    User = get_user_model()
    profile_path = download_media(profile_url) if profile_url else ""
    artist, created = User.objects.update_or_create(
        email=email,
        defaults={
            "stage_name": stage_name,
            "first_name": first_name,
            "last_name": last_name,
            "bio": bio,
            "profile_pic": profile_path,
            "website": socials.get("website", ""),
            "facebook_url": socials.get("facebook_url", ""),
            "instagram_url": socials.get("instagram_url", ""),
            "twitter_url": socials.get("twitter_url", ""),
            "youtube_url": socials.get("youtube_url", ""),
            "spotify_url": socials.get("spotify_url", ""),
            "group": group,
            "is_active": False,
        },
    )
    if created or not artist.password:
        artist.set_unusable_password()
        artist.save(update_fields=["password"])
    return artist


def import_groups():
    lab_page = parse_page(f"{SOURCE_BASE}/group/group-detail/1")
    lab_logo = download_media(first_media(lab_page, ["music/lab_munkz/munkz.jpg"]))
    lab_group, _ = Group.objects.update_or_create(
        group_name="Lab Munkz",
        defaults={
            "group_url": "https://labmunkz.com",
            "logo": lab_logo or "home/images/LMNlogo.jpg",
            "button": lab_logo or "home/images/LMNlogo.jpg",
            "background_image": "",
            "first_name": "Lab Munkz",
            "last_name": "",
            "contact_email": "labmunkzink@gmail.com",
            "contact_phone": "",
            "billing_address_city": "Tucson",
            "billing_address_state": "Arizona",
            "summary": LAB_MUNKZ_SUMMARY,
            "date_of_contact": date.today(),
            "facebook_url": "https://www.facebook.com/DrMarcusLovato",
            "instagram_url": "https://www.instagram.com/drnoperson",
            "youtube_url": "https://www.youtube.com/@drnoperson",
            "spotify_url": "https://open.spotify.com/artist/5SdRCIt3iPcBfBSd1CzfmZ",
            "apple_music_url": "https://music.apple.com/us/artist/jivin-scientists/306808054",
        },
    )

    photonic_group, _ = Group.objects.update_or_create(
        group_name="Photonic",
        defaults={
            "group_url": "",
            "logo": "home/images/LMNlogo.jpg",
            "button": "home/images/LMNlogo.jpg",
            "background_image": "",
            "first_name": "Old School",
            "last_name": "",
            "contact_email": "",
            "contact_phone": "",
            "summary": "Moses and Photonic catalog information imported from the old LabMunkzInk group page.",
            "date_of_contact": date.today(),
        },
    )
    return lab_group, photonic_group


def import_artists(lab_group, photonic_group):
    admin = get_user_model().objects.filter(email__iexact="Marcus@noperson.com").first()
    if admin and admin.group_id is None:
        admin.group = lab_group
        admin.save(update_fields=["group"])

    st_dom = create_artist(
        "st-dom@labmunkz.local",
        "St Dom",
        "St",
        "Dom",
        "St Dom is part of the Lab Munkz catalog and Tucson collaboration history.",
        lab_group,
        socials={
            "facebook_url": "https://www.facebook.com/LABMUNKZink",
            "instagram_url": "https://www.instagram.com/wwwlabmunkzartcom/",
        },
    )
    moses = create_artist(
        "moses-g@labmunkz.local",
        "Moses G",
        "Moses",
        "G",
        "Moses G is connected to the Photonic group and appears across the Lab Munkz catalog.",
        photonic_group,
        f"{SOURCE_BASE}/media/solo/mosesnone/profile_pics/RN6.jpg",
    )
    return st_dom, moses


def import_album(group, genre, album_data, owner):
    source_url = f"{SOURCE_BASE}/group/album-detail/{album_data['old_id']}"
    parser = parse_page(source_url)
    cover_url = first_media(parser, ["album_covers/"])
    cover_path = download_media(cover_url)
    description = album_data.get("description") or f"Imported from the old LabMunkzInk catalog. Source: {source_url}"
    album, _ = Album.objects.update_or_create(
        group=group,
        title=album_data["title"],
        defaults={
            "release_date": album_data["release_date"],
            "cover_art": cover_path or group.logo.name or "home/images/LMNlogo.jpg",
            "description": description,
            "record_label": album_data.get("record_label", ""),
            "total_tracks": album_data["total_tracks"],
            "duration": parse_duration(album_data["duration"]),
            "spotify_link": album_data.get("spotify_link", ""),
            "apple_music_link": album_data.get("apple_music_link", ""),
        },
    )
    album.genre.set([genre])

    imported = 0
    for index, track in enumerate(parser.tracks, start=1):
        title = clean_track_title(track)
        track_number = infer_track_number(track, index)
        audio_path = download_media(track["audio_url"])
        album_art_path = download_media(track.get("cover_url", "")) or cover_path
        AudioFile.objects.update_or_create(
            group_album=album,
            track_number=track_number,
            defaults={
                "title": title,
                "artist": "Lab Munkz",
                "album": album.title,
                "genre": "a",
                "year": str(album.release_date.year),
                "comment": f"Imported from {track['audio_url']}",
                "album_artist": "Lab Munkz",
                "publisher": album.record_label or "LMI",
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


def run():
    owner = get_user_model().objects.order_by("id").first()
    lab_group, photonic_group = import_groups()
    st_dom, moses = import_artists(lab_group, photonic_group)
    genre, _ = Genre.objects.get_or_create(name="Hip-Hop", defaults={"description": "Hip-Hop"})

    total_tracks = 0
    for album_data in ALBUMS:
        album, imported = import_album(lab_group, genre, album_data, owner)
        print(f"album: {album.title} tracks: {imported}")
        total_tracks += imported

    print(f"lab_group_id={lab_group.id} photonic_group_id={photonic_group.id}")
    print(f"st_dom_id={st_dom.id} moses_id={moses.id}")
    print(f"lab_albums={len(ALBUMS)} lab_track_rows={total_tracks}")


run()
