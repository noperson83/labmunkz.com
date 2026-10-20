from html.parser import HTMLParser
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote, unquote, urljoin, urlparse
from urllib.request import Request, urlopen
import os
import re
import subprocess

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "labmunkznetwork.settings")
import django
from django.apps import apps

if not apps.ready:
    django.setup()

from django.conf import settings
from group.models import Group
from music.models import Video


SOURCE_BASE = os.environ.get("LABMUNKZ_SOURCE_BASE", "https://labmunkz.com")
SOURCE_VIDEO_PAGE = f"{SOURCE_BASE}/music/videos/"
MEDIA_ROOT = Path(settings.MEDIA_ROOT)


class VideoGalleryParser(HTMLParser):
    def __init__(self, page_url):
        super().__init__()
        self.page_url = page_url
        self.items = []
        self._current = None
        self._capture_title = False
        self._title_text = ""

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = attr.get("class", "")
        if tag == "li" and "video-item" in classes and attr.get("data-src"):
            self._current = {
                "source_url": urljoin(self.page_url, attr["data-src"]),
                "title": attr.get("data-title", "").strip(),
                "playlist_text": "",
            }
            self.items.append(self._current)
        if self._current is not None and tag == "p" and "track-title" in classes:
            self._capture_title = True
            self._title_text = ""

    def handle_data(self, data):
        if self._capture_title:
            self._title_text += data

    def handle_endtag(self, tag):
        if tag == "p" and self._capture_title:
            self._current["playlist_text"] = " ".join(self._title_text.split())
            self._capture_title = False
        if tag == "li":
            self._current = None


def fetch(url):
    request = Request(url, headers={"User-Agent": "LabMunkzVideoImporter/1.0"})
    with urlopen(request, timeout=60) as response:
        return response.read()


def parse_video_page():
    html = fetch(SOURCE_VIDEO_PAGE).decode("utf-8", "replace")
    parser = VideoGalleryParser(SOURCE_VIDEO_PAGE)
    parser.feed(html)
    unique = {}
    for item in parser.items:
        rel_path = media_relative_path(item["source_url"])
        if not rel_path or rel_path in unique:
            continue
        title = clean_title(item["title"] or item["playlist_text"] or Path(rel_path).stem)
        unique[rel_path] = {
            "title": title,
            "source_url": item["source_url"],
            "source_rel_path": rel_path,
        }
    return list(unique.values())


def media_relative_path(url):
    path = unquote(urlparse(url).path)
    if not path.startswith("/media/"):
        return ""
    return path.removeprefix("/media/").lstrip("/")


def clean_title(value):
    value = re.sub(r"^\d+\s*-\s*", "", value).replace("▶", "")
    value = " ".join(value.replace("_", " ").split())
    return value.strip() or "Untitled Video"


def source_url_for_rel_path(rel_path):
    parts = [quote(part) for part in Path(rel_path).parts]
    return f"{SOURCE_BASE}/media/{'/'.join(parts)}"


def download_thumbnail(source_rel_path):
    source_path = Path(source_rel_path)
    thumb_name = f"{source_path.stem}_thumb.jpg"
    thumb_rel_path = Path("videos") / "thumbnails" / thumb_name
    thumb_source = source_url_for_rel_path(str(thumb_rel_path))
    target = MEDIA_ROOT / thumb_rel_path
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() and target.stat().st_size > 0:
        return str(thumb_rel_path)
    try:
        target.write_bytes(fetch(thumb_source))
        return str(thumb_rel_path)
    except (HTTPError, URLError, TimeoutError) as exc:
        print(f"thumbnail-skip {thumb_source} {type(exc).__name__}: {exc}")
        return ""


def transcode_video(item):
    source_rel = item["source_rel_path"]
    source_filename = Path(source_rel).name
    target_rel = Path("videos") / source_filename
    target = MEDIA_ROOT / target_rel
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists() and target.stat().st_size > 0:
        print(f"video-existing {target_rel}")
        return str(target_rel)

    tmp_target = target.with_name(f"{target.stem}.partial{target.suffix}")
    if tmp_target.exists():
        tmp_target.unlink()

    command = [
        "ffmpeg",
        "-hide_banner",
        "-loglevel",
        "warning",
        "-nostdin",
        "-y",
        "-i",
        item["source_url"],
        "-vf",
        "scale='min(960,iw)':-2",
        "-c:v",
        "libx264",
        "-preset",
        "ultrafast",
        "-b:v",
        "900k",
        "-maxrate",
        "1200k",
        "-bufsize",
        "1800k",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-b:a",
        "112k",
        "-movflags",
        "+faststart",
        str(tmp_target),
    ]
    print(f"video-transcode {source_filename}")
    subprocess.run(command, check=True, timeout=60 * 90)
    os.replace(tmp_target, target)
    return str(target_rel)


def import_videos():
    lab_group = Group.objects.get(group_name="Lab Munkz")
    imported = 0
    skipped = 0
    for item in parse_video_page():
        existing = Video.objects.filter(video_file=f"videos/{Path(item['source_rel_path']).name}").first()
        if existing:
            print(f"db-existing {existing.pk} {existing.title}")
            skipped += 1
            continue
        video_rel_path = transcode_video(item)
        thumb_rel_path = download_thumbnail(item["source_rel_path"])
        Video.objects.update_or_create(
            title=item["title"],
            defaults={
                "description": f"Imported from the old LabMunkzInk video gallery. Source: {item['source_url']}",
                "group": lab_group,
                "video_file": video_rel_path,
                "thumbnail": thumb_rel_path,
            },
        )
        imported += 1
        print(f"db-imported {item['title']} -> {video_rel_path}")
    return imported, skipped


if __name__ == "__main__":
    imported, skipped = import_videos()
    print(f"done imported={imported} skipped={skipped}")
