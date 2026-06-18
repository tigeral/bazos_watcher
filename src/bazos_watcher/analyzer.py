"""Порівняння поточного скану з консолідованим станом → ``ScanDiff``.

Чиста логіка без сайд-ефектів: на вхід поточні оголошення + збережені активні,
на вихід — що з'явилось, зникло та де змінилась ціна.
"""

from __future__ import annotations
from datetime import datetime

from .models import Listing, PriceChange, ScanDiff


def diff_scan(
    watch_id: str,
    current: list[Listing],
    stored: dict[str, Listing],
) -> ScanDiff:
    """Обчислює різницю між поточним сканом і збереженим станом.

    Параметри:
        current   — оголошення, знайдені цього скану.
        stored    — оголошення з БД (ключ — listing_id).

    Зауваження: через сортування bazos за датою старі оголошення можуть «сповзти» за межі переглянутих сторінок, тому
    оголошення з датою давнішою, або рівною до дати найстарішого з переглянутих оголошень ігноруємо і не додаємо до
    переліку видалених. Старі оголошення мене все одно не цікавлять.
    """
    diff = ScanDiff(watch_id=watch_id)
    current_by_id = {l.listing_id: l for l in current}
    oldest_current_date = None

    for lid, listing in current_by_id.items():
        prev = stored.get(lid)
        if prev is None:
            diff.new.append(listing)
        else:
            if prev.price != listing.price:
                diff.price_changed.append(
                    PriceChange(
                        listing=listing,
                        old_price=prev.price,
                        new_price=listing.price,
                    )
                )
            posted_dt = datetime.strptime(listing.posted_date, "%d.%m. %Y")
            if oldest_current_date is None or posted_dt > oldest_current_date:
                oldest_current_date = posted_dt

    for lid, prev in stored.items():
        if lid not in current_by_id and prev.watch_id == watch_id \
            and datetime.strptime(prev.posted_date, "%d.%m. %Y") > oldest_current_date:
            diff.removed.append(prev)

    return diff

"""
Compare two dates in format "DD.MM. YYYY" and return True if date1 is older than date2, False otherwise.
"""
def _is_date_older(date1: str, date2: str) -> bool:
    try:
        d1 = datetime.strptime(date1, "%d.%m. %Y")
        d2 = datetime.strptime(date2, "%d.%m. %Y")
        return d1 < d2
    except ValueError:
        return False
