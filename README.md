# bazos-watcher

Стежить за оголошеннями на [bazos.sk](https://www.bazos.sk) за збереженими
запитами та надсилає в Telegram повідомлення про **нові** оголошення, **зміну
ціни** та **зникнення** старих. Підтримує кілька незалежних запитів, кожен зі
своїми фільтрами та розкладом.

## Як це працює

```
scheduler → scraper → storage → analyzer → notifier
```

- **scraper** — завантажує сторінки результатів пошуку (`requests` + `BeautifulSoup`),
  парсить оголошення, ходить по сторінках до ліміту `max_pages`.
- **storage** — SQLite (`data/bazos.db`): консолідований стан оголошень, історія
  цін, журнал сканів.
- **analyzer** — порівнює поточний скан із збереженим станом → нові / зниклі /
  зі зміною ціни.
- **notifier** — шле повідомлення в Telegram Bot API.
- **scheduler** — `APScheduler`, окрема задача на кожен watch зі своїм інтервалом
  або cron.

## Встановлення

Потрібен [uv](https://docs.astral.sh/uv/) і Python ≥ 3.14.

```powershell
uv sync
```

## Налаштування

### 1. Telegram (секрети)

Скопіюй `.env.example` у `.env` і заповни:

```
TELEGRAM_BOT_TOKEN=...   # від @BotFather
TELEGRAM_CHAT_ID=...     # твій chat id
```

Як отримати:
1. У Telegram напиши [@BotFather](https://t.me/BotFather) → `/newbot`, отримай **токен**.
2. Напиши своєму новому боту будь-яке повідомлення.
3. Відкрий `https://api.telegram.org/bot<ТОКЕН>/getUpdates` — знайди `chat.id`.

Перевір зв'язок:

```powershell
uv run python -m bazos_watcher test-telegram
```

### 2. Запити (`config.yaml`)

Кожен watch описується в `config.yaml`. Поля:

| поле | опис |
|------|------|
| `id` | унікальний слаг (ключ у БД) |
| `query` | пошуковий рядок |
| `category` | рубрика: `www` (усе), `auto`, `mobil`, `pc`, `elektro`, `reality`, `nabytok`, `sport`, … |
| `price_min` / `price_max` | фільтр ціни в євро (опц.) |
| `location` | PSČ, напр. `"05801"` (опц.) |
| `radius_km` | радіус від `location` (опц.) |
| `max_pages` | скільки сторінок сканувати (~20 оголошень/стор.) |
| `schedule_minutes` | інтервал у хвилинах |
| `schedule_cron` | АБО cron-вираз (5 полів) замість інтервалу |

## Запуск

```powershell
# показати налаштовані watch-и та згенеровані URL
uv run python -m bazos_watcher list

# одноразовий прогін (усі watch-и або один)
uv run python -m bazos_watcher run-once
uv run python -m bazos_watcher run-once --watch iphone-poprad

# запустити планувальник (довготривалий процес)
uv run python -m bazos_watcher serve
```

**Перший прогін кожного watch — baseline:** наповнює базу без сповіщень, щоб не
завалити тебе всіма наявними оголошеннями. Сповіщення приходять лише про зміни в
наступних сканах.

## Обмеження детекції зникнень

Зникнення зараховуються лише в межах просканованих сторінок (`max_pages`).
Оскільки bazos сортує за датою (новіші зверху), старе оголошення може «сповзти»
за межі `max_pages`, залишаючись активним — і буде хибно показане як зникле. Якщо
це важливо, став достатній `max_pages`.

## Розробка

```powershell
uv run pytest          # юніт-тести (analyzer + storage)
```

Структура:

```
src/bazos_watcher/
  models.py     # Listing, WatchConfig, ScanDiff
  config.py     # config.yaml + .env
  scraper.py    # завантаження + парсинг
  storage.py    # SQLite repository
  analyzer.py   # diff-логіка
  notifier.py   # Telegram
  scheduler.py  # APScheduler + конвеєр run_watch
  __main__.py   # CLI
```
