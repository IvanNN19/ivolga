"""
Создаёт схему, применяет миграции, и при пустых таблицах добавляет демо-данные.

Запуск:
    python -m scripts.init_db                # внутри venv
    docker compose exec api python -m scripts.init_db
"""

from __future__ import annotations

import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import db


# ----- Экскурсии -----
SEED_EXCURSIONS = [
    {
        "title": "Северный модерн: камень, орнамент, тишина",
        "description": (
            "Двухчасовая прогулка по Петроградской стороне, спроектированной плеядой "
            "архитекторов начала XX века. Лидваль, Бубырь, Шауб — рассмотрим фасады "
            "из карельского гранита, барельефы с совами, маками и виноградной лозой.\n\n"
            "Поговорим о том, как доходный дом стал главным жанром архитектуры эпохи."
        ),
        "image_url": "/images/tour-1.svg",
        "price_from": 2800,
    },
    {
        "title": "Передвижники: правда и театр",
        "description": (
            "Разбираем «Бурлаков на Волге», «Боярыню Морозову» и «Неизвестную» — "
            "картины, которые мы знаем по учебникам, но редко смотрим внимательно.\n\n"
            "Маршрут по залам Русского музея с остановками у ключевых полотен."
        ),
        "image_url": "/images/tour-2.svg",
        "price_from": 2200,
    },
    {
        "title": "Закрытые дворы Литейной части",
        "description": (
            "Маршрут по парадным и дворам-колодцам, в которые обычно не попасть с улицы. "
            "Витражи начала века, чугунные перила, дверные ручки в форме змей и львов.\n\n"
            "Поговорим о тех, кто здесь жил: писатели, инженеры, врачи."
        ),
        "image_url": "/images/tour-3.svg",
        "price_from": 3200,
    },
    {
        "title": "Как смотреть авангард",
        "description": (
            "Камерная лекция-разговор о Малевиче, Гончаровой, Татлине и Лисицком. "
            "Учимся читать беспредметное искусство через биографию и манифесты."
        ),
        "image_url": "/images/tour-4.svg",
        "price_from": 1500,
    },
    {
        "title": "Белые ночи на Мойке",
        "description": (
            "Литературная прогулка от Юсуповского дворца до Конюшенной площади. "
            "Пушкин, Блок, Бродский — город как страница, написанная поэтами."
        ),
        "image_url": "/images/tour-5.svg",
        "price_from": 2500,
    },
    {
        "title": "Шагал. Между двух миров",
        "description": (
            "Сопровождение по временной выставке — ранние витебские работы, парижский "
            "период, библейские циклы и театральные эскизы."
        ),
        "image_url": "/images/tour-6.svg",
        "price_from": 2400,
    },
]

# ----- Постоянные выставки -----
SEED_PERMANENT = [
    {
        "title": "Главный музейный комплекс",
        "organization": "Эрмитаж",
        "organization_url": "https://www.hermitagemuseum.org/",
        "address": "Дворцовая площадь, 2",
        "schedule": "Вт–Вс · 11:00–19:00 (Ср, Пт до 20:00)",
        "map_url": "https://yandex.ru/maps/?text=Эрмитаж",
        "poster_url": "",
        "image_url": "/images/exhibit-1.svg",
        "is_top": 1,
    },
    {
        "title": "Постоянная экспозиция · Корпус Бенуа",
        "organization": "Русский музей",
        "organization_url": "https://rusmuseum.ru/",
        "address": "Инженерная улица, 4",
        "schedule": "Пн, Ср–Вс · 10:00–18:00 · Чт 13:00–21:00",
        "map_url": "https://yandex.ru/maps/?text=Русский+музей",
        "poster_url": "",
        "image_url": "/images/exhibit-2.svg",
        "is_top": 1,
    },
    {
        "title": "Русское искусство XII–начала XX века",
        "organization": "Третьяковская галерея",
        "organization_url": "https://www.tretyakovgallery.ru/",
        "address": "Лаврушинский пер., 10",
        "schedule": "Вт–Вс · 10:00–18:00 (Чт–Сб до 21:00)",
        "map_url": "https://yandex.ru/maps/?text=Третьяковская+галерея",
        "poster_url": "",
        "image_url": "/images/exhibit-3.svg",
        "is_top": 1,
    },
    {
        "title": "Античность · Импрессионисты · Коллекция Морозовых",
        "organization": "Пушкинский музей",
        "organization_url": "https://pushkinmuseum.art/",
        "address": "Волхонка, 12",
        "schedule": "Вт, Ср, Пт–Вс · 11:00–20:00 · Чт до 21:00",
        "map_url": "https://yandex.ru/maps/?text=Пушкинский+музей",
        "poster_url": "",
        "image_url": "/images/tour-1.svg",
        "is_top": 0,
    },
    {
        "title": "Анфилада · Россия XV–XX век",
        "organization": "Музей архитектуры им. Щусева",
        "organization_url": "https://muar.ru/",
        "address": "Воздвиженка, 5/25",
        "schedule": "Вт–Вс · 11:00–20:00",
        "map_url": "https://yandex.ru/maps/?text=Музей+архитектуры",
        "poster_url": "",
        "image_url": "/images/tour-2.svg",
        "is_top": 0,
    },
    {
        "title": "Современное искусство · постоянные проекты",
        "organization": "Гараж",
        "organization_url": "https://garagemca.org/",
        "address": "Парк Горького",
        "schedule": "Ежедневно · 11:00–21:00",
        "map_url": "https://yandex.ru/maps/?text=Гараж+Парк+Горького",
        "poster_url": "",
        "image_url": "/images/tour-3.svg",
        "is_top": 0,
    },
]

# ----- Временные выставки -----
def seed_temporary_dates():
    """Привязываем демо-даты к текущему месяцу, чтобы выставки не «протухли»."""
    today = date.today()
    return [
        {
            "title": "Шагал. Между двух миров",
            "organization": "Русский музей",
            "organization_url": "https://rusmuseum.ru/",
            "address": "Корпус Бенуа · Инженерная улица, 4",
            "map_url": "https://yandex.ru/maps/?text=Корпус+Бенуа",
            "poster_url": "https://rusmuseum.ru/exhibitions/",
            "image_url": "/images/exhibit-1.svg",
            "tag": "Выставка",
            "description": "Большая ретроспектива — витебские годы, парижский период, библейские циклы и театральные эскизы. Шагал из тех, кого важно смотреть в нужном порядке.",
            "date_start": today.isoformat(),
            "date_end":   (today + timedelta(days=20)).isoformat(),
            "is_top": 1,
        },
        {
            "title": "Передвижники: правда и театр",
            "organization": "Третьяковская галерея",
            "organization_url": "https://www.tretyakovgallery.ru/",
            "address": "Лаврушинский пер., 10",
            "map_url": "https://yandex.ru/maps/?text=Третьяковка",
            "poster_url": "https://www.tretyakovgallery.ru/exhibitions/",
            "image_url": "/images/exhibit-2.svg",
            "tag": "Выставка",
            "description": "Зачем художники конца XIX века придумали «новую честность» и почему она же оказалась режиссурой? Репин, Крамской, Суриков, Маковский.",
            "date_start": today.isoformat(),
            "date_end":   (today + timedelta(days=40)).isoformat(),
            "is_top": 1,
        },
        {
            "title": "Авангард в архитектуре",
            "organization": "Музей архитектуры им. Щусева",
            "organization_url": "https://muar.ru/",
            "address": "Воздвиженка, 5/25",
            "map_url": "https://yandex.ru/maps/?text=Музей+архитектуры",
            "poster_url": "https://muar.ru/exhibitions/",
            "image_url": "/images/exhibit-3.svg",
            "tag": "Выставка",
            "description": "Конструктивизм, который мы каждый день проходим мимо. Чертежи Гинзбурга и Мельникова, фотографии 1920-х и живые здания.",
            "date_start": today.isoformat(),
            "date_end":   (today + timedelta(days=55)).isoformat(),
            "is_top": 1,
        },
        {
            "title": "Графика Серебряного века",
            "organization": "Эрмитаж",
            "organization_url": "https://www.hermitagemuseum.org/",
            "address": "Главный штаб",
            "map_url": "", "poster_url": "", "image_url": "",
            "tag": "Выставка",
            "description": "",
            "date_start": today.isoformat(),
            "date_end":   (today + timedelta(days=10)).isoformat(),
            "is_top": 0,
        },
        {
            "title": "Лекция: Малевич и круг УНОВИС",
            "organization": "Гараж",
            "organization_url": "https://garagemca.org/",
            "address": "Парк Горького",
            "map_url": "", "poster_url": "", "image_url": "",
            "tag": "Лекция",
            "description": "",
            "date_start": today.isoformat(),
            "date_end":   (today + timedelta(days=5)).isoformat(),
            "is_top": 0,
        },
        {
            "title": "Японская гравюра укиё-э",
            "organization": "Пушкинский музей",
            "organization_url": "https://pushkinmuseum.art/",
            "address": "Волхонка, 12",
            "map_url": "", "poster_url": "", "image_url": "",
            "tag": "Выставка",
            "description": "",
            "date_start": today.isoformat(),
            "date_end":   (today + timedelta(days=24)).isoformat(),
            "is_top": 0,
        },
    ]


def seed_excursions() -> int:
    base = datetime.now().replace(hour=18, minute=30, second=0, microsecond=0)
    offsets = [3, 8, 15, 20, 27, 36]
    inserted = 0
    for item, off in zip(SEED_EXCURSIONS, offsets):
        date_iso = (base + timedelta(days=off)).isoformat(timespec="seconds")
        db.add_excursion(
            title=item["title"],
            description=item["description"],
            date_iso=date_iso,
            image_url=item["image_url"],
            price_from=item["price_from"],
        )
        inserted += 1
    return inserted


def seed_permanent() -> int:
    for i, item in enumerate(SEED_PERMANENT):
        db.add_permanent(
            title=item["title"],
            organization=item["organization"],
            organization_url=item["organization_url"],
            address=item["address"],
            schedule=item["schedule"],
            map_url=item["map_url"],
            poster_url=item["poster_url"],
            image_url=item["image_url"],
            is_top=item["is_top"],
            sort_order=i,
        )
    return len(SEED_PERMANENT)


def seed_temporary() -> int:
    items = seed_temporary_dates()
    for item in items:
        # Из старого формата seed (date_start/date_end) → новый (dates + date_kind)
        ds = item.pop("date_start")
        de = item.pop("date_end")
        if ds == de:
            kind, dates = "single", [ds]
        else:
            kind, dates = "range", [ds, de]
        db.add_temporary(
            **item,
            dates=dates,
            date_kind=kind,
            show_in_calendar=1,
            gcal_event_id=None,
        )
    return len(items)


def main() -> None:
    print(f"[init_db] DB path: {db.DB_PATH.resolve()}")
    db.init_db()

    if not db.list_excursions():
        n = seed_excursions()
        print(f"[init_db] Экскурсии: добавлено {n}")
    else:
        print(f"[init_db] Экскурсии: уже {len(db.list_excursions())}, seed пропущен")

    if not db.list_permanent():
        n = seed_permanent()
        print(f"[init_db] Постоянные выставки: добавлено {n}")
    else:
        print(f"[init_db] Постоянные выставки: уже {len(db.list_permanent())}, seed пропущен")

    if not db.list_temporary(active_only=False):
        n = seed_temporary()
        print(f"[init_db] Временные выставки: добавлено {n}")
    else:
        print(f"[init_db] Временные выставки: уже {len(db.list_temporary(active_only=False))}, seed пропущен")


if __name__ == "__main__":
    main()
