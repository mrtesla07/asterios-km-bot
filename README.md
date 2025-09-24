# Telegram Bot (Asterios KM) — Docker

## Быстрый старт

1. **Сбрось старый токен** у @BotFather и возьми новый.
2. Скопируй `.env.example` в `.env` и пропиши `TELEGRAM_TOKEN`.

```bash
cp .env.example .env
nano .env  # вставь токен
```

3. Собери и запусти:

```bash
docker compose build
docker compose up -d
```

Логи:

```bash
docker compose logs -f
```

Остановить:

```bash
docker compose down
```

## Что внутри

- Таймзона — `Europe/Moscow` (и в контейнере через `tzdata`, и в коде через `ZoneInfo`).
- Планирование через `JobQueue.run_daily` (00:10, 06:00, 10:00, 15:00 MSK).
- MarkdownV2 с экранированием динамики.
- Безопасный токен: читается только из `TELEGRAM_TOKEN`.

## Настройка

Если нужно вынести id чатов в переменные окружения — добавь в `docker-compose.yml`
и меняй чтение в `app.py`.

