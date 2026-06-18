"""Шар зберігання на SQLite (stdlib). Консолідований стан оголошень."""

from __future__ import annotations

import sqlite3
from datetime import datetime, timezone
from pathlib import Path

from .models import Listing, PriceChange

_SCHEMA = """
CREATE TABLE IF NOT EXISTS listings (
    watch_id     TEXT    NOT NULL,
    listing_id   TEXT    NOT NULL,
    title        TEXT    NOT NULL,
    url          TEXT    NOT NULL,
    price        INTEGER,
    location     TEXT,
    posted_date  TEXT,
    image_url    TEXT,
    description  TEXT,
    first_seen   TEXT    NOT NULL,
    last_seen    TEXT    NOT NULL,
    last_page    INTEGER NOT NULL,
    active       INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (watch_id, listing_id)
);

CREATE TABLE IF NOT EXISTS price_history (
    watch_id    TEXT    NOT NULL,
    listing_id  TEXT    NOT NULL,
    price       INTEGER,
    changed_at  TEXT    NOT NULL
);

CREATE TABLE IF NOT EXISTS scans (
    watch_id      TEXT    NOT NULL,
    scanned_at    TEXT    NOT NULL,
    pages_scanned INTEGER NOT NULL,
    found_count   INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_listings_watch_active
    ON listings (watch_id, active);
CREATE INDEX IF NOT EXISTS idx_price_history_listing
    ON price_history (watch_id, listing_id);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class Storage:
    """Тонкий repository поверх SQLite. Один екземпляр = одне з'єднання."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(str(self.db_path))
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "Storage":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    # ── читання ────────────────────────────────────────────────────────────

    def has_history(self, watch_id: str) -> bool:
        """Чи був хоч один скан для цього watch (для baseline-логіки)."""
        row = self.conn.execute(
            "SELECT 1 FROM scans WHERE watch_id = ? LIMIT 1", (watch_id,)
        ).fetchone()
        return row is not None

    def get_active_listings(self, watch_id: str) -> dict[str, Listing]:
        """Активні оголошення watch, ключ — listing_id."""
        rows = self.conn.execute(
            "SELECT * FROM listings WHERE watch_id = ? AND active = 1",
            (watch_id,),
        ).fetchall()
        return {r["listing_id"]: _row_to_listing(r) for r in rows}

    def get_all_listings(self, watch_id: str) -> dict[str, Listing]:
        """Всі оголошення з БД, ключ — listing_id."""
        rows = self.conn.execute("SELECT * FROM listings").fetchall()
        return {r["listing_id"]: _row_to_listing(r) for r in rows}

    # ── запис ──────────────────────────────────────────────────────────────

    def upsert_listings(self, watch_id: str, listings: list[Listing]) -> None:
        """Вставляє нові / оновлює наявні оголошення; знову робить active=1.

        Зберігає ``first_seen`` для наявних, оновлює решту полів і ``last_seen``.
        """
        now = _now()
        for l in listings:
            self.conn.execute(
                """
                INSERT INTO listings (
                    watch_id, listing_id, title, url, price, location,
                    posted_date, image_url, description,
                    first_seen, last_seen, last_page, active
                ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,1)
                ON CONFLICT(watch_id, listing_id) DO UPDATE SET
                    title       = excluded.title,
                    url         = excluded.url,
                    price       = excluded.price,
                    location    = excluded.location,
                    posted_date = excluded.posted_date,
                    image_url   = excluded.image_url,
                    description = excluded.description,
                    last_seen   = excluded.last_seen,
                    last_page   = excluded.last_page,
                    active      = 1
                """,
                (
                    watch_id, l.listing_id, l.title, l.url, l.price, l.location,
                    l.posted_date, l.image_url, l.description, now, now, l.page,
                ),
            )
        self.conn.commit()

    def mark_inactive(self, watch_id: str, listing_ids: list[str]) -> None:
        """Позначає зниклі оголошення як active=0."""
        if not listing_ids:
            return
        self.conn.executemany(
            "UPDATE listings SET active = 0 WHERE watch_id = ? AND listing_id = ?",
            [(watch_id, lid) for lid in listing_ids],
        )
        self.conn.commit()

    def record_price_changes(self, watch_id: str, changes: list[PriceChange]) -> None:
        """Дописує нову ціну в історію для кожної зміни."""
        if not changes:
            return
        now = _now()
        self.conn.executemany(
            "INSERT INTO price_history (watch_id, listing_id, price, changed_at)"
            " VALUES (?,?,?,?)",
            [(watch_id, c.listing.listing_id, c.new_price, now) for c in changes],
        )
        self.conn.commit()

    def log_scan(self, watch_id: str, pages_scanned: int, found_count: int) -> None:
        self.conn.execute(
            "INSERT INTO scans (watch_id, scanned_at, pages_scanned, found_count)"
            " VALUES (?,?,?,?)",
            (watch_id, _now(), pages_scanned, found_count),
        )
        self.conn.commit()


def _row_to_listing(r: sqlite3.Row) -> Listing:
    return Listing(
        listing_id=r["listing_id"],
        title=r["title"],
        url=r["url"],
        price=r["price"],
        location=r["location"],
        posted_date=r["posted_date"],
        image_url=r["image_url"],
        description=r["description"],
        page=r["last_page"],
        watch_id=r["watch_id"],
    )
