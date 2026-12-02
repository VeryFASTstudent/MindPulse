FROM python:3.12-slim

ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    SENTIMENT_BACKEND=vader SENTIMENT_ENABLED=true

WORKDIR /opt/mindpulse
COPY backend/requirements-web.txt ./requirements-web.txt
RUN pip install --no-cache-dir -r requirements-web.txt \
    && useradd --no-create-home --uid 10001 mindpulse
COPY --chown=mindpulse:mindpulse backend ./backend
COPY --chown=mindpulse:mindpulse web ./web
WORKDIR /opt/mindpulse/backend
USER mindpulse
EXPOSE 10000
CMD ["sh", "-c", "exec uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-10000}\" --no-access-log"]
