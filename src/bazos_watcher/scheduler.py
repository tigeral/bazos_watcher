"""Конвеєр прогону watch-ів та планувальник на APScheduler."""

from __future__ import annotations

import logging

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.interval import IntervalTrigger

from .analyzer import diff_scan
from .config import Settings
from .models import ScanDiff, WatchConfig
from .notifier import TelegramNotifier
from .scraper import fetch_listings
from .storage import Storage

log = logging.getLogger(__name__)

DEFAULT_INTERVAL_MINUTES = 60


def run_watch(
    watch: WatchConfig,
    settings: Settings,
    notifier: TelegramNotifier | None = None,
) -> ScanDiff:
    """Повний конвеєр одного watch: scrape → analyze → persist → notify.

    Відкриває власне з'єднання зі сховищем (безпечно для запуску з потоків
    планувальника). Перший прогін watch — baseline: наповнює БД без сповіщень.
    """
    log.info("▶ watch=%s старт", watch.id)
    listings = fetch_listings(watch, settings)

    with Storage(settings.db_path) as storage:
        baseline = not storage.has_history(watch.id)
        stored = storage.get_active_listings(watch.id)
        diff = diff_scan(watch.id, listings, stored, watch.max_pages)

        # Персист: оновити/реактивувати наявні, позначити зниклі, записати ціни.
        storage.upsert_listings(watch.id, listings)
        storage.mark_inactive(watch.id, [l.listing_id for l in diff.removed])
        storage.record_price_changes(watch.id, diff.price_changed)
        storage.log_scan(watch.id, watch.max_pages, len(listings))

    log.info(
        "✓ watch=%s знайдено=%d нових=%d зникло=%d зміна_ціни=%d%s",
        watch.id, len(listings), len(diff.new), len(diff.removed),
        len(diff.price_changed), " [baseline]" if baseline else "",
    )

    if baseline:
        log.info("watch=%s baseline — сповіщення не надсилаю", watch.id)
    elif notifier is not None:
        notifier.notify_diff(watch.id, diff)

    return diff


def run_all(watches: list[WatchConfig], settings: Settings) -> None:
    """Одноразовий прогін усіх watch-ів (для CLI run-once)."""
    notifier = TelegramNotifier(settings)
    for watch in watches:
        try:
            run_watch(watch, settings, notifier)
        except Exception:  # noqa: BLE001 — один watch не валить решту
            log.exception("watch=%s впав з помилкою", watch.id)


def _trigger(watch: WatchConfig):
    if watch.schedule_cron:
        return CronTrigger.from_crontab(watch.schedule_cron)
    minutes = watch.schedule_minutes or DEFAULT_INTERVAL_MINUTES
    if not watch.schedule_minutes:
        log.warning(
            "watch=%s без розкладу — використовую %d хв", watch.id, minutes
        )
    return IntervalTrigger(minutes=minutes)


def serve(watches: list[WatchConfig], settings: Settings) -> None:
    """Запускає планувальник: реєструє job на кожен watch і блокує процес."""
    notifier = TelegramNotifier(settings)
    if not notifier.configured:
        log.warning("Telegram не налаштовано — сповіщення вимкнені")

    scheduler = BlockingScheduler(timezone="Europe/Bratislava")
    for watch in watches:
        scheduler.add_job(
            run_watch,
            trigger=_trigger(watch),
            args=[watch, settings, notifier],
            id=watch.id,
            name=watch.id,
            max_instances=1,
            coalesce=True,
            misfire_grace_time=300,
        )
        log.info("Зареєстровано watch=%s", watch.id)

    # Початковий прогін одразу (наповнює baseline, не чекаючи першого тригера).
    log.info("Початковий прогін усіх watch-ів…")
    run_all(watches, settings)

    log.info("Планувальник запущено. Ctrl+C для зупинки.")
    try:
        scheduler.start()
    except (KeyboardInterrupt, SystemExit):
        log.info("Зупинка планувальника")
