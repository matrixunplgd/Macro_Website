FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --system app
USER app
# One free web instance hosts the API and its single collector worker.
# Both share the same SQLite database; the worker collects immediately, then hourly.
CMD ["sh", "-c", "alembic upgrade head && python -m app.cli init && (python -m app.worker &) && exec uvicorn app.main:app --host 0.0.0.0 --port $PORT"]
