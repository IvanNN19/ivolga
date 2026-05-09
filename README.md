# Иволга — городской портал и сайт экскурсовода

MVP-стек: **FastAPI + Streamlit + SQLite + Google Calendar API**, упакованный в Docker Compose.

```
┌─────────────────────────────────────────────────────────────┐
│  Браузер                                                    │
│   ├── http://localhost:8000   → лендинг (FastAPI отдаёт HTML)│
│   ├── http://localhost:8000/api/excursions  → JSON          │
│   └── http://localhost:8501   → Streamlit-админка           │
└─────────────────────────────────────────────────────────────┘
                  │                              │
            ┌─────▼──────┐                ┌──────▼─────┐
            │  api       │                │  admin     │
            │  FastAPI   │                │  Streamlit │
            └─────┬──────┘                └──────┬─────┘
                  │      shared volume           │
                  └──────────►  data/ivalga.db ◄─┘
                                    │
                                    └────► Google Calendar API
                                          (через secrets/credentials.json)
```

## Структура проекта

```
ivalga_site/
├── index.html                # Лендинг (Tailwind CDN, всё рендерится из content.json + API)
├── static/
│   └── content.json          # ★ Все тексты сайта в одном месте — редактируйте здесь
├── images/                   # SVG-плейсхолдеры (заменяйте на свои фото)
├── app/
│   ├── main.py               # FastAPI: /api/excursions + раздача /static и /
│   ├── admin.py              # Streamlit: форма добавления, авторизация
│   ├── db.py                 # SQLite helpers (init/CRUD)
│   └── gcal.py               # Обёртка над Google Calendar API
├── scripts/
│   └── init_db.py            # Создание схемы + 6 демо-экскурсий
├── data/                     # SQLite-файл (volume; в git не попадает)
├── secrets/
│   ├── credentials.example.json
│   └── credentials.json      # ← положите сюда ключ Service Account
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
├── .env.example
└── README.md
```

---

## Быстрый старт через Colima + Docker Compose

### 1. Поставьте и запустите Colima (если ещё нет)

```bash
brew install colima docker docker-compose
colima start --cpu 2 --memory 4
docker info        # должно ответить без ошибок
```

### 2. Скопируйте окружение и отредактируйте пароль

```bash
cd ~/Desktop/ivalga_site
cp .env.example .env
# отредактируйте .env: ADMIN_PASSWORD=…
```

### 3. Соберите образ и поднимите сервисы

```bash
docker compose build
docker compose up -d
```

После запуска:

| Сервис | URL |
|---|---|
| Лендинг | http://localhost:8000 |
| API     | http://localhost:8000/api/excursions |
| Админка | http://localhost:8501 |

### 4. Заполните БД демо-данными (один раз)

```bash
docker compose exec api python -m scripts.init_db
```

Скрипт идемпотентный: если в БД уже есть строки — повторный запуск ничего не сделает.

### 5. Логи и остановка

```bash
docker compose logs -f api    # логи бэкенда
docker compose logs -f admin  # логи админки
docker compose down           # остановить
docker compose down -v        # остановить + удалить volumes (БД!)
```

---

## Локальный запуск без Docker (для разработки)

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt

# Создать БД и наполнить демо-данными
python -m scripts.init_db

# Терминал 1 — FastAPI
uvicorn app.main:app --reload --port 8000

# Терминал 2 — Streamlit
streamlit run app/admin.py --server.port=8501
```

---

## Подключение Google Calendar API

Бэкенд использует **Service Account** (без OAuth-флоу в браузере) — это безопасный путь для headless-серверов.

### 1. Создайте проект в Google Cloud

1. Откройте https://console.cloud.google.com/
2. Создайте новый проект (или выберите существующий).
3. В разделе **APIs & Services → Library** найдите «Google Calendar API» → **Enable**.

### 2. Создайте Service Account

1. **APIs & Services → Credentials → Create Credentials → Service Account**.
2. Имя: `ivalga-bot` (любое). Пропустите шаги с ролями — они не нужны для Calendar API.
3. Откройте созданный сервис-аккаунт → вкладка **Keys → Add Key → Create new key → JSON**.
4. Скачается JSON-файл — положите его в проект:

   ```bash
   mv ~/Downloads/your-project-*.json secrets/credentials.json
   ```

### 3. Создайте календарь и расшарьте его на сервис-аккаунт

1. https://calendar.google.com/ → слева **«Другие календари» → «+» → «Создать календарь»**.
2. После создания откройте его настройки → **«Доступ для отдельных пользователей и групп»**.
3. Добавьте email сервис-аккаунта (он внутри `credentials.json` в поле `client_email`, например `ivalga-bot@your-project-id.iam.gserviceaccount.com`).
4. Выдайте право **«Внесение изменений в события»**.
5. Прокрутите ниже до раздела **«Интеграция календаря»** — скопируйте **«Идентификатор календаря»** (формат `...@group.calendar.google.com`).

### 4. Пропишите ID календаря в `.env`

```bash
GOOGLE_CALENDAR_ID=ваш_идентификатор@group.calendar.google.com
GOOGLE_CALENDAR_TZ=Europe/Moscow
```

### 5. Перезапустите сервисы

```bash
docker compose down && docker compose up -d
```

Готово. Теперь при добавлении экскурсии через Streamlit-админку (с галочкой «Создать событие в Google Calendar») событие автоматически попадает в ваш календарь, а его `event_id` сохраняется в SQLite.

> **Если `credentials.json` отсутствует** — админка продолжает работать в режиме «только БД»: данные сохраняются, но событие в календаре не создаётся (видно в виде warning-сообщения).

---

## Как работает фронтенд

[index.html](index.html) — единый файл, но **все тексты вынесены в [static/content.json](static/content.json)**. При загрузке страницы:

1. `fetch('/static/content.json')` — забираем тексты, ссылки и списки выставок.
2. `applyContent()` раскладывает их по DOM:
   - элементы с `data-content="path.to.key"` получают `textContent`,
   - элементы с `data-content-html="path"` — `innerHTML` (для ссылок и `<br>`),
   - списки навигации, футера, постоянных и временных выставок рендерятся из соответствующих массивов.
3. `fetch('/api/excursions')` — рендерит карусель экскурсий и события в календаре.

### Где править что

| Хочу изменить… | Куда лезть |
|---|---|
| Любой текст на лендинге (заголовки, описания, badge'и, CTA-кнопки) | [`static/content.json`](static/content.json) |
| Список постоянных выставок (музеев) | `permanent.items` в `content.json` |
| Топ-3 + полный список временных выставок | `temporary.items` в `content.json` (поле `featured: true` → попадает в Топ-3) |
| Навигацию шапки и футера | `header.nav` / `footer.nav` в `content.json` |
| Контакты и соцсети в футере | `footer.contacts` |
| Календарь Google в постоянных выставках (iframe `src`) | `permanent.calendarSrc` |
| Расписание авторских экскурсий | через **Streamlit-админку** на http://localhost:8501 (данные в SQLite) |
| Само устройство страницы (разметка, классы Tailwind) | [`index.html`](index.html) |

После правки `content.json` — **рестарт не нужен**, просто F5 в браузере. Файл раздаётся как обычная статика.

Если бэкенд или `content.json` недоступны — на странице остаются fallback-тексты (которые есть в HTML). Это graceful degradation.

---

## Поля БД (`excursions`)

| Поле | Тип | Описание |
|---|---|---|
| `id` | INTEGER PK | Авто-инкремент |
| `title` | TEXT | Название экскурсии |
| `description` | TEXT | Описание (можно несколько абзацев через `\n\n`) |
| `date` | TEXT (ISO-8601) | Дата и время начала: `2026-05-12T18:30:00` |
| `image_url` | TEXT | Относительный путь (`/images/tour-1.svg`) или абсолютный URL |
| `gcal_event_id` | TEXT NULL | ID события в Google Calendar (после успешного создания) |
| `created_at` | TEXT | Заполняется автоматически |

---

## Траблшутинг

**Колима не стартует** — `colima delete && colima start --cpu 2 --memory 4`.

**`docker compose build` падает на pip install** — внутри `.venv` под macOS бывают конфликты архитектур (arm64 vs x86_64). В Colima по умолчанию `aarch64` — все пакеты ставятся под него.

**Streamlit крашится с ImportError** — проверьте, что `app/__init__.py` существует (создан пустым).

**`/api/excursions` возвращает `[]`** — БД пуста. Запустите `docker compose exec api python -m scripts.init_db`.

**Картинки не открываются** — путь `image_url` должен начинаться с `/images/...` или `/static/...` или быть полным `https://...`.

**Календарь в админке выдаёт warning «не найден credentials»** — проверьте, что `secrets/credentials.json` существует и корректно подмонтирован: `docker compose exec api ls -la /app/secrets`.
