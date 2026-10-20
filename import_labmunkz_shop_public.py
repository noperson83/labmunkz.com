from decimal import Decimal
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
from shop.models import Category, Product, ProductImage, ProductSize, Size


SOURCE_BASE = os.environ.get("LABMUNKZ_SOURCE_BASE", "https://labmunkz.com")
SHOP_URL = f"{SOURCE_BASE}/shop/"
MEDIA_ROOT = Path(settings.MEDIA_ROOT)


class ShopIndexParser(HTMLParser):
    def __init__(self, page_url):
        super().__init__()
        self.page_url = page_url
        self.categories = {}

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        href = attr.get("href", "")
        if tag == "a" and href.startswith("/shop/category/"):
            slug = href.strip("/").split("/")[-1]
            self.categories[slug] = urljoin(self.page_url, href)


class ProductListParser(HTMLParser):
    def __init__(self, page_url):
        super().__init__()
        self.page_url = page_url
        self.products = []
        self._current = None
        self._capture = None

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        href = attr.get("href", "")
        if tag == "a" and href.startswith("/shop/product/"):
            slug = href.strip("/").split("/")[-1]
            self._current = {
                "slug": slug,
                "detail_url": urljoin(self.page_url, href),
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
        self.description = ""
        self.primary_image_url = ""
        self.additional_image_urls = []
        self.options = []
        self.has_donation_copy = False
        self._in_detail = False
        self._detail_div_depth = 0
        self._in_images = False
        self._in_additional_images = False
        self._capture = None
        self._p_class = ""

    def handle_starttag(self, tag, attrs):
        attr = dict(attrs)
        classes = attr.get("class", "")
        if tag == "div" and "product-detail" in classes:
            self._in_detail = True
            self._detail_div_depth = 1
            return
        if not self._in_detail:
            return
        if tag == "div":
            self._detail_div_depth += 1
            if "product-images" in classes:
                self._in_images = True
            if "additional-images" in classes:
                self._in_additional_images = True
        if tag == "img" and attr.get("src"):
            image_url = urljoin(self.page_url, attr["src"])
            if "primary-image" in classes or self._in_images:
                self.primary_image_url = image_url
            elif self._in_additional_images:
                self.additional_image_urls.append(image_url)
        if tag in {"h2", "p", "option"}:
            self._capture = tag
            self._p_class = classes if tag == "p" else ""

    def handle_data(self, data):
        if not self._in_detail or self._capture is None:
            return
        clean = " ".join(unescape(data).split())
        if not clean:
            return
        if self._capture == "h2":
            self.name = clean
        elif self._capture == "p":
            if "$" in clean or "price" in self._p_class:
                self.price = clean
            elif not self.description:
                self.description = clean
            if "donation" in clean.lower() or "donate" in clean.lower():
                self.has_donation_copy = True
        elif self._capture == "option":
            self.options.append(clean)

    def handle_endtag(self, tag):
        if tag == self._capture:
            self._capture = None
            self._p_class = ""
        if not self._in_detail:
            return
        if tag == "div":
            self._detail_div_depth -= 1
            self._in_images = False
            self._in_additional_images = False
            if self._detail_div_depth <= 0:
                self._in_detail = False


def fetch(url):
    request = Request(url, headers={"User-Agent": "LabMunkzShopImporter/1.0"})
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


def parse_option(value):
    match = re.match(r"(.+?)\s*\((\d+)\s+in stock\)", value, re.I)
    if not match:
        return value.strip(), 0
    return match.group(1).strip(), int(match.group(2))


def size_category_for_product(category_slug, product_slug, size_name):
    if category_slug == "shirts":
        if product_slug == "hanuman-krishna":
            return "F"
        return "M"
    return "M"


def import_shop():
    index = parse_page(SHOP_URL, ShopIndexParser)
    categories = {}
    for slug, category_url in index.categories.items():
        name = slug.replace("-", " ").title()
        category, _ = Category.objects.update_or_create(
            slug=slug,
            defaults={
                "name": name,
                "description": f"{name} imported from the old LabMunkzInk shop catalog.",
            },
        )
        categories[slug] = (category, category_url)

    imported = 0
    seen_slugs = set()
    for category_slug, (category, category_url) in sorted(categories.items()):
        list_parser = parse_page(category_url, ProductListParser)
        for item in list_parser.products:
            if item["slug"] in seen_slugs:
                continue
            seen_slugs.add(item["slug"])
            detail = parse_page(item["detail_url"], ProductDetailParser)
            name = detail.name or item["name"]
            image_url = detail.primary_image_url or item["image_url"]
            image_path = download_media(image_url)
            price = parse_price(detail.price or item["price"])
            is_music = category_slug == "music"
            is_physical_record = item["slug"] == "ravens-nest-12-record"
            is_donation = detail.has_donation_copy or item["slug"] in {"Music", "donations-the-album"}

            product, _ = Product.objects.update_or_create(
                slug=item["slug"],
                defaults={
                    "name": name,
                    "category": category,
                    "description": detail.description or "Imported from the old LabMunkzInk shop catalog.",
                    "price": price,
                    "image": image_path,
                    "is_donation": is_donation,
                    "is_noshipping": is_music and not is_physical_record,
                },
            )

            if detail.options:
                for option in detail.options:
                    size_name, stock = parse_option(option)
                    size, _ = Size.objects.update_or_create(
                        name=size_name,
                        category=size_category_for_product(category_slug, item["slug"], size_name),
                        defaults={"category": size_category_for_product(category_slug, item["slug"], size_name)},
                    )
                    ProductSize.objects.update_or_create(
                        product=product,
                        size=size,
                        defaults={"stock": stock, "quantity_purchased": stock},
                    )

            for image_url in detail.additional_image_urls:
                additional_path = download_media(image_url)
                if not additional_path:
                    continue
                ProductImage.objects.update_or_create(
                    product=product,
                    image=additional_path,
                    defaults={"name": f"{name} image"},
                )

            imported += 1
            print(
                f"shop-imported {category_slug} {item['slug']} {name} "
                f"price={price} options={len(detail.options)} image={image_path}"
            )
    return imported


if __name__ == "__main__":
    print(f"done shop_imported={import_shop()}")
