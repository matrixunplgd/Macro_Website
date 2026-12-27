FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --system app
USER app
CMD ["sh", "-c", "alembic upgrade head && python -m app.cli init && exec uvicorn app.main:app --host 0.0.0.0 --port $PORT"]
