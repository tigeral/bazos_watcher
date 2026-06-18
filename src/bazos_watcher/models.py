"""Структури даних, спільні для всіх модулів."""

from __future__ import annotations

from dataclasses import dataclass, field
from urllib.parse import urlencode


# Пошук на bazos.sk виконується завжди через www-хост; рубрика передається
# параметром ``rubriky`` (категорійні субдомени власного search.php не мають).
# ``www`` означає пошук по всьому сайту. Решта — фільтр за категорією.
_RUBRIKY = {
    "www",
    "auto",
    "mobil",
    "pc",
    "elektro",
    "foto",
    "hudba",
    "dom",
    "deti",
    "stroje",
    "reality",
    "praca",
    "zvierata",
    "sport",
    "oblecenie",
    "knihy",
    "nabytok",
    "vstupenky",
    "sluzby",
    "ostatne",
}


@dataclass(slots=True)
class Listing:
    """Одне оголошення, розпарсене зі сторінки результатів пошуку."""

    listing_id: str
    title: str
    url: str
    price: int | None  # у євро; None якщо «Dohodou» / «V texte» / без ціни
    location: str | None
    posted_date: str  # як на сайті, напр. "11.6. 2026"
    image_url: str | None
    description: str | None
    watch_id: str | None = None  # який запит-стеження породив це оголошення (для визнання видаленим)
    page: int = 1  # на якій сторінці результатів знайдено (1-based)


@dataclass(slots=True)
class WatchConfig:
    """Налаштування одного запиту, за яким стежимо."""

    id: str
    query: str | None = None
    subdomain: str = "www"
    category: str | None = None
    price_min: int | None = None
    price_max: int | None = None
    location: str | None = None  # PSČ (поштовий індекс)
    radius_km: int | None = None
    max_pages: int = 3
    schedule_minutes: int | None = None  # простий інтервал
    schedule_cron: str | None = None  # альтернатива: cron-вираз (5 полів)

    def search_url(self, *, offset: int = 0) -> str:
        """URL сторінки результатів. ``offset`` — крок пагінації (по 20)."""
        params = {
            "rubriky": self.subdomain,
            "hledat": self.query or "",
            "hlokalita": self.location or "",
            "humkreis": self.radius_km if self.radius_km is not None else "",
            "cenaod": self.price_min if self.price_min is not None else "",
            "cenado": self.price_max if self.price_max is not None else "",
            "order": "",  # порожнє = сортування за датою (новіші зверху)
            "Submit": "Hľadať",
            "crp": "",
            "kittx": "ano",
        }
        offset_path = f"{offset}/" if offset else ""
        cat_path = f"{self.category}/" if self.category else ""
        if self.subdomain != "www":
            url = f"https://{self.subdomain}.bazos.sk/{cat_path}{offset_path}?{urlencode(params)}"
        else:
            url = f"https://{self.subdomain}.bazos.sk/{cat_path}{offset_path}search.php?{urlencode(params)}"
        return url


@dataclass(slots=True)
class PriceChange:
    """Зафіксована зміна ціни для оголошення."""

    listing: Listing
    old_price: int | None
    new_price: int | None


@dataclass(slots=True)
class ScanDiff:
    """Результат порівняння поточного скану з консолідованим станом у БД."""

    watch_id: str
    new: list[Listing] = field(default_factory=list)
    removed: list[Listing] = field(default_factory=list)
    price_changed: list[PriceChange] = field(default_factory=list)

    def is_empty(self) -> bool:
        return not (self.new or self.removed or self.price_changed)

    def total(self) -> int:
        return len(self.new) + len(self.removed) + len(self.price_changed)
