"""Завантаження та парсинг сторінок результатів пошуку bazos.sk."""

from __future__ import annotations

import logging
import re
import time

from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup
from bs4.element import Tag
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .config import Settings
from .models import Listing, WatchConfig, _RUBRIKY

log = logging.getLogger(__name__)

PAGE_SIZE = 20  # оголошень на сторінку (крок параметра crz)

_LISTING_ID_RE = re.compile(r"/inzerat/(\d+)/")
_DATE_RE = re.compile(r"\[([^\]]+)\]")  # дата в квадратних дужках: [11.6. 2026]
_DIGITS_RE = re.compile(r"\d+")


def build_session(settings: Settings) -> requests.Session:
    """Сесія з реалістичним User-Agent та автоматичними повторами."""
    session = requests.Session()
    session.headers.update(
        {
            "User-Agent": settings.user_agent,
            "Accept-Language": "sk,cs;q=0.9,en;q=0.8",
        }
    )
    retry = Retry(
        total=3,
        backoff_factor=1.0,
        status_forcelist=(429, 500, 502, 503, 504),
        allowed_methods=frozenset({"GET"}),
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    return session


def _parse_price(text: str | None) -> int | None:
    """'399 €' -> 399; 'Dohodou'/'V texte'/'' -> None."""
    if not text:
        return None
    digits = "".join(_DIGITS_RE.findall(text))
    return int(digits) if digits else None


def _clean(text: str | None) -> str | None:
    if text is None:
        return None
    cleaned = " ".join(text.split())
    return cleaned or None


def _category_base(category: str) -> str:
    """Абсолютна база для резолву відносних href оголошень.

    Оголошення живуть на категорійних субдоменах (mobil.bazos.sk тощо), а не на
    www. У пошуку по всьому сайту (``www``) href вже абсолютні з вірним хостом.
    """
    if category in _RUBRIKY and category != "www":
        return f"https://{category}.bazos.sk"
    return "https://www.bazos.sk"


def _parse_listing(block: Tag, page: int, base_url: str, watch_id: str) -> Listing | None:
    """Парсить один блок ``div.inzeraty.inzeratyflex`` у ``Listing``."""
    link = block.select_one("h2.nadpis a")
    if link is None or not link.get("href"):
        return None
    url = urljoin(base_url, str(link["href"]))
    m = _LISTING_ID_RE.search(url)
    if not m:
        return None
    listing_id = m.group(1)
    title = _clean(link.get_text()) or "(без назви)"

    img = block.select_one("img.obrazek")
    image_url = str(img["src"]) if img and img.get("src") else None

    date_el = block.select_one("span.velikost10")
    posted_date = None
    if date_el is not None:
        dm = _DATE_RE.search(date_el.get_text())
        if dm:
            posted_date = _clean(dm.group(1))

    desc_el = block.select_one("div.popis")
    description = _clean(desc_el.get_text(separator=" ")) if desc_el else None

    price_el = block.select_one("div.inzeratycena")
    price = _parse_price(price_el.get_text() if price_el else None)

    loc_el = block.select_one("div.inzeratylok")
    location = _clean(loc_el.get_text(separator=", ")) if loc_el else None

    return Listing(
        listing_id=listing_id,
        title=title,
        url=url,
        price=price,
        location=location,
        posted_date=posted_date,
        image_url=image_url,
        description=description,
        watch_id=watch_id,
        page=page,
    )


def _parse_page(html: str, page: int, base_url: str, watch_id: str) -> list[Listing]:
    soup = BeautifulSoup(html, "lxml")
    listings: list[Listing] = []
    for block in soup.select("div.inzeraty.inzeratyflex"):
        try:
            parsed = _parse_listing(block, page, base_url, watch_id)
        except Exception:  # noqa: BLE001 — один збій не валить увесь скан
            log.warning("Не вдалось розпарсити блок оголошення", exc_info=True)
            continue
        if parsed is not None:
            listings.append(parsed)
    return listings


def fetch_listings(
    watch: WatchConfig,
    settings: Settings,
    session: requests.Session | None = None,
) -> list[Listing]:
    """Сканує до ``watch.max_pages`` сторінок і повертає всі оголошення.

    Дедуплікує за ``listing_id`` (зберігає першу, найсвіжішу появу) і зупиняється
    раніше, якщо сторінка порожня.
    """
    own_session = session is None
    session = session or build_session(settings)
    base_url = f"https://{watch.subdomain}.bazos.sk"
    seen: dict[str, Listing] = {}
    try:
        for page in range(1, watch.max_pages + 1):
            offset = (page - 1) * PAGE_SIZE
            url = watch.search_url(offset=offset)
            log.info("watch=%s page=%d GET %s", watch.id, page, url)
            resp = session.get(url, timeout=20)
            resp.raise_for_status()
            page_listings = _parse_page(resp.text, page, base_url, watch.id)
            if not page_listings:
                log.info("watch=%s page=%d порожня — зупиняюсь", watch.id, page)
                break
            for item in page_listings:
                seen.setdefault(item.listing_id, item)
            if len(page_listings) < PAGE_SIZE:
                break  # остання сторінка
            if page < watch.max_pages:
                time.sleep(settings.request_delay_seconds)
    finally:
        if own_session:
            session.close()
    return list(seen.values())
