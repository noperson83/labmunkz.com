import re
from urllib.parse import parse_qs, urlencode, urlparse

from django import template

register = template.Library()

YOUTUBE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}$")


@register.simple_tag(takes_context=True)
def youtube_embed_url(context, value):
    video_id = _youtube_video_id(value)
    if not video_id:
        return ""

    request = context.get("request")
    if request:
        origin = f"{request.scheme}://{request.get_host()}"
    else:
        origin = "https://labmunkz.com"

    query = urlencode({"rel": "0", "origin": origin})
    return f"https://www.youtube.com/embed/{video_id}?{query}"


def _youtube_video_id(value):
    raw = str(value or "").strip()
    if not raw:
        return ""

    if YOUTUBE_ID_RE.match(raw):
        return raw

    parsed = urlparse(raw if "://" in raw else f"https://{raw}")
    host = parsed.netloc.lower()
    if host.startswith("www."):
        host = host[4:]

    candidate = ""
    path_parts = [part for part in parsed.path.split("/") if part]

    if host == "youtu.be" and path_parts:
        candidate = path_parts[0]
    elif host.endswith("youtube.com") or host.endswith("youtube-nocookie.com"):
        query_video_id = parse_qs(parsed.query).get("v", [""])[0]
        if query_video_id:
            candidate = query_video_id
        elif path_parts and path_parts[0] in {"embed", "shorts", "live"} and len(path_parts) > 1:
            candidate = path_parts[1]

    candidate = candidate.split("?", 1)[0].split("&", 1)[0].strip()
    return candidate if YOUTUBE_ID_RE.match(candidate) else ""
