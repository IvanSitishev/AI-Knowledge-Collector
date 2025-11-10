# AI-Knowledge-Collector
 
Проект для автоматического сбора знаний из Telegram-чатов, их тематической обработки (LLM/эмбеддинги) и публикации в виде связанных Markdown-страниц с UI на Docsify и RAG-поиском.

## Обзор
- Поток: `Telegram → Collector → /data (raw JSON) → Processor (LLM/кластеризация) → /docs/topics (Markdown) → Docsify → Vector Search (RAG)`
- Компоненты: `Collector`, `Processor`, `Storage (/data)`, `Docsify UI`, `RAG Search`.

## Структура проекта
```
/data/raw_messages
/data/topics
/data/tasks
/docs/topics
/scripts
```

## Быстрый старт (локально)
- Установи Python 3.11+.
- Установи зависимости: `pip install -r requirements.txt`.
- Подготовь переменные окружения (для Docker Compose можно через файл `.env` в корне):
  - `TELEGRAM_API_ID` и `TELEGRAM_API_HASH`
  - `OPENAI_API_KEY`
  - опционально: `TELEGRAM_SESSION`

## Запуск через Docker Compose
- Docsify UI: `docker compose up docsify` → открой `http://localhost:3000/`.
- Collector/Processor будут добавлены по мере реализации скриптов (`scripts/collector.py`, `scripts/processor.py`).

## Сервисы
- `collector` — забирает сообщения из чатов/каналов Telegram и сохраняет JSON в `/data/raw_messages`.
- `processor` — преобразует сообщения в тематические заметки (`/docs/topics/<project>/<topic_id>.md`), добавляет связи и граф.
- `docsify` — визуализирует накопленные темы, поддерживает wiki-ссылки `[[topic_id]]`.

## Следующие шаги (план)
- Этап 2: реализация сбора сообщений (Telethon) + сохранение в `/data/raw_messages/YYYY-MM-DD_chatID.json`.
- Этап 3–4: кластеризация/LLM и генерация Markdown с YAML-метаданными, связями и задачами.
- Этап 6–7: настройка Docsify и базовый RAG-поиск по темам.

Подробнее см. `Plan.md`.