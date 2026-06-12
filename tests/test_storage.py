"""Тести шару зберігання: upsert, активність, історія цін, baseline."""

from bazos_watcher.models import Listing, PriceChange
from bazos_watcher.storage import Storage


def make(lid: str, price=None, page=1) -> Listing:
    return Listing(
        listing_id=lid,
        title=f"Listing {lid}",
        url=f"https://mobil.bazos.sk/inzerat/{lid}/x.php",
        price=price,
        location="Poprad",
        posted_date="11.6. 2026",
        image_url=None,
        description="desc",
        page=page,
    )


def test_has_history_false_then_true(tmp_path):
    with Storage(tmp_path / "t.db") as s:
        assert not s.has_history("w")
        s.log_scan("w", pages_scanned=1, found_count=0)
        assert s.has_history("w")


def test_upsert_and_get_active(tmp_path):
    with Storage(tmp_path / "t.db") as s:
        s.upsert_listings("w", [make("1", 100), make("2", 200)])
        active = s.get_active_listings("w")
        assert set(active) == {"1", "2"}
        assert active["1"].price == 100


def test_upsert_idempotent_no_duplicates(tmp_path):
    with Storage(tmp_path / "t.db") as s:
        s.upsert_listings("w", [make("1", 100)])
        s.upsert_listings("w", [make("1", 100)])
        active = s.get_active_listings("w")
        assert len(active) == 1


def test_mark_inactive_excludes_from_active(tmp_path):
    with Storage(tmp_path / "t.db") as s:
        s.upsert_listings("w", [make("1", 100), make("2", 200)])
        s.mark_inactive("w", ["2"])
        active = s.get_active_listings("w")
        assert set(active) == {"1"}


def test_reactivation_on_reappear(tmp_path):
    with Storage(tmp_path / "t.db") as s:
        s.upsert_listings("w", [make("1", 100)])
        s.mark_inactive("w", ["1"])
        assert "1" not in s.get_active_listings("w")
        s.upsert_listings("w", [make("1", 100)])  # знову з'явилось
        assert "1" in s.get_active_listings("w")


def test_price_history_recorded(tmp_path):
    with Storage(tmp_path / "t.db") as s:
        s.upsert_listings("w", [make("1", 100)])
        s.record_price_changes(
            "w", [PriceChange(listing=make("1", 150), old_price=100, new_price=150)]
        )
        rows = s.conn.execute(
            "SELECT price FROM price_history WHERE watch_id='w' AND listing_id='1'"
        ).fetchall()
        assert [r["price"] for r in rows] == [150]


def test_watches_isolated(tmp_path):
    with Storage(tmp_path / "t.db") as s:
        s.upsert_listings("a", [make("1", 100)])
        s.upsert_listings("b", [make("1", 999)])
        assert s.get_active_listings("a")["1"].price == 100
        assert s.get_active_listings("b")["1"].price == 999
