"""Порівняння поточного скану з консолідованим станом → ``ScanDiff``.

Чиста логіка без сайд-ефектів: на вхід поточні оголошення + збережені активні,
на вихід — що з'явилось, зникло та де змінилась ціна.
"""

from __future__ import annotations

from .models import Listing, PriceChange, ScanDiff


def diff_scan(
    watch_id: str,
    current: list[Listing],
    stored: dict[str, Listing],
    max_pages: int,
) -> ScanDiff:
    """Обчислює різницю між поточним сканом і збереженим станом.

    Параметри:
        current   — оголошення, знайдені цього скану.
        stored    — активні оголошення з БД (ключ — listing_id).
        max_pages — скільки сторінок просканували цього разу. Зникнення
                    зараховуємо лише оголошенням, що минулого разу були в межах
                    цього діапазону (``last_page <= max_pages``), щоб уникнути
                    хибних спрацювань, якщо ліміт сторінок зменшили.

    Зауваження: через сортування bazos за датою старі оголошення можуть «сповзти»
    за межі ``max_pages``, залишаючись активними. Такий випадок буде хибно
    зарахований як зникнення — на це варто закладати достатній ``max_pages``.
    """
    diff = ScanDiff(watch_id=watch_id)
    current_by_id = {l.listing_id: l for l in current}

    for lid, listing in current_by_id.items():
        prev = stored.get(lid)
        if prev is None:
            diff.new.append(listing)
        elif prev.price != listing.price:
            diff.price_changed.append(
                PriceChange(
                    listing=listing,
                    old_price=prev.price,
                    new_price=listing.price,
                )
            )

    for lid, prev in stored.items():
        if lid not in current_by_id and prev.page <= max_pages:
            diff.removed.append(prev)

    return diff
