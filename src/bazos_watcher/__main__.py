"""CLI: serve / run-once / list."""

from __future__ import annotations

import argparse
import logging
import sys

from .config import load_settings, load_watches
from .scheduler import run_all, run_watch, serve


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="bazos_watcher", description="Стежить за оголошеннями bazos.sk")
    parser.add_argument("-c", "--config", default="config.yaml", help="шлях до config.yaml")
    parser.add_argument("-v", "--verbose", action="store_true", help="докладні логи")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("serve", help="запустити планувальник (довготривалий процес)")

    p_once = sub.add_parser("run-once", help="одноразовий прогін")
    p_once.add_argument("--watch", help="id конкретного watch (інакше всі)")

    sub.add_parser("list", help="показати налаштовані watch-и")
    sub.add_parser("test-telegram", help="надіслати тестове повідомлення в Telegram")

    args = parser.parse_args(argv)
    _setup_logging(args.verbose)

    settings = load_settings()
    try:
        watches = load_watches(args.config)
    except (FileNotFoundError, ValueError) as exc:
        print(f"Помилка конфігурації: {exc}", file=sys.stderr)
        return 1

    if args.command == "list":
        for w in watches:
            sched = w.schedule_cron or (
                f"кожні {w.schedule_minutes} хв" if w.schedule_minutes else "(за замовч.)"
            )
            print(f"{w.id}: '{w.query}' [{w.category}] стор.{w.max_pages} · {sched}")
            print(f"    {w.search_url()}")
        return 0

    if args.command == "test-telegram":
        from .notifier import TelegramNotifier

        notifier = TelegramNotifier(settings)
        if not notifier.configured:
            print("Telegram не налаштовано: заповни TELEGRAM_BOT_TOKEN і TELEGRAM_CHAT_ID у .env", file=sys.stderr)
            return 1
        ok = notifier.send("✅ <b>bazos-watcher</b> підключено. Тестове повідомлення.")
        print("Надіслано ✓" if ok else "Не вдалось надіслати ✗", file=sys.stderr if not ok else sys.stdout)
        return 0 if ok else 1

    if args.command == "run-once":
        if args.watch:
            selected = [w for w in watches if w.id == args.watch]
            if not selected:
                print(f"Немає watch з id={args.watch!r}", file=sys.stderr)
                return 1
            from .notifier import TelegramNotifier

            run_watch(selected[0], settings, TelegramNotifier(settings))
        else:
            run_all(watches, settings)
        return 0

    if args.command == "serve":
        serve(watches, settings)
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
