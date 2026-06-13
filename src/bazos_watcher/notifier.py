"""Сповіщення в Telegram через Bot API."""

from __future__ import annotations

import html
import logging
import time
from datetime import datetime, timedelta

import requests

from .config import Settings
from .models import Listing, PriceChange, ScanDiff

log = logging.getLogger(__name__)

_API = "https://api.telegram.org/bot{token}/sendMessage"
_MAX_LEN = 4096  # ліміт довжини повідомлення Telegram


class TelegramNotifier:
    def __init__(self, settings: Settings) -> None:
        self.token = settings.telegram_bot_token
        self.chat_id = settings.telegram_chat_id
        self.session = requests.Session()

    @property
    def configured(self) -> bool:
        return bool(self.token and self.chat_id)

    def send(self, text: str) -> bool:
        """Надсилає одне HTML-повідомлення. Повертає успіх. Має ретраї."""
        if not self.configured:
            log.warning("Telegram не налаштовано (token/chat_id) — пропускаю")
            return False
        url = _API.format(token=self.token)
        payload = {
            "chat_id": self.chat_id,
            "text": text[:_MAX_LEN],
            "parse_mode": "HTML",
            "disable_web_page_preview": False,
        }
        for attempt in range(1, 4):
            try:
                resp = self.session.post(url, data=payload, timeout=20)
                if resp.status_code == 429:
                    retry_after = int(resp.json().get("parameters", {}).get("retry_after", 2))
                    time.sleep(retry_after)
                    continue
                resp.raise_for_status()
                return True
            except requests.RequestException as exc:
                log.warning("Telegram send спроба %d не вдалась: %s", attempt, exc)
                time.sleep(attempt)
        return False

    def notify_diff(self, watch_id: str, diff: ScanDiff) -> None:
        """Надсилає окреме повідомлення на кожну зміну зі скану."""
        if diff.is_empty():
            return
        for listing in diff.new:
            self.send(format_new(watch_id, listing))
        for change in diff.price_changed:
            self.send(format_price_change(watch_id, change))
        for listing in diff.removed:
            # якщо зникле оголошення було опубліковано більше місяця тому, то не треба турбувати
            if listing.posted_date and datetime.strptime(listing.posted_date, "%d.%m. %Y") > (datetime.now() - timedelta(days=30)):
                self.send(format_removed(watch_id, listing))


# ── форматування ────────────────────────────────────────────────────────────


def _esc(text: str | None) -> str:
    return html.escape(text) if text else ""


def _price(value: int | None) -> str:
    return f"{value} €" if value is not None else "Dohodou"


def format_new(watch_id: str, l: Listing) -> str:
    parts = [
        f"🆕 <b>Нове оголошення</b> · <i>{_esc(watch_id)}</i>",
        f"<b>{_esc(l.title)}</b>",
        f"💶 {_esc(_price(l.price))}",
    ]
    if l.location:
        parts.append(f"📍 {_esc(l.location)}")
    if l.posted_date:
        parts.append(f"🗓 {_esc(l.posted_date)}")
    parts.append(_esc(l.description))
    parts.append(f'<a href="{_esc(l.url)}">Відкрити оголошення</a>')
    return "\n".join(parts)


def format_price_change(watch_id: str, c: PriceChange) -> str:
    arrow = "🔻" if (c.new_price or 0) < (c.old_price or 0) else "🔺"
    return "\n".join(
        [
            f"{arrow} <b>Зміна ціни</b> · <i>{_esc(watch_id)}</i>",
            f"<b>{_esc(c.listing.title)}</b>",
            f"💶 {_esc(_price(c.old_price))} → <b>{_esc(_price(c.new_price))}</b>",
            f'<a href="{_esc(c.listing.url)}">Відкрити оголошення</a>',
        ]
    )


def format_removed(watch_id: str, l: Listing) -> str:
    parts = [
        f"❌ <b>Оголошення зникло</b> · <i>{_esc(watch_id)}</i>",
        f"<b>{_esc(l.title)}</b>",
        f"💶 {_esc(_price(l.price))}",
    ]
    if l.posted_date:
        parts.append(f"🗓 {_esc(l.posted_date)}")
    parts.append(f'<a href="{_esc(l.url)}">Останнє посилання</a>')
    return "\n".join(parts)
