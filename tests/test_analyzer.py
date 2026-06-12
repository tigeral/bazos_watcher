"""Тести diff-логіки на синтетичних наборах."""

from bazos_watcher.analyzer import diff_scan
from bazos_watcher.models import Listing


def make(lid: str, price=None, page=1) -> Listing:
    return Listing(
        listing_id=lid,
        title=f"Listing {lid}",
        url=f"https://mobil.bazos.sk/inzerat/{lid}/x.php",
        price=price,
        location="Poprad",
        posted_date="11.6. 2026",
        image_url=None,
        description=None,
        page=page,
    )


def test_new_listing_detected():
    current = [make("1", 100), make("2", 200)]
    stored = {"1": make("1", 100)}
    diff = diff_scan("w", current, stored, max_pages=3)
    assert [l.listing_id for l in diff.new] == ["2"]
    assert not diff.removed
    assert not diff.price_changed


def test_price_change_detected():
    current = [make("1", 150)]
    stored = {"1": make("1", 100)}
    diff = diff_scan("w", current, stored, max_pages=3)
    assert not diff.new
    assert len(diff.price_changed) == 1
    pc = diff.price_changed[0]
    assert pc.old_price == 100 and pc.new_price == 150


def test_price_none_to_value_is_change():
    current = [make("1", 150)]
    stored = {"1": make("1", None)}
    diff = diff_scan("w", current, stored, max_pages=3)
    assert len(diff.price_changed) == 1


def test_same_price_no_change():
    current = [make("1", 100)]
    stored = {"1": make("1", 100)}
    diff = diff_scan("w", current, stored, max_pages=3)
    assert diff.is_empty()


def test_removed_listing_detected():
    current = [make("1", 100)]
    stored = {"1": make("1", 100), "2": make("2", 200, page=1)}
    diff = diff_scan("w", current, stored, max_pages=3)
    assert [l.listing_id for l in diff.removed] == ["2"]


def test_removed_guard_respects_page_limit():
    # Оголошення востаннє було на сторінці 3, але тепер скануємо лише 2 —
    # не повинно зараховуватись як зникле.
    current = [make("1", 100)]
    stored = {"1": make("1", 100), "2": make("2", 200, page=3)}
    diff = diff_scan("w", current, stored, max_pages=2)
    assert not diff.removed


def test_baseline_all_new():
    current = [make("1", 100), make("2", 200), make("3", 300)]
    diff = diff_scan("w", current, {}, max_pages=3)
    assert len(diff.new) == 3
    assert not diff.removed and not diff.price_changed


def test_combined_diff():
    current = [make("1", 150), make("3", 300)]  # 1 змінив ціну, 3 новий, 2 зник
    stored = {"1": make("1", 100), "2": make("2", 200)}
    diff = diff_scan("w", current, stored, max_pages=3)
    assert [l.listing_id for l in diff.new] == ["3"]
    assert [l.listing_id for l in diff.removed] == ["2"]
    assert len(diff.price_changed) == 1
    assert diff.total() == 3
