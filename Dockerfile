FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# SQLite file lives here; mount a volume at /app if you need it to survive
# container replacement on your host (Railway volumes, Fly.io volumes, etc.)
ENV DATABASE_URL=sqlite:///./patients.db

EXPOSE 8000
# Shell form so $PORT (set by Railway/Render at runtime) is respected; falls
# back to 8000 for local `docker run` / Fly.io where $PORT isn't injected.
CMD uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
