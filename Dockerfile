FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATABASE_PATH=/data/borrowings.sqlite3
ARG APP_VERSION=1.1.0
ARG GIT_COMMIT=unknown
ENV APP_VERSION=$APP_VERSION GIT_COMMIT=$GIT_COMMIT
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home --uid 10001 appuser
COPY --chown=appuser:appuser app.py ./
COPY --chown=appuser:appuser templates ./templates
COPY --chown=appuser:appuser static ./static
COPY --chown=appuser:appuser scripts ./scripts
RUN mkdir -p /data && chown appuser:appuser /data
USER appuser
EXPOSE 5000
CMD ["gunicorn","--bind=0.0.0.0:5000","--workers=2","--access-logfile=-","app:create_app()"]

