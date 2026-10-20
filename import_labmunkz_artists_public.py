from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import unquote, urljoin, urlparse
from urllib.request import Request, urlopen
import os
import re

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "labmunkznetwork.settings")
import django
from django.apps import apps

if not apps.ready:
    django.setup()

from django.conf import settings
from django.contrib.auth import get_user_model
from group.models import Group


SOURCE_BASE = os.environ.get("LABMUNKZ_SOURCE_BASE", "https://labmunkz.com")
MEDIA_ROOT = Path(settings.MEDIA_ROOT)


class MemberParser(HTMLParser):
    def __init__(self, page_url):
        super().__init__()
        self.page_url = page_url
        self.members = {}
        self._href = None
        self._text = ""

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        href = attr.get("href", "")
        if tag == "a" and href.startswith("/munkz/artist/"):
            self._href = href
            self._text = ""
            old_id = int(href.rstrip("/").split("/")[-1])
            self.members.setdefault(old_id, {"old_id": old_id, "name": "", "profile_url": ""})
        if tag == "img" and self._href and attr.get("src"):
            old_id = int(self._href.rstrip("/").split("/")[-1])
            member = self.members.setdefault(old_id, {"old_id": old_id, "name": "", "profile_url": ""})
            member["profile_url"] = urljoin(self.page_url, attr["src"])
            if attr.get("alt") and not member["name"]:
                member["name"] = attr["alt"].strip()

    def handle_data(self, data):
        if self._href:
            clean = " ".join(data.split())
            if clean:
                self._text += clean + " "

    def handle_endtag(self, tag):
        if tag == "a" and self._href:
            old_id = int(self._href.rstrip("/").split("/")[-1])
            member = self.members.setdefault(old_id, {"old_id": old_id, "name": "", "profile_url": ""})
            text = self._text.strip()
            if text:
                member["name"] = text
            self._href = None
            self._text = ""


class ArtistDetailParser(HTMLParser):
    def __init__(self, page_url):
        super().__init__()
        self.page_url = page_url
        self.artist_name = ""
        self.bio = ""
        self.links = []
        self._capture = None
        self._href = None
        self._href_text = ""

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = attr.get("class", "")
        if tag == "h1" and "artist-name" in classes:
            self._capture = "artist_name"
        elif tag == "p" and "bio" in classes:
            self._capture = "bio"
        elif tag == "a" and attr.get("href"):
            self._href = urljoin(self.page_url, attr["href"])
            self._href_text = ""

    def handle_data(self, data):
        clean = " ".join(data.split())
        if not clean:
            return
        if self._capture == "artist_name":
            self.artist_name += clean + " "
        elif self._capture == "bio":
            self.bio += clean + " "
        if self._href:
            self._href_text += clean + " "

    def handle_endtag(self, tag):
        if tag in {"h1", "p"}:
            self._capture = None
        if tag == "a" and self._href:
            self.links.append((self._href_text.strip(), self._href))
            self._href = None
            self._href_text = ""


def fetch(url):
    request = Request(url, headers={"User-Agent": "LabMunkzArtistImporter/1.0"})
    with urlopen(request, timeout=45) as response:
        return response.read()


def parse_page(url, parser_class):
    parser = parser_class(url)
    parser.feed(fetch(url).decode("utf-8", "replace"))
    return parser


def media_relative_path(url):
    path = unquote(urlparse(url).path)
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


def slug_email(name):
    if "@" in name:
        return name.strip().lower()
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return f"{slug}@labmunkz.local"


def name_parts(name):
    parts = name.split()
    if not parts:
        return "", ""
    if len(parts) == 1:
        return parts[0], ""
    return parts[0], " ".join(parts[1:])


def socials_from_links(links):
    socials = {
        "website": "",
        "facebook_url": "",
        "instagram_url": "",
        "twitter_url": "",
        "youtube_url": "",
        "spotify_url": "",
    }
    for _, href in links:
        lowered = href.lower()
        if "facebook.com" in lowered:
            socials["facebook_url"] = href
        elif "instagram.com" in lowered:
            socials["instagram_url"] = href
        elif "twitter.com" in lowered or "x.com" in lowered:
            socials["twitter_url"] = href
        elif "youtube.com" in lowered or "youtu.be" in lowered:
            socials["youtube_url"] = href
        elif "spotify.com" in lowered:
            socials["spotify_url"] = href
        elif lowered.startswith("http"):
            socials["website"] = href
    return socials


GROUP_PAGES = {
    "Lab Munkz": f"{SOURCE_BASE}/group/group-detail/1",
    "Jivin Scientists": f"{SOURCE_BASE}/group/group-detail/2",
    "Photonic": f"{SOURCE_BASE}/group/group-detail/6",
}


def import_artists():
    User = get_user_model()
    imported = 0
    for group_name, group_url in GROUP_PAGES.items():
        group = Group.objects.get(group_name=group_name)
        member_parser = parse_page(group_url, MemberParser)
        for member in sorted(member_parser.members.values(), key=lambda row: row["old_id"]):
            name = member["name"].strip()
            if not name:
                continue
            detail = None
            detail_url = f"{SOURCE_BASE}/munkz/artist/{member['old_id']}"
            try:
                detail = parse_page(detail_url, ArtistDetailParser)
            except (HTTPError, URLError, TimeoutError) as exc:
                print(f"artist-detail-skip {member['old_id']} {type(exc).__name__}: {exc}")
            first_name, last_name = name_parts(name)
            socials = socials_from_links(detail.links if detail else [])
            profile_path = download_media(member["profile_url"])
            bio = "Imported from the old LabMunkzInk public artist/member catalog."
            if detail and detail.bio.strip():
                bio = detail.bio.strip()
            artist, created = User.objects.update_or_create(
                email=slug_email(name),
                defaults={
                    "stage_name": name,
                    "first_name": first_name,
                    "last_name": last_name,
                    "bio": bio,
                    "profile_pic": profile_path,
                    "website": socials["website"],
                    "facebook_url": socials["facebook_url"],
                    "instagram_url": socials["instagram_url"],
                    "twitter_url": socials["twitter_url"],
                    "youtube_url": socials["youtube_url"],
                    "spotify_url": socials["spotify_url"],
                    "group": group,
                    "is_active": False,
                },
            )
            if created or not artist.password:
                artist.set_unusable_password()
                artist.save(update_fields=["password"])
            imported += 1
            print(f"artist-imported old={member['old_id']} {name} email={artist.email} group={group.group_name}")
    return imported


if __name__ == "__main__":
    print(f"done artists_imported={import_artists()}")
