"""Завантаження конфігурації: ``config.yaml`` (watch-и) + ``.env`` (секрети)."""

from __future__ import annotations

from pathlib import Path

import yaml
from pydantic_settings import BaseSettings, SettingsConfigDict

from .models import WatchConfig


class Settings(BaseSettings):
    """Секрети та глобальні налаштування з ``.env`` / змінних оточення."""

    telegram_bot_token: str = ""
    telegram_chat_id: str = ""
    db_path: str = "data/bazos.db"
    request_delay_seconds: float = 1.5  # ввічлива пауза між сторінками
    user_agent: str = (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/124.0.0.0 Safari/537.36"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


def load_settings() -> Settings:
    return Settings()


def load_watches(config_path: str | Path = "config.yaml") -> list[WatchConfig]:
    """Читає ``config.yaml`` і повертає список ``WatchConfig``.

    Кидає ``ValueError`` за дублікати id або відсутні обов'язкові поля.
    """
    path = Path(config_path)
    if not path.exists():
        raise FileNotFoundError(f"Не знайдено файл конфігурації: {path}")

    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    entries = raw.get("watches", [])
    if not isinstance(entries, list) or not entries:
        raise ValueError("config.yaml: секція 'watches' порожня або відсутня")

    watches: list[WatchConfig] = []
    seen_ids: set[str] = set()
    for i, entry in enumerate(entries):
        if "id" not in entry or "query" not in entry:
            raise ValueError(f"watches[{i}]: обов'язкові поля 'id' та 'query'")
        wid = str(entry["id"])
        if wid in seen_ids:
            raise ValueError(f"Дубльований watch id: {wid!r}")
        seen_ids.add(wid)

        watches.append(
            WatchConfig(
                id=wid,
                query=str(entry["query"] or ""),
                subdomain=str(entry.get("subdomain", "www")),
                category=entry.get("category"),
                price_min=entry.get("price_min"),
                price_max=entry.get("price_max"),
                location=entry.get("location"),
                radius_km=entry.get("radius_km"),
                max_pages=int(entry.get("max_pages", 3)),
                schedule_minutes=entry.get("schedule_minutes"),
                schedule_cron=entry.get("schedule_cron"),
            )
        )
    return watches
