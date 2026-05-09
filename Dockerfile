# =========================================
# Общий образ для FastAPI и Streamlit
# В docker-compose.yml оба сервиса используют
# этот image, но запускаются разными командами.
# =========================================
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Устанавливаем зависимости отдельным слоем — пересборка кэшируется,
# пока requirements.txt не изменился.
COPY requirements.txt ./
RUN pip install --upgrade pip && pip install -r requirements.txt

# Кладём весь проект (compose всё равно перекроет volume-ом для dev-режима)
COPY . .

# Папка под SQLite — на неё навешивается named volume в compose
RUN mkdir -p /app/data /app/secrets

# Дефолтная команда — uvicorn (сервис api). Сервис admin переопределит её.
EXPOSE 8000 8501
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
