"""
SQLite-обёртка для проекта «Иволга».

Три таблицы:
    excursions             — авторские экскурсии (наши)
    permanent_exhibitions  — постоянные музейные экспозиции города
    temporary_exhibitions  — временные/сезонные выставки и события
"""

from __future__ import annotations

import json
import os
import sqlite3
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Iterator, Optional

DB_PATH = Path(os.getenv("DB_PATH", "data/ivalga.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS excursions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    title           TEXT    NOT NULL,
    description     TEXT    NOT NULL DEFAULT '',
    date            TEXT    NOT NULL,
    image_url       TEXT    NOT NULL DEFAULT '',
    price_from      INTEGER,
    gcal_event_id   TEXT,
    created_at      TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_excursions_date ON excursions(date);

CREATE TABLE IF NOT EXISTS permanent_exhibitions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    title             TEXT    NOT NULL,
    organization      TEXT    NOT NULL DEFAULT '',
    organization_url  TEXT    NOT NULL DEFAULT '',
    address           TEXT    NOT NULL DEFAULT '',
    schedule          TEXT    NOT NULL DEFAULT '',
    map_url           TEXT    NOT NULL DEFAULT '',
    poster_url        TEXT    NOT NULL DEFAULT '',
    image_url         TEXT    NOT NULL DEFAULT '',
    is_top            INTEGER NOT NULL DEFAULT 0,
    sort_order        INTEGER NOT NULL DEFAULT 0,
    created_at        TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_perm_top ON permanent_exhibitions(is_top, sort_order);

CREATE TABLE IF NOT EXISTS temporary_exhibitions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    title             TEXT    NOT NULL,
    organization      TEXT    NOT NULL DEFAULT '',
    organization_url  TEXT    NOT NULL DEFAULT '',
    address           TEXT    NOT NULL DEFAULT '',
    map_url           TEXT    NOT NULL DEFAULT '',
    poster_url        TEXT    NOT NULL DEFAULT '',
    image_url         TEXT    NOT NULL DEFAULT '',
    tag               TEXT    NOT NULL DEFAULT 'Выставка',
    description       TEXT    NOT NULL DEFAULT '',
    date_start        TEXT    NOT NULL,
    date_end          TEXT    NOT NULL,
    dates             TEXT    NOT NULL DEFAULT '[]',
    date_kind         TEXT    NOT NULL DEFAULT 'range',
    show_in_calendar  INTEGER NOT NULL DEFAULT 1,
    is_top            INTEGER NOT NULL DEFAULT 0,
    gcal_event_id     TEXT,
    created_at        TEXT    NOT NULL DEFAULT (datetime('now'))
);
CREATE INDEX IF NOT EXISTS ix_temp_active ON temporary_exhibitions(date_end);
"""

# date_kind возможные значения
DATE_KINDS = ("single", "multiple", "range")

# Допустимые теги для временных мероприятий
TEMPORARY_TAGS = ["Выставка", "Спектакль", "Лекция", "Экскурсия", "Кино", "Интересное"]


@contextmanager
def get_conn() -> Iterator[sqlite3.Connection]:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()


def _ensure_column(conn: sqlite3.Connection, table: str, column: str, decl: str) -> None:
    """Идемпотентно добавляет колонку в таблицу, если её ещё нет."""
    cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
    if column not in cols:
        conn.execute(f"ALTER TABLE {table} ADD COLUMN {column} {decl}")


def init_db() -> None:
    """Создаёт таблицы и применяет лёгкие миграции к существующей БД."""
    with get_conn() as conn:
        conn.executescript(SCHEMA)
        # Миграции: безопасно добавляем колонки, если БД старая
        _ensure_column(conn, "excursions", "price_from", "INTEGER")
        _ensure_column(conn, "temporary_exhibitions", "dates",
                       "TEXT NOT NULL DEFAULT '[]'")
        _ensure_column(conn, "temporary_exhibitions", "date_kind",
                       "TEXT NOT NULL DEFAULT 'range'")
        _ensure_column(conn, "temporary_exhibitions", "show_in_calendar",
                       "INTEGER NOT NULL DEFAULT 1")
        _backfill_temporary_dates(conn)


def _backfill_temporary_dates(conn: sqlite3.Connection) -> None:
    """
    Для записей со старой схемой (только date_start/date_end) формируем
    dates[] и date_kind. Идемпотентно: трогаем только пустые dates.
    """
    rows = conn.execute(
        "SELECT id, date_start, date_end, dates FROM temporary_exhibitions"
    ).fetchall()
    for r in rows:
        if r["dates"] and r["dates"] != "[]":
            continue
        ds, de = r["date_start"], r["date_end"]
        if ds == de:
            kind, dates = "single", [ds]
        else:
            kind, dates = "range", [ds, de]
        conn.execute(
            "UPDATE temporary_exhibitions SET dates=?, date_kind=? WHERE id=?",
            (json.dumps(dates), kind, r["id"]),
        )


# =================== EXCURSIONS ===================

def list_excursions() -> list[dict]:
    with get_conn() as conn:
        rows = conn.execute(
            "SELECT id, title, description, date, image_url, price_from, gcal_event_id "
            "FROM excursions ORDER BY date ASC"
        ).fetchall()
    return [dict(r) for r in rows]


def get_excursion(excursion_id: int) -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT id, title, description, date, image_url, price_from, gcal_event_id "
            "FROM excursions WHERE id = ?", (excursion_id,)
        ).fetchone()
    return dict(row) if row else None


def add_excursion(*, title: str, description: str, date_iso: str,
                  image_url: str = "", price_from: Optional[int] = None,
                  gcal_event_id: Optional[str] = None) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO excursions (title, description, date, image_url, price_from, gcal_event_id) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (title, description, date_iso, image_url, price_from, gcal_event_id),
        )
        return cur.lastrowid


def update_excursion(excursion_id: int, *, title: str, description: str,
                     date_iso: str, image_url: str, price_from: Optional[int]) -> None:
    with get_conn() as conn:
        conn.execute(
            "UPDATE excursions SET title=?, description=?, date=?, image_url=?, price_from=? "
            "WHERE id = ?",
            (title, description, date_iso, image_url, price_from, excursion_id),
        )


def update_excursion_gcal(excursion_id: int, gcal_event_id: Optional[str]) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE excursions SET gcal_event_id=? WHERE id=?",
                     (gcal_event_id, excursion_id))


def delete_excursion(excursion_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM excursions WHERE id = ?", (excursion_id,))


# =================== PERMANENT EXHIBITIONS ===================

def list_permanent(top_only: Optional[bool] = None) -> list[dict]:
    sql = ("SELECT id, title, organization, organization_url, address, schedule, "
           "map_url, poster_url, image_url, is_top, sort_order "
           "FROM permanent_exhibitions ")
    args: tuple = ()
    if top_only is True:
        sql += "WHERE is_top = 1 "
    elif top_only is False:
        sql += "WHERE is_top = 0 "
    sql += "ORDER BY sort_order ASC, id ASC"
    with get_conn() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [dict(r) for r in rows]


def get_permanent(item_id: int) -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM permanent_exhibitions WHERE id=?", (item_id,)
        ).fetchone()
    return dict(row) if row else None


def add_permanent(**fields) -> int:
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO permanent_exhibitions "
            "(title, organization, organization_url, address, schedule, map_url, "
            " poster_url, image_url, is_top, sort_order) "
            "VALUES (:title, :organization, :organization_url, :address, :schedule, "
            "        :map_url, :poster_url, :image_url, :is_top, :sort_order)",
            fields,
        )
        return cur.lastrowid


def update_permanent(item_id: int, **fields) -> None:
    fields["id"] = item_id
    with get_conn() as conn:
        conn.execute(
            "UPDATE permanent_exhibitions SET "
            "title=:title, organization=:organization, organization_url=:organization_url, "
            "address=:address, schedule=:schedule, map_url=:map_url, "
            "poster_url=:poster_url, image_url=:image_url, "
            "is_top=:is_top, sort_order=:sort_order "
            "WHERE id=:id", fields,
        )


def delete_permanent(item_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM permanent_exhibitions WHERE id=?", (item_id,))


# =================== TEMPORARY EXHIBITIONS ===================

def _row_to_temporary(r: sqlite3.Row) -> dict:
    """Превращает строку SQLite в dict + парсит JSON-поле dates в list."""
    d = dict(r)
    raw_dates = d.get("dates") or "[]"
    try:
        d["dates"] = json.loads(raw_dates) if isinstance(raw_dates, str) else list(raw_dates)
    except json.JSONDecodeError:
        d["dates"] = []
    return d


def _normalize_dates(dates: list[str], date_kind: str) -> tuple[list[str], str, str]:
    """
    Нормализует список дат, возвращает (sorted_unique_dates, date_start, date_end).
    """
    cleaned = sorted({d for d in dates if d})
    if not cleaned:
        raise ValueError("Нужна хотя бы одна дата")
    return cleaned, cleaned[0], cleaned[-1]


def list_temporary(active_only: bool = True) -> list[dict]:
    """
    Возвращает временные мероприятия.
    Если active_only=True — только те, у которых последняя дата >= сегодня.
    """
    sql = ("SELECT id, title, organization, organization_url, address, map_url, "
           "poster_url, image_url, tag, description, date_start, date_end, "
           "dates, date_kind, show_in_calendar, is_top, gcal_event_id "
           "FROM temporary_exhibitions ")
    args: tuple = ()
    if active_only:
        sql += "WHERE date_end >= ? "
        args = (date.today().isoformat(),)
    sql += "ORDER BY is_top DESC, date_start ASC"
    with get_conn() as conn:
        rows = conn.execute(sql, args).fetchall()
    return [_row_to_temporary(r) for r in rows]


def get_temporary(item_id: int) -> Optional[dict]:
    with get_conn() as conn:
        row = conn.execute(
            "SELECT * FROM temporary_exhibitions WHERE id=?", (item_id,)
        ).fetchone()
    return _row_to_temporary(row) if row else None


def add_temporary(*, title: str, organization: str, organization_url: str,
                  address: str, map_url: str, poster_url: str, image_url: str,
                  tag: str, description: str,
                  dates: list[str], date_kind: str = "range",
                  show_in_calendar: int = 1, is_top: int = 0,
                  gcal_event_id: Optional[str] = None) -> int:
    if date_kind not in DATE_KINDS:
        raise ValueError(f"date_kind должен быть {DATE_KINDS}, получено {date_kind!r}")
    sorted_dates, date_start, date_end = _normalize_dates(dates, date_kind)
    payload = {
        "title": title, "organization": organization, "organization_url": organization_url,
        "address": address, "map_url": map_url, "poster_url": poster_url,
        "image_url": image_url, "tag": tag, "description": description,
        "date_start": date_start, "date_end": date_end,
        "dates": json.dumps(sorted_dates), "date_kind": date_kind,
        "show_in_calendar": int(show_in_calendar), "is_top": int(is_top),
        "gcal_event_id": gcal_event_id,
    }
    with get_conn() as conn:
        cur = conn.execute(
            "INSERT INTO temporary_exhibitions "
            "(title, organization, organization_url, address, map_url, poster_url, "
            " image_url, tag, description, date_start, date_end, dates, date_kind, "
            " show_in_calendar, is_top, gcal_event_id) "
            "VALUES (:title, :organization, :organization_url, :address, :map_url, "
            "        :poster_url, :image_url, :tag, :description, :date_start, "
            "        :date_end, :dates, :date_kind, :show_in_calendar, :is_top, :gcal_event_id)",
            payload,
        )
        return cur.lastrowid


def update_temporary(item_id: int, *, title: str, organization: str,
                     organization_url: str, address: str, map_url: str,
                     poster_url: str, image_url: str, tag: str, description: str,
                     dates: list[str], date_kind: str,
                     show_in_calendar: int, is_top: int) -> None:
    if date_kind not in DATE_KINDS:
        raise ValueError(f"date_kind должен быть {DATE_KINDS}, получено {date_kind!r}")
    sorted_dates, date_start, date_end = _normalize_dates(dates, date_kind)
    payload = {
        "id": item_id, "title": title, "organization": organization,
        "organization_url": organization_url, "address": address, "map_url": map_url,
        "poster_url": poster_url, "image_url": image_url, "tag": tag,
        "description": description, "date_start": date_start, "date_end": date_end,
        "dates": json.dumps(sorted_dates), "date_kind": date_kind,
        "show_in_calendar": int(show_in_calendar), "is_top": int(is_top),
    }
    with get_conn() as conn:
        conn.execute(
            "UPDATE temporary_exhibitions SET "
            "title=:title, organization=:organization, organization_url=:organization_url, "
            "address=:address, map_url=:map_url, poster_url=:poster_url, "
            "image_url=:image_url, tag=:tag, description=:description, "
            "date_start=:date_start, date_end=:date_end, dates=:dates, "
            "date_kind=:date_kind, show_in_calendar=:show_in_calendar, is_top=:is_top "
            "WHERE id=:id", payload,
        )


def update_temporary_gcal(item_id: int, gcal_event_id: Optional[str]) -> None:
    with get_conn() as conn:
        conn.execute("UPDATE temporary_exhibitions SET gcal_event_id=? WHERE id=?",
                     (gcal_event_id, item_id))


def delete_temporary(item_id: int) -> None:
    with get_conn() as conn:
        conn.execute("DELETE FROM temporary_exhibitions WHERE id=?", (item_id,))
