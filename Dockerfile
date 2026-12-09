FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt requirements-postgres.txt ./
RUN pip install -r requirements-postgres.txt

COPY . .

# Betikler Windows'ta düzenlenmiş olabilir: CRLF satır sonlarını LF'ye çevir.
RUN sed -i 's/\r$//' scripts/*.sh \
    && useradd --create-home --uid 1000 dys \
    && mkdir -p /app/media /app/staticfiles /app/reports \
    && chown -R dys:dys /app

USER dys

EXPOSE 8000

ENTRYPOINT ["sh", "/app/scripts/entrypoint.sh"]
CMD ["python", "-m", "waitress", "--listen=0.0.0.0:8000", "--threads=8", "config.wsgi:application"]
