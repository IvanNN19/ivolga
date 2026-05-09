"""
Google Calendar API — тонкая обёртка для админки.

Подразумевается Service Account-аутентификация (без OAuth-флоу в браузере),
что удобно для headless-серверов и контейнеров:

    1. Создайте Service Account в Google Cloud Console
       (см. README, раздел «Google Calendar API»).
    2. Скачайте JSON-ключ и положите в ./secrets/credentials.json
       (volume в docker-compose уже это монтирует в /app/secrets).
    3. В Google Calendar расшарьте нужный календарь на email сервис-аккаунта
       с правом «Внесение изменений в события».
    4. ID календаря (вида something@group.calendar.google.com) положите в
       переменную окружения GOOGLE_CALENDAR_ID.

Если credentials.json отсутствует — функция create_event() работает в
режиме «no-op»: возвращает None, не падает. Это нужно, чтобы админку и БД
можно было поднять и тестировать локально без настроенного GCal.
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

CREDENTIALS_PATH = Path(os.getenv("GOOGLE_CREDENTIALS_PATH", "secrets/credentials.json"))
CALENDAR_ID = os.getenv("GOOGLE_CALENDAR_ID", "primary")
TIMEZONE = os.getenv("GOOGLE_CALENDAR_TZ", "Europe/Moscow")
DEFAULT_DURATION_HOURS = 2

SCOPES = ["https://www.googleapis.com/auth/calendar"]


def _credentials_available() -> bool:
    return CREDENTIALS_PATH.exists() and CREDENTIALS_PATH.is_file()


def _get_service():
    """Ленивая инициализация — импортируем google-libs только при наличии ключей."""
    from google.oauth2 import service_account
    from googleapiclient.discovery import build

    creds = service_account.Credentials.from_service_account_file(
        str(CREDENTIALS_PATH), scopes=SCOPES
    )
    return build("calendar", "v3", credentials=creds, cache_discovery=False)


def create_event(
    title: str,
    description: str,
    date_iso: str,
    image_url: str = "",
    duration_hours: int = DEFAULT_DURATION_HOURS,
) -> Optional[str]:
    """
    Создаёт событие в Google Calendar и возвращает event_id.

    Если credentials.json не найден или вызов API упал — возвращает None
    и логирует предупреждение, чтобы админка не падала из-за интеграции.
    """
    if not _credentials_available():
        logger.warning(
            "Google credentials не найдены по пути %s — событие в календаре не создано.",
            CREDENTIALS_PATH,
        )
        return None

    try:
        service = _get_service()
        start = datetime.fromisoformat(date_iso)
        end = start + timedelta(hours=duration_hours)

        body = {
            "summary": title,
            "description": (description + (f"\n\n{image_url}" if image_url else "")).strip(),
            "start": {"dateTime": start.isoformat(), "timeZone": TIMEZONE},
            "end": {"dateTime": end.isoformat(), "timeZone": TIMEZONE},
        }

        event = service.events().insert(calendarId=CALENDAR_ID, body=body).execute()
        return event.get("id")
    except Exception:
        logger.exception("Не удалось создать событие в Google Calendar")
        return None


def delete_event(event_id: str) -> bool:
    """Удаляет событие из Google Calendar. Возвращает True при успехе."""
    if not _credentials_available() or not event_id:
        return False
    try:
        service = _get_service()
        service.events().delete(calendarId=CALENDAR_ID, eventId=event_id).execute()
        return True
    except Exception:
        logger.exception("Не удалось удалить событие %s из Google Calendar", event_id)
        return False
