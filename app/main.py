"""
FastAPI-бэкенд проекта «Иволга».

Эндпойнты:
    GET /api/excursions    — экскурсии (наши)
    GET /api/permanent     — постоянные выставки (?top=true|false для фильтра)
    GET /api/temporary     — временные выставки (только активные по умолчанию)
    GET /                  — лендинг (index.html)

Статика:
    /images, /static, /uploads
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import db

ROOT = Path(__file__).resolve().parent.parent
UPLOADS_DIR = Path(os.getenv("UPLOADS_DIR", str(ROOT / "uploads")))

app = FastAPI(title="Ivolga API", version="0.2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://localhost:5500", "http://127.0.0.1:5500"],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup() -> None:
    db.init_db()
    # На прод-окружении (Fly.io и т.п.) при первом запуске БД пустая —
    # сидим демо-данные, чтобы заказчик сразу увидел работающий сайт.
    if os.getenv("AUTO_SEED") == "1" and not db.list_excursions() and not db.list_permanent():
        try:
            from scripts.init_db import seed_excursions, seed_permanent, seed_temporary
            seed_excursions()
            seed_permanent()
            seed_temporary()
        except Exception as e:
            # Не валим запуск из-за ошибки в seed — просто логируем
            import logging
            logging.getLogger(__name__).warning("Auto-seed failed: %s", e)


# -------- API --------

@app.get("/api/excursions")
def list_excursions() -> list[dict]:
    return db.list_excursions()


@app.get("/api/permanent")
def list_permanent(top: Optional[bool] = Query(default=None)) -> list[dict]:
    return db.list_permanent(top_only=top)


@app.get("/api/temporary")
def list_temporary(include_past: bool = Query(default=False)) -> list[dict]:
    """По умолчанию возвращаем только события, чей date_end >= сегодня."""
    return db.list_temporary(active_only=not include_past)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok"}


# -------- Статика --------

# SVG-плейсхолдеры
images_dir = ROOT / "images"
if images_dir.exists():
    app.mount("/images", StaticFiles(directory=str(images_dir)), name="images")

# Произвольная фронт-статика (в т.ч. content.json)
static_dir = ROOT / "static"
static_dir.mkdir(exist_ok=True)
app.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

# Загруженные через админку фотографии. Путь конфигурируется через UPLOADS_DIR.
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")


@app.get("/")
def index() -> FileResponse:
    return FileResponse(str(ROOT / "index.html"), media_type="text/html")
