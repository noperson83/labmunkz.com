import os
import re

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "labmunkznetwork.settings")
import django
from django.apps import apps

if not apps.ready:
    django.setup()

from django.contrib.sites.models import Site
from group.models import Album
from music.models import AudioFile, Video
from munkz.models import ArtistProfile
from posts.models import Post
from schedule.models import Event


OLD_DOMAIN_PATTERNS = tuple(
    domain.strip()
    for domain in os.environ.get("LABMUNKZ_OLD_DOMAIN_PATTERNS", "").split(",")
    if domain.strip()
)
OLD_DOMAIN_NEEDLE = os.environ.get("LABMUNKZ_OLD_DOMAIN_NEEDLE", "__no_old_domain__")
NEW_DOMAIN = "https://labmunkz.com"


def replace_old_domain(value):
    if not value:
        return value
    for old in OLD_DOMAIN_PATTERNS:
        value = value.replace(old, NEW_DOMAIN)
    return value


def remove_import_source(value):
    if not value:
        return value
    value = re.sub(r"\s*Source:\s*https?://[^/\s]+/\S+", "", value)
    value = re.sub(r"\s*Imported from https?://[^/\s]+/\S+", " Imported into the Lab Munkz Network catalog.", value)
    return " ".join(value.split())


def save_if_changed(obj, field, value, updates):
    if getattr(obj, field) == value:
        return False
    setattr(obj, field, value)
    obj.save(update_fields=[field])
    updates.append(f"{obj._meta.label}:{obj.pk}:{field}")
    return True


def run():
    updates = []
    site = Site.objects.get_current()
    site.domain = "labmunkz.com"
    site.name = "Lab Munkz"
    site.save(update_fields=["domain", "name"])
    updates.append(f"sites.Site:{site.pk}:domain")

    for album in Album.objects.filter(description__icontains=OLD_DOMAIN_NEEDLE):
        save_if_changed(album, "description", remove_import_source(album.description), updates)

    for audio in AudioFile.objects.filter(comment__icontains=OLD_DOMAIN_NEEDLE):
        save_if_changed(audio, "comment", remove_import_source(audio.comment), updates)

    for video in Video.objects.filter(description__icontains=OLD_DOMAIN_NEEDLE):
        save_if_changed(video, "description", remove_import_source(video.description), updates)

    for event in Event.objects.filter(details__icontains=OLD_DOMAIN_NEEDLE):
        save_if_changed(event, "details", remove_import_source(event.details), updates)

    for post in Post.objects.filter(text__icontains=OLD_DOMAIN_NEEDLE):
        save_if_changed(post, "text", replace_old_domain(post.text), updates)
    for post in Post.objects.filter(youtube_url__icontains=OLD_DOMAIN_NEEDLE):
        save_if_changed(post, "youtube_url", replace_old_domain(post.youtube_url), updates)

    profile_url_fields = (
        "website",
        "facebook_url",
        "instagram_url",
        "twitter_url",
        "youtube_url",
        "spotify_url",
    )
    for field in profile_url_fields:
        for artist in ArtistProfile.objects.filter(**{f"{field}__icontains": OLD_DOMAIN_NEEDLE}):
            value = replace_old_domain(getattr(artist, field))
            if field == "website" and value and "labmunkz.com/" in value:
                value = NEW_DOMAIN
            save_if_changed(artist, field, value, updates)

    print(f"updated={len(updates)}")
    for update in updates[:300]:
        print(update)


if __name__ == "__main__":
    run()
