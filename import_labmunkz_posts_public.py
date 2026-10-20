from datetime import datetime
from html import unescape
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
from django.utils import timezone
from posts.models import Audio, Image, Like, Post, Video


SOURCE_BASE = os.environ.get("LABMUNKZ_SOURCE_BASE", "https://labmunkz.com")
HOME_URL = f"{SOURCE_BASE}/"
MEDIA_ROOT = Path(settings.MEDIA_ROOT)


class HomePostParser(HTMLParser):
    def __init__(self, page_url):
        super().__init__()
        self.page_url = page_url
        self.posts = []
        self._post = None
        self._article_depth = 0
        self._capture = None
        self._text_parts = []
        self._text_href = ""
        self._button_old_id = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = attr.get("class", "")
        if tag == "article" and "post" in classes:
            self._post = {
                "old_id": "",
                "author": "",
                "date": "",
                "text_parts": [],
                "video_urls": [],
                "audio_urls": [],
                "image_urls": [],
                "youtube_url": "",
                "likes": 0,
            }
            self.posts.append(self._post)
            self._article_depth = 1
            return
        if self._post is None:
            return
        if tag == "article":
            self._article_depth += 1
        if tag == "div" and "post-author" in classes:
            self._capture = "author"
        elif tag == "span" and "post-date" in classes:
            self._capture = "date"
        elif tag == "p" and "post-text" in classes:
            self._capture = "post_text"
            self._text_parts = []
        elif tag == "button" and "like-btn" in classes:
            self._capture = "likes"
            self._button_old_id = attr.get("data-post", "")
            if self._button_old_id:
                self._post["old_id"] = self._button_old_id
        elif tag == "source" and attr.get("src"):
            src = urljoin(self.page_url, attr["src"])
            media_type = attr.get("type", "")
            if media_type.startswith("video/") or src.lower().endswith((".mp4", ".mov", ".webm", ".ogg")):
                self._post["video_urls"].append(src)
            elif media_type.startswith("audio/") or src.lower().endswith((".mp3", ".wav", ".m4a", ".ogg")):
                self._post["audio_urls"].append(src)
        elif tag == "iframe" and attr.get("src"):
            src = urljoin(self.page_url, attr["src"])
            if "youtube.com" in src or "youtu.be" in src:
                self._post["youtube_url"] = src
        elif tag == "img" and attr.get("src") and "profile-pic" not in classes:
            self._post["image_urls"].append(urljoin(self.page_url, attr["src"]))
        elif tag == "a" and self._capture == "post_text" and attr.get("href"):
            self._text_href = urljoin(self.page_url, attr["href"])

    def handle_data(self, data):
        if self._post is None or self._capture is None:
            return
        clean = " ".join(unescape(data).split())
        if not clean:
            return
        if self._capture == "author":
            self._post["author"] += clean + " "
        elif self._capture == "date":
            self._post["date"] += clean + " "
        elif self._capture == "post_text":
            self._text_parts.append(clean)
        elif self._capture == "likes":
            match = re.search(r"(\d+)", clean)
            if match:
                self._post["likes"] = int(match.group(1))

    def handle_endtag(self, tag):
        if self._post is None:
            return
        if tag == "a" and self._capture == "post_text" and self._text_href:
            self._text_parts.append(self._text_href)
            self._text_href = ""
        if tag == "p" and self._capture == "post_text":
            text = " ".join(self._text_parts).strip()
            if text:
                self._post["text_parts"].append(text)
            self._capture = None
            self._text_parts = []
        elif tag == "div" and self._capture == "author":
            self._post["author"] = self._post["author"].strip()
            self._capture = None
        elif tag == "span" and self._capture == "date":
            self._post["date"] = self._post["date"].strip()
            self._capture = None
        elif tag == "button" and self._capture == "likes":
            self._capture = None
            self._button_old_id = None
        elif tag == "article":
            self._article_depth -= 1
            if self._article_depth <= 0:
                self._post = None


def fetch(url):
    request = Request(url, headers={"User-Agent": "LabMunkzPostImporter/1.0"})
    with urlopen(request, timeout=60) as response:
        return response.read()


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


def parse_home_posts():
    parser = HomePostParser(HOME_URL)
    parser.feed(fetch(HOME_URL).decode("utf-8", "replace"))
    return parser.posts


def parse_created_at(value):
    if not value:
        return None
    naive = datetime.strptime(value, "%b %d, %Y %H:%M")
    return timezone.make_aware(naive, timezone.get_current_timezone())


def import_posts():
    User = get_user_model()
    author = User.objects.filter(email="dr-nope@labmunkz.local").first()
    if author is None:
        author = User.objects.filter(email__iexact="Marcus@noperson.com").first()
    if author is None:
        raise RuntimeError("No author account available for imported posts")

    imported = 0
    for old_post in parse_home_posts():
        text = "\n".join(old_post["text_parts"]).strip()
        if not text:
            continue
        text = text[:2000]
        post = Post.objects.filter(author=author, text=text).first()
        if post is None:
            post = Post.objects.create(
                author=author,
                text=text,
                youtube_url=old_post["youtube_url"] or None,
                is_public=True,
            )
        else:
            post.youtube_url = old_post["youtube_url"] or None
            post.is_public = True
            post.save(update_fields=["youtube_url", "is_public", "updated_at"])

        for video_url in old_post["video_urls"]:
            video_path = download_media(video_url)
            if video_path:
                video, _ = Video.objects.get_or_create(author=author, video=video_path)
                if post.video_id != video.id:
                    post.video = video
                    post.save(update_fields=["video", "updated_at"])
        for audio_url in old_post["audio_urls"]:
            audio_path = download_media(audio_url)
            if audio_path:
                audio, _ = Audio.objects.get_or_create(author=author, audio=audio_path)
                if post.audio_id != audio.id:
                    post.audio = audio
                    post.save(update_fields=["audio", "updated_at"])
        for image_url in old_post["image_urls"]:
            image_path = download_media(image_url)
            if image_path:
                image, _ = Image.objects.get_or_create(author=author, image=image_path)
                post.images.add(image)

        created_at = parse_created_at(old_post["date"])
        if created_at:
            Post.objects.filter(pk=post.pk).update(created_at=created_at, updated_at=created_at)

        old_id = old_post["old_id"] or f"post-{post.pk}"
        for index in range(old_post["likes"]):
            Like.objects.get_or_create(post=post, anon_id=f"old-{old_id}-like-{index + 1}")

        imported += 1
        print(
            f"post-imported old={old_post['old_id']} author={author.email} "
            f"likes={old_post['likes']} video={len(old_post['video_urls'])} audio={len(old_post['audio_urls'])}"
        )
    return imported


if __name__ == "__main__":
    print(f"done posts_imported={import_posts()}")
