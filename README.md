# AI Conference

Мультиагентный UI конференций: учёные + судьи, цитаты, форки, compact/expanded.

Серверное приложение на FastAPI + Jinja: HTML рендерится на сервере, действия идут через POST, база пишется на диск. Ответы локальные, без вызова реальных моделей.

## Стек

- Python 3 + FastAPI + Uvicorn
- Jinja2 (server-rendered HTML)
- Немного ванильного JS для прогрессивного улучшения (`app/static/app.js`)

## Запуск

```bat
py -3 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 5174
```

Страница: `http://127.0.0.1:5174/`. Порт задаётся флагом `--port` (по умолчанию в конфиге 5173).

## База на диске

Чаты пишутся в папку `E:\AI DATA BASE` (на Linux — если смонтировано в `/mnt/e`). В репозиторий база не входит.

Если диск E не подключён, запись завершается ошибкой `NO_DISK_E` (HTTP 409) — интерфейс покажет уведомление.

## Структура

```
app/
  main.py            # точка входа FastAPI, монтирование static, роутеры
  config.py          # host/port, имя папки базы, TTL корзины
  state.py           # процесс-wide workspace: вся логика + блокировка записи
  database.py        # чтение/запись формата базы на диск
  models.py          # структуры чатов (camelCase, как в JSON на диске)
  checks.py          # автопроверка вопросов и галлюцинаций
  folders.py         # папки: галлюцинации / bugfix / prompt engineering
  logs.py            # лог ветки чата
  scores.py          # метрики, рейтинги моделей, прогресс
  seed.py            # стартовые модели и задачи бенчмарка
  mock_replies.py    # локальные мок-ответы
  routes/
    pages.py         # GET-страницы (HTML)
    actions.py       # POST-действия (запись + redirect)
    database_api.py  # GET/POST /api/ai-database
  templates/         # Jinja-шаблоны
  static/            # app.css, app.js
requirements.txt
```

## Страницы

- `/` — сайдбар с конференциями, чатами и корзиной
- `/chats/{id}` — чат (compact / expanded)
- `/chats/{id}/log` — лог ветки
- `/folders/hallucinations`, `/folders/bugfix`, `/folders/prompts` — папки
- `/trash` — корзина (восстановление, 30 дней)
- `/benchmark` — сравнение моделей

## Возможности

1. **Цитаты** — выделение текста → «Ответить на выделенное», блок в поле ввода, подсветка в исходном сообщении.
2. **Форк** — две ветки с переключением активной.
3. **Настройки конференции** — имя, модели, веса метрик, API-ключи (заглушки, на диск не пишутся).
4. **Compact / Expanded** — синтез судьи vs учёные слева / судьи справа с Δ.
5. **DnD** — перетаскивание чатов в папки; корзина с восстановлением.
6. **Модели** — add/edit, роль учёный/судья, кросс-провайдер.
7. **Автопроверки** — вопросы и галлюцинации, ручные метки и репорты.
