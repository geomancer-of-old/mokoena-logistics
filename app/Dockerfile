FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# Dependencies first, so code changes don't reinstall them.
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY wsgi.py .
COPY mokoena ./mokoena

# Run as an unprivileged user, not root.
RUN useradd --system --no-create-home --uid 10001 mokoena
USER mokoena

# Bind to localhost only: Nginx on the host is the only way in (compose uses network_mode: host).
ENV BIND=127.0.0.1:8000 WORKERS=3
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,os;urllib.request.urlopen('http://'+os.environ['BIND']+'/healthz',timeout=2)"

CMD ["sh", "-c", "exec gunicorn --bind \"$BIND\" --workers \"$WORKERS\" --access-logfile - --error-logfile - wsgi:app"]
