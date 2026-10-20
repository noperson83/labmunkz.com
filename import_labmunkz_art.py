from decimal import Decimal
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
from shop.models import Category, Product, ProductImage, ProductSize, Size


SOURCE_BASE = os.environ.get("LABMUNKZ_SOURCE_BASE", "https://labmunkz.com")
ART_CATEGORY_URL = f"{SOURCE_BASE}/shop/category/art/"
MEDIA_ROOT = Path(settings.MEDIA_ROOT)


class ArtCategoryParser(HTMLParser):
    def __init__(self, page_url):
        super().__init__()
        self.page_url = page_url
        self.products = []
        self._current = None
        self._capture = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        if tag == "a" and attr.get("href", "").startswith("/shop/product/"):
            slug = attr["href"].strip("/").split("/")[-1]
            self._current = {
                "slug": slug,
                "detail_url": urljoin(self.page_url, attr["href"]),
                "name": "",
                "price": None,
                "image_url": "",
            }
            self.products.append(self._current)
        if self._current is None:
            return
        if tag == "img" and attr.get("src"):
            self._current["image_url"] = urljoin(self.page_url, attr["src"])
            self._current["name"] = attr.get("alt", self._current["name"]).strip()
        if tag in {"h3", "p"}:
            self._capture = tag

    def handle_data(self, data):
        if self._current is None or self._capture is None:
            return
        clean = " ".join(data.split())
        if not clean:
            return
        if self._capture == "h3":
            self._current["name"] = clean
        elif self._capture == "p" and "$" in clean:
            self._current["price"] = clean

    def handle_endtag(self, tag):
        if tag == self._capture:
            self._capture = None
        if tag == "a":
            self._current = None


class ProductDetailParser(HTMLParser):
    def __init__(self, page_url):
        super().__init__()
        self.page_url = page_url
        self.name = ""
        self.price = None
        self.description_parts = []
        self.primary_image_url = ""
        self.additional_image_urls = []
        self.stock = 0
        self._capture = None
        self._in_detail = False
        self._in_images = False
        self._in_additional_images = False
        self._skip_p = False

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = attr.get("class", "")
        if tag == "div" and "product-detail" in classes:
            self._in_detail = True
        if tag == "div" and "product-images" in classes:
            self._in_images = True
        if tag == "div" and "additional-images" in classes:
            self._in_additional_images = True
        if not self._in_detail:
            return
        if tag == "img" and attr.get("src"):
            image_url = urljoin(self.page_url, attr["src"])
            if "primary-image" in classes or self._in_images:
                self.primary_image_url = image_url
            elif self._in_additional_images:
                self.additional_image_urls.append(image_url)
        if tag in {"h2", "p", "option"}:
            self._capture = tag
            self._skip_p = tag == "p" and "price" in classes

    def handle_data(self, data):
        if not self._in_detail or self._capture is None:
            return
        clean = " ".join(data.split())
        if not clean:
            return
        if self._capture == "h2":
            self.name = clean
        elif self._capture == "p":
            if "$" in clean:
                self.price = clean
            elif not self._skip_p:
                self.description_parts.append(clean)
        elif self._capture == "option":
            match = re.search(r"\((\d+)\s+in stock\)", clean, re.I)
            if match:
                self.stock = int(match.group(1))

    def handle_endtag(self, tag):
        if tag == self._capture:
            self._capture = None
            self._skip_p = False
        if tag == "div":
            self._in_images = False
            self._in_additional_images = False

    @property
    def description(self):
        return "\n".join(self.description_parts).strip()


def fetch(url):
    request = Request(url, headers={"User-Agent": "LabMunkzArtImporter/1.0"})
    with urlopen(request, timeout=60) as response:
        return response.read()


def parse_page(url, parser_class):
    html = fetch(url).decode("utf-8", "replace")
    parser = parser_class(url)
    parser.feed(html)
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


def parse_price(value):
    if not value:
        return None
    match = re.search(r"([0-9]+(?:\.[0-9]{1,2})?)", value.replace(",", ""))
    return Decimal(match.group(1)) if match else None


def import_art():
    category, _ = Category.objects.update_or_create(
        slug="art",
        defaults={
            "name": "Art",
            "description": "Original Lab Munkz visual art imported from the old LabMunkzInk catalog.",
        },
    )
    art_size, _ = Size.objects.update_or_create(
        name="Art",
        category="M",
        defaults={"category": "M"},
    )
    category_parser = parse_page(ART_CATEGORY_URL, ArtCategoryParser)
    imported = 0
    for item in category_parser.products:
        detail = parse_page(item["detail_url"], ProductDetailParser)
        name = detail.name or item["name"]
        price = parse_price(detail.price or item["price"])
        image_url = detail.primary_image_url or item["image_url"]
        image_path = download_media(image_url)
        product, _ = Product.objects.update_or_create(
            slug=item["slug"],
            defaults={
                "name": name,
                "category": category,
                "description": detail.description or "Imported from the old LabMunkzInk art catalog.",
                "price": price,
                "image": image_path,
                "is_donation": False,
                "is_noshipping": False,
            },
        )
        ProductSize.objects.update_or_create(
            product=product,
            size=art_size,
            defaults={
                "stock": detail.stock,
                "quantity_purchased": detail.stock,
            },
        )
        for image_url in detail.additional_image_urls:
            image_path = download_media(image_url)
            if not image_path:
                continue
            ProductImage.objects.update_or_create(
                product=product,
                image=image_path,
                defaults={"name": f"{name} image"},
            )
        imported += 1
        print(f"art-imported {item['slug']} {name} price={price} stock={detail.stock} image={image_path}")
    return imported


if __name__ == "__main__":
    print(f"done art_imported={import_art()}")
