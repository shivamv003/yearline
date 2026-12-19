FROM node:24-bookworm-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 DATABASE_URL=sqlite+aiosqlite:////data/yearline.db
WORKDIR /srv
COPY backend/runtime.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt && pip check && \
    useradd --create-home --uid 10001 yearline && mkdir /data && chown yearline:yearline /data
COPY backend/app ./backend/app
COPY sample_data ./sample_data
COPY --from=web /web/dist ./frontend/dist
USER yearline
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=4s --start-period=15s --retries=4 CMD ["python","-c","import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/review',timeout=3)"]
CMD ["python","-m","uvicorn","app.main:app","--app-dir","backend","--host","0.0.0.0","--port","8000","--no-access-log","--no-proxy-headers"]

