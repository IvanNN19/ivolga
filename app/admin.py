"""
Streamlit-админка проекта «Иволга».

Четыре раздела (sidebar):
    1. Экскурсии        — авторские экскурсии (наши; синк с GCal)
    2. Постоянные       — постоянные выставки города
    3. Временные        — временные выставки и события (синк с GCal)
    4. Тексты сайта     — редактирование static/content.json

Запуск (вне docker):
    streamlit run app/admin.py --server.port=8501
"""

from __future__ import annotations

import json
import os
import secrets
import sys
import time
from datetime import date, datetime, time as dtime, timedelta
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import streamlit as st

from app import db, gcal


ROOT = Path(__file__).resolve().parent.parent
CONTENT_PATH = ROOT / "static" / "content.json"
UPLOADS_DIR = Path(os.getenv("UPLOADS_DIR", str(ROOT / "uploads")))
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)

ADMIN_LOGIN = os.getenv("ADMIN_LOGIN", "admin")
ADMIN_PASSWORD = os.getenv("ADMIN_PASSWORD", "ivolga")


# =================== Утилиты ===================

def save_uploaded_file(uploaded) -> str:
    """Сохраняет файл, загруженный через st.file_uploader. Возвращает /uploads/<имя>."""
    suffix = Path(uploaded.name).suffix.lower() or ".bin"
    filename = f"{int(time.time())}-{secrets.token_hex(4)}{suffix}"
    target = UPLOADS_DIR / filename
    target.write_bytes(uploaded.getvalue())
    return f"/uploads/{filename}"


def login_gate() -> bool:
    if st.session_state.get("authenticated"):
        return True

    st.title("Иволга · Админка")
    st.caption("Войдите, чтобы управлять расписанием и текстами")
    with st.form("login_form"):
        login = st.text_input("Логин", autocomplete="username")
        password = st.text_input("Пароль", type="password", autocomplete="current-password")
        if st.form_submit_button("Войти", type="primary"):
            if login == ADMIN_LOGIN and password == ADMIN_PASSWORD:
                st.session_state["authenticated"] = True
                st.rerun()
            else:
                st.error("Неверный логин или пароль")
    return False


def image_input(label: str, current_url: str, key_prefix: str) -> str:
    """
    Загрузка изображения с ПК + предпросмотр.
    Возвращает либо новый /uploads/... либо старый current_url.
    """
    uploaded = st.file_uploader(
        label,
        type=["png", "jpg", "jpeg", "webp", "gif", "svg"],
        key=f"{key_prefix}_uploader",
    )
    if uploaded is not None:
        new_url = save_uploaded_file(uploaded)
        st.success(f"Файл загружен: `{new_url}`")
        return new_url
    if current_url:
        st.caption(f"Текущее фото: `{current_url}`")
    return current_url


# =================== Раздел: Экскурсии ===================

TELEGRAM_BOOK_HREF_DEFAULT = "https://t.me/ivolga1221"


def section_excursions() -> None:
    st.header("Экскурсии · авторские")
    st.caption("Эти экскурсии попадают в карусель на сайте и в наш Google Calendar.")

    # ----- Список + редактирование -----
    rows = db.list_excursions()
    selectable = ["+ Добавить новую"] + [f"#{r['id']} · {r['title']}" for r in rows]
    choice = st.selectbox("Что редактируем", selectable, key="exc_choice")

    editing: Optional[dict] = None
    if not choice.startswith("+"):
        idx = selectable.index(choice) - 1
        editing = rows[idx]

    with st.form("excursion_form", clear_on_submit=editing is None):
        title = st.text_input("Название*", value=editing["title"] if editing else "", max_chars=200)
        description = st.text_area(
            "Описание*",
            value=editing["description"] if editing else "",
            height=200,
            help="Можно несколько абзацев, разделяйте пустой строкой.",
        )
        c1, c2, c3 = st.columns(3)
        with c1:
            d_default = datetime.fromisoformat(editing["date"]).date() if editing else date.today()
            d = st.date_input("Дата*", value=d_default)
        with c2:
            t_default = datetime.fromisoformat(editing["date"]).time() if editing else dtime(18, 30)
            t = st.time_input("Время*", value=t_default)
        with c3:
            price_from = st.number_input(
                "Цена от (₽)",
                min_value=0, step=100,
                value=int(editing["price_from"]) if (editing and editing.get("price_from")) else 0,
                help="0 — не показываем цену.",
            )

        image_url = image_input(
            "Фото экскурсии",
            current_url=editing["image_url"] if editing else "",
            key_prefix=f"exc_img_{editing['id'] if editing else 'new'}",
        )

        sync_gcal = st.checkbox("Создать/обновить событие в Google Calendar", value=True)

        action_label = "Сохранить изменения" if editing else "Добавить экскурсию"
        submitted = st.form_submit_button(action_label, type="primary")

        if submitted:
            if not title.strip() or not description.strip():
                st.error("Название и описание обязательны.")
            else:
                date_iso = datetime.combine(d, t).isoformat(timespec="seconds")
                price_value = int(price_from) if price_from > 0 else None

                if editing:
                    db.update_excursion(
                        editing["id"],
                        title=title.strip(), description=description.strip(),
                        date_iso=date_iso, image_url=image_url, price_from=price_value,
                    )
                    excursion_id = editing["id"]
                    old_event = editing.get("gcal_event_id")
                else:
                    excursion_id = db.add_excursion(
                        title=title.strip(), description=description.strip(),
                        date_iso=date_iso, image_url=image_url, price_from=price_value,
                    )
                    old_event = None

                if sync_gcal:
                    if old_event:
                        gcal.delete_event(old_event)
                    new_event = gcal.create_event(
                        title=f"Экскурсия · {title.strip()}",
                        description=description.strip(),
                        date_iso=date_iso, image_url=image_url,
                    )
                    db.update_excursion_gcal(excursion_id, new_event)
                    if new_event:
                        st.success(f"Сохранено · GCal event `{new_event}`")
                    else:
                        st.warning("Сохранено в БД. Google Calendar не ответил (нет credentials.json).")
                else:
                    st.success("Сохранено (без синка с GCal).")
                st.rerun()

    # Удаление существующей
    if editing:
        st.divider()
        if st.button("🗑 Удалить экскурсию", key=f"del-exc-{editing['id']}"):
            if editing.get("gcal_event_id"):
                gcal.delete_event(editing["gcal_event_id"])
            db.delete_excursion(editing["id"])
            st.success("Удалено.")
            st.rerun()


# =================== Раздел: Постоянные ===================

def section_permanent() -> None:
    st.header("Постоянные выставки")
    st.caption("Музейные постоянные экспозиции. Топ показывается на главной вкладке «Главное».")

    rows = db.list_permanent()
    selectable = ["+ Добавить новую"] + [f"#{r['id']} · {r['organization']} — {r['title'][:60]}" for r in rows]
    choice = st.selectbox("Что редактируем", selectable, key="perm_choice")

    editing: Optional[dict] = None
    if not choice.startswith("+"):
        editing = rows[selectable.index(choice) - 1]

    with st.form("permanent_form"):
        c1, c2 = st.columns(2)
        with c1:
            organization = st.text_input("Организация*", value=editing["organization"] if editing else "",
                                         help="Например: Эрмитаж, Третьяковская галерея.")
            organization_url = st.text_input(
                "Ссылка на сайт организации",
                value=editing["organization_url"] if editing else "",
                placeholder="https://www.hermitagemuseum.org/",
            )
        with c2:
            address = st.text_input("Адрес", value=editing["address"] if editing else "")
            map_url = st.text_input(
                "Ссылка «на карте»",
                value=editing["map_url"] if editing else "",
                placeholder="https://yandex.ru/maps/?text=...",
            )

        title = st.text_input("Название экспозиции*", value=editing["title"] if editing else "")
        schedule = st.text_input(
            "Расписание", value=editing["schedule"] if editing else "",
            placeholder="Вт–Вс · 11:00–19:00",
        )
        poster_url = st.text_input(
            "Ссылка на афишу (страница выставки)",
            value=editing["poster_url"] if editing else "",
            placeholder="https://organization.ru/exhibitions/",
        )

        image_url = image_input(
            "Фото экспозиции",
            current_url=editing["image_url"] if editing else "",
            key_prefix=f"perm_img_{editing['id'] if editing else 'new'}",
        )

        c3, c4 = st.columns(2)
        with c3:
            is_top = st.checkbox(
                "Главное (показать на основной вкладке)",
                value=bool(editing["is_top"]) if editing else False,
            )
        with c4:
            sort_order = st.number_input(
                "Порядок сортировки",
                min_value=0, step=1,
                value=int(editing["sort_order"]) if editing else 0,
                help="Чем меньше — тем выше в списке.",
            )

        action_label = "Сохранить изменения" if editing else "Добавить выставку"
        if st.form_submit_button(action_label, type="primary"):
            if not title.strip() or not organization.strip():
                st.error("Название и организация обязательны.")
            else:
                payload = dict(
                    title=title.strip(),
                    organization=organization.strip(),
                    organization_url=organization_url.strip(),
                    address=address.strip(),
                    schedule=schedule.strip(),
                    map_url=map_url.strip(),
                    poster_url=poster_url.strip(),
                    image_url=image_url,
                    is_top=1 if is_top else 0,
                    sort_order=int(sort_order),
                )
                if editing:
                    db.update_permanent(editing["id"], **payload)
                else:
                    db.add_permanent(**payload)
                st.success("Сохранено.")
                st.rerun()

    if editing:
        st.divider()
        if st.button("🗑 Удалить выставку", key=f"del-perm-{editing['id']}"):
            db.delete_permanent(editing["id"])
            st.success("Удалено.")
            st.rerun()


# =================== Раздел: Временные ===================

DATE_KIND_OPTIONS = {
    "single":   "Один день",
    "multiple": "Несколько отдельных дней",
    "range":    "Диапазон (с… по…)",
}


def _temp_date_widgets(editing: Optional[dict]) -> tuple[str, list[str]]:
    """
    Рендерит виджеты выбора дат для temporary.
    Возвращает (date_kind, sorted_unique_dates_iso).
    """
    current_kind = (editing or {}).get("date_kind") or "range"
    if current_kind not in DATE_KIND_OPTIONS:
        current_kind = "range"

    kind_keys = list(DATE_KIND_OPTIONS.keys())
    kind_labels = list(DATE_KIND_OPTIONS.values())
    chosen_label = st.radio(
        "Тип дат*",
        kind_labels,
        index=kind_keys.index(current_kind),
        horizontal=True,
        key=f"temp_kind_{editing['id'] if editing else 'new'}",
    )
    chosen_kind = kind_keys[kind_labels.index(chosen_label)]

    existing_dates: list[str] = (editing or {}).get("dates") or []

    if chosen_kind == "single":
        default = date.fromisoformat(existing_dates[0]) if existing_dates else date.today()
        d = st.date_input("Дата*", value=default,
                          key=f"temp_single_{editing['id'] if editing else 'new'}")
        return "single", [d.isoformat()]

    if chosen_kind == "range":
        defaults_start = (date.fromisoformat(existing_dates[0])
                          if existing_dates else date.today())
        defaults_end = (date.fromisoformat(existing_dates[-1])
                        if existing_dates else date.today() + timedelta(days=14))
        c1, c2 = st.columns(2)
        with c1:
            d_start = st.date_input("Дата начала*", value=defaults_start,
                                    key=f"temp_rstart_{editing['id'] if editing else 'new'}")
        with c2:
            d_end = st.date_input("Дата окончания*", value=defaults_end,
                                  key=f"temp_rend_{editing['id'] if editing else 'new'}",
                                  help="После этой даты событие исчезает из ленты.")
        return "range", [d_start.isoformat(), d_end.isoformat()]

    # multiple — текстовое поле, по одной дате на строке
    placeholder = "2026-05-20\n2026-05-25\n2026-06-01"
    default_text = "\n".join(existing_dates) or ""
    raw = st.text_area(
        "Даты* (по одной в строке, формат YYYY-MM-DD)",
        value=default_text, height=120, placeholder=placeholder,
        key=f"temp_multi_{editing['id'] if editing else 'new'}",
    )
    parsed: list[str] = []
    bad: list[str] = []
    for line in raw.splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            parsed.append(date.fromisoformat(s).isoformat())
        except ValueError:
            bad.append(s)
    if bad:
        st.warning(f"Не распознаны как даты: {', '.join(bad)}")
    return "multiple", parsed


def section_temporary() -> None:
    st.header("Временные выставки и события")
    st.caption("Сезонные проекты. После последней даты автоматически пропадают с сайта. "
               "Топ (is_top=true) показывается крупными карточками.")

    rows = db.list_temporary(active_only=False)
    selectable = ["+ Добавить новое"] + [
        f"#{r['id']} · [{r['tag']}] {r['title'][:60]} (до {r['date_end']})" for r in rows
    ]
    choice = st.selectbox("Что редактируем", selectable, key="temp_choice")

    editing: Optional[dict] = None
    if not choice.startswith("+"):
        editing = rows[selectable.index(choice) - 1]

    # ----- Виджеты дат рисуем ВНЕ st.form, чтобы radio мог переключаться без submit -----
    st.markdown("### Даты события")
    date_kind, dates_iso = _temp_date_widgets(editing)

    with st.form("temporary_form"):
        c1, c2 = st.columns(2)
        with c1:
            title = st.text_input("Название*", value=editing["title"] if editing else "")
            organization = st.text_input("Организация*", value=editing["organization"] if editing else "")
            organization_url = st.text_input(
                "Ссылка на сайт организации (открывается по кнопке)",
                value=editing["organization_url"] if editing else "",
                placeholder="https://...",
            )
        with c2:
            tag_options = db.TEMPORARY_TAGS
            current_tag = editing["tag"] if editing else "Выставка"
            tag = st.selectbox(
                "Тег*", tag_options,
                index=tag_options.index(current_tag) if current_tag in tag_options else 0,
            )
            address = st.text_input("Адрес", value=editing["address"] if editing else "")
            map_url = st.text_input(
                "Ссылка «на карте»", value=editing["map_url"] if editing else "",
                placeholder="https://yandex.ru/maps/?text=...",
            )

        description = st.text_area(
            "Описание", value=editing["description"] if editing else "", height=140,
            help="Показывается в крупных карточках топа.",
        )
        poster_url = st.text_input(
            "Ссылка на афишу (страница события)",
            value=editing["poster_url"] if editing else "",
        )

        image_url = image_input(
            "Фото события",
            current_url=editing["image_url"] if editing else "",
            key_prefix=f"temp_img_{editing['id'] if editing else 'new'}",
        )

        c3, c4, c5 = st.columns(3)
        with c3:
            is_top = st.checkbox(
                "Топ — крупной карточкой",
                value=bool(editing["is_top"]) if editing else False,
            )
        with c4:
            show_in_calendar = st.checkbox(
                "Показывать на календаре",
                value=bool(editing.get("show_in_calendar", 1)) if editing else True,
                help="Если снять — событие будет в ленте и в Google Calendar, но не "
                     "будет рисоваться плашкой в месячной сетке экскурсий.",
            )
        with c5:
            sync_gcal = st.checkbox("Синк с Google Calendar", value=True)

        action_label = "Сохранить изменения" if editing else "Добавить событие"
        if st.form_submit_button(action_label, type="primary"):
            if not title.strip() or not organization.strip():
                st.error("Название и организация обязательны.")
            elif not dates_iso:
                st.error("Укажите хотя бы одну дату.")
            elif date_kind == "range" and len(dates_iso) >= 2 and dates_iso[1] < dates_iso[0]:
                st.error("Дата окончания не может быть раньше даты начала.")
            else:
                payload = dict(
                    title=title.strip(),
                    organization=organization.strip(),
                    organization_url=organization_url.strip(),
                    address=address.strip(),
                    map_url=map_url.strip(),
                    poster_url=poster_url.strip(),
                    image_url=image_url,
                    tag=tag,
                    description=description.strip(),
                    dates=dates_iso,
                    date_kind=date_kind,
                    show_in_calendar=1 if show_in_calendar else 0,
                    is_top=1 if is_top else 0,
                )
                if editing:
                    db.update_temporary(editing["id"], **payload)
                    item_id = editing["id"]
                    old_event = editing.get("gcal_event_id")
                else:
                    item_id = db.add_temporary(**{**payload, "gcal_event_id": None})
                    old_event = None

                if sync_gcal:
                    if old_event:
                        gcal.delete_event(old_event)
                    # Для GCal используем первую дату как точку события
                    new_event = gcal.create_event(
                        title=f"[{tag}] {title.strip()}",
                        description=description.strip(),
                        date_iso=f"{dates_iso[0]}T12:00:00",
                    )
                    db.update_temporary_gcal(item_id, new_event)
                    if new_event:
                        st.success(f"Сохранено · GCal event `{new_event}`")
                    else:
                        st.warning("Сохранено в БД. GCal не ответил.")
                else:
                    st.success("Сохранено (без синка с GCal).")
                st.rerun()

    if editing:
        st.divider()
        if st.button("🗑 Удалить событие", key=f"del-temp-{editing['id']}"):
            if editing.get("gcal_event_id"):
                gcal.delete_event(editing["gcal_event_id"])
            db.delete_temporary(editing["id"])
            st.success("Удалено.")
            st.rerun()


# =================== Раздел: Тексты сайта ===================

# Список простых полей, которые рендерятся отдельными виджетами.
# Тип: "text" (одна строка) или "area" (многострочная) или "url".
SIMPLE_TEXT_FIELDS = [
    ("site.title",                "text",  "Title страницы (вкладка браузера)"),
    ("site.description",          "area",  "Meta description"),

    ("intro.badge",               "text",  "Intro · бейдж сверху"),
    ("intro.titleHtml",           "area",  "Intro · заголовок (HTML с <br>)"),
    ("intro.leadHtml",            "area",  "Intro · абзац-1 (HTML)"),
    ("intro.subHtml",             "area",  "Intro · абзац-2 (HTML)"),

    ("permanent.badge",           "text",  "Постоянные · бейдж"),
    ("permanent.title",           "text",  "Постоянные · заголовок"),
    ("permanent.description",     "area",  "Постоянные · описание под заголовком"),
    ("permanent.modeMainLabel",   "text",  "Постоянные · вкладка «Главное»"),
    ("permanent.modeMoreLabel",   "text",  "Постоянные · вкладка «Ещё больше»"),
    ("permanent.mapLinkLabel",    "text",  "Постоянные · текст ссылки «на карте»"),

    ("temporary.badge",           "text",  "Временные · бейдж"),
    ("temporary.title",           "text",  "Временные · заголовок"),
    ("temporary.description",     "area",  "Временные · описание"),
    ("temporary.modeTopLabel",    "text",  "Временные · кнопка «Топ-3»"),
    ("temporary.modeAllLabel",    "text",  "Временные · кнопка «Все»"),
    ("temporary.ctaLabel",        "text",  "Временные · подпись на CTA-кнопке Топ-3"),
    ("temporary.allCtaLabel",     "text",  "Временные · «Подробнее» в списке"),

    ("tours.badge",               "text",  "Экскурсии · бейдж"),
    ("tours.title",               "text",  "Экскурсии · заголовок"),
    ("tours.description",         "area",  "Экскурсии · описание"),
    ("tours.bookHref",            "url",   "Экскурсии · куда ведёт «Записаться» (Telegram)"),
    ("tours.ctaLabel",            "text",  "Экскурсии · текст на кнопке «Записаться»"),
    ("tours.priceFromTemplate",   "text",  "Экскурсии · шаблон цены, например «от {price} ₽»"),

    ("about.badge",               "text",  "Об авторе · бейдж"),
    ("about.titleHtml",           "area",  "Об авторе · заголовок (HTML)"),
    ("about.ctaLabel",            "text",  "Об авторе · текст CTA-кнопки"),
    ("about.ctaHref",             "url",   "Об авторе · href CTA-кнопки"),
    ("about.socialsLabel",        "text",  "Об авторе · подпись «Я здесь:»"),

    ("contact.title",             "text",  "Контакт · заголовок"),
    ("contact.description",       "area",  "Контакт · текст"),
    ("contact.ctaLabel",          "text",  "Контакт · кнопка"),
    ("contact.ctaHref",           "url",   "Контакт · href кнопки"),

    ("footer.tagline",            "area",  "Футер · описание"),
    ("footer.copyrightTemplate",  "text",  "Футер · копирайт ({year} = текущий год)"),

    ("social.telegram.url",       "url",   "Соцсети · Telegram URL"),
    ("social.telegram.label",     "text",  "Соцсети · Telegram подпись"),
    ("social.vk.url",             "url",   "Соцсети · ВКонтакте URL"),
    ("social.vk.label",           "text",  "Соцсети · ВКонтакте подпись"),
    ("social.max.url",            "url",   "Соцсети · MAX URL"),
    ("social.max.label",          "text",  "Соцсети · MAX подпись"),
]


def get_path(obj: dict, path: str):
    cur = obj
    for k in path.split("."):
        if not isinstance(cur, dict):
            return None
        cur = cur.get(k)
    return cur


def set_path(obj: dict, path: str, value) -> None:
    keys = path.split(".")
    cur = obj
    for k in keys[:-1]:
        cur = cur.setdefault(k, {})
    cur[keys[-1]] = value


def section_content() -> None:
    st.header("Тексты сайта")
    st.caption(
        "Все тексты, заголовки, ссылки и соцсети лендинга. "
        f"Файл: `{CONTENT_PATH.relative_to(ROOT)}`. После сохранения хватит F5 в браузере."
    )

    if not CONTENT_PATH.exists():
        st.error(f"Файл {CONTENT_PATH} не найден.")
        return

    content = json.loads(CONTENT_PATH.read_text(encoding="utf-8"))

    tab_simple, tab_json = st.tabs(["📝 Простые поля", "🧰 Полный JSON"])

    with tab_simple:
        st.info(
            "Здесь вынесены ключевые тексты. Для редактирования списков навигации, "
            "массива абзацев «Об авторе» и шаблонов счётчиков используйте вкладку «Полный JSON».",
            icon="ℹ️",
        )
        with st.form("simple_content_form"):
            updates: dict[str, str] = {}
            current_section = None
            for path, kind, label in SIMPLE_TEXT_FIELDS:
                section = path.split(".")[0]
                if section != current_section:
                    st.subheader(section)
                    current_section = section
                current = get_path(content, path) or ""
                key = f"content_{path}"
                if kind == "area":
                    val = st.text_area(label, value=str(current), key=key, height=100)
                else:
                    val = st.text_input(label, value=str(current), key=key)
                updates[path] = val

            if st.form_submit_button("Сохранить изменения", type="primary"):
                for path, val in updates.items():
                    set_path(content, path, val)
                CONTENT_PATH.write_text(
                    json.dumps(content, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                st.success("Сохранено. Обновите страницу сайта (F5) — изменения применятся.")

    with tab_json:
        st.warning(
            "Будьте аккуратны: один невалидный символ — и сайт сломается. "
            "Валидируем JSON перед сохранением.",
            icon="⚠️",
        )
        raw = st.text_area(
            "content.json",
            value=json.dumps(content, ensure_ascii=False, indent=2),
            height=600,
            key="content_json_raw",
        )
        if st.button("Сохранить JSON", type="primary"):
            try:
                parsed = json.loads(raw)
            except json.JSONDecodeError as e:
                st.error(f"Невалидный JSON: {e}")
            else:
                CONTENT_PATH.write_text(
                    json.dumps(parsed, ensure_ascii=False, indent=2),
                    encoding="utf-8",
                )
                st.success("JSON сохранён. F5 на сайте.")


# =================== Точка входа ===================

SECTIONS = {
    "Экскурсии":         section_excursions,
    "Постоянные":        section_permanent,
    "Временные":         section_temporary,
    "Тексты сайта":      section_content,
}


def main() -> None:
    st.set_page_config(page_title="Иволга · Админка", page_icon="🪶", layout="wide")
    db.init_db()

    if not login_gate():
        st.stop()

    with st.sidebar:
        st.title("Иволга · Админка")
        section = st.radio("Раздел", list(SECTIONS.keys()), label_visibility="collapsed")
        st.divider()
        if st.button("Выйти", use_container_width=True):
            st.session_state.pop("authenticated", None)
            st.rerun()
        st.caption("Лендинг: http://localhost:8000")

    SECTIONS[section]()


if __name__ == "__main__":
    main()
