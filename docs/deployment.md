# Production Deployment & Operations Runbook

This guide covers configuring, containerizing, deploying, and operating **Classic Orchard** in production using **Django 5.2 LTS**, **PostgreSQL 16**, **Redis 7**, **WhiteNoise**, and **Gunicorn**.

---

## 1. Environment Variable Reference

Copy `.env.example` to `.env` and configure all required values before booting in production:

| Variable | Required in Prod | Default | Description |
| :--- | :---: | :--- | :--- |
| `SECRET_KEY` | **Yes** | — | Cryptographic signing key (generate with `python -c "import secrets; print(secrets.token_urlsafe(64))"`). |
| `DJANGO_SETTINGS_MODULE` | **Yes** | `mysite.setting.prod` | Settings module (`mysite.setting.dev` locally, `mysite.setting.prod` in production). |
| `DEBUG` | **Yes** | `False` | Hard-locked to `False` inside `mysite/setting/prod.py`. |
| `ALLOWED_HOSTS` | **Yes** | — | Comma-separated hostnames (e.g., `app.yourdomain.com,www.yourdomain.com`). |
| `CSRF_TRUSTED_ORIGINS` | **Yes** | `""` | Comma-separated HTTPS origins (e.g., `https://app.yourdomain.com`). |
| `DATABASE_URL` | **Yes** | — | PostgreSQL DSN (e.g., `postgres://orchard:strongpass@db:5432/orchard_db`). |
| `DB_SSL_REQUIRE` | No | `False` | Set `True` when connecting to managed PostgreSQL (RDS, Cloud SQL, Neon, Supabase) requiring TLS. |
| `REDIS_URL` | Recommended | — | Redis connection URL (e.g., `redis://redis:6379/0`) for shared climate telemetry caching across workers. |
| `SECURE_SSL_REDIRECT` | No | `True` | Redirect HTTP to HTTPS behind TLS-terminating reverse proxy (`HTTP_X_FORWARDED_PROTO`). Set `False` only for local HTTP Docker tests. |
| `openweather_apikey` | Optional | `""` | OpenWeatherMap API key for live hyperlocal weather. If omitted, gracefully serves baseline fallback telemetry. |
| `EMAIL_BACKEND` | No | `smtp.EmailBackend` | Django email backend for password reset emails. |
| `EMAIL_HOST` | With SMTP | `smtp.gmail.com` | SMTP relay host. |
| `EMAIL_PORT` | With SMTP | `587` | SMTP port. |
| `EMAIL_USE_TLS` | With SMTP | `True` | Enable STARTTLS. |
| `EMAIL_HOST_USER` | With SMTP | `""` | SMTP username. |
| `EMAIL_HOST_PASSWORD` | With SMTP | `""` | SMTP app password / secret. |
| `DEFAULT_FROM_EMAIL` | No | `noreply@orchard.local` | Sender address for transactional emails. |

---

## 2. Docker Compose Deployment

The repository includes a multi-stage, non-root `Dockerfile` (`appuser`) and `docker-compose.yml` bundling **PostgreSQL 16**, **Redis 7**, and **Gunicorn (3 workers)**:

```bash
cp .env.example .env
# Set strong SECRET_KEY, POSTGRES_PASSWORD, ALLOWED_HOSTS, CSRF_TRUSTED_ORIGINS
docker compose up -d --build
```

### Build & Startup Lifecycle

1. **Builder Stage (`python:3.12-slim`)**: Compiles Python wheels cleanly without shipping build compilers to the final image.
2. **Runtime Stage**: Installs `libpq5` and GNU `gettext`, runs `python manage.py compilemessages` to generate `.mo` catalogs for all 8 non-English locales, and switches to non-root `appuser`.
3. **Container Entrypoint**:
   - Applies pending schema migrations (`python manage.py migrate --noinput`).
   - Collects compressed, hashed static files via WhiteNoise (`python manage.py collectstatic --noinput`).
   - Starts Gunicorn (`--workers 3 --timeout 60 --bind 0.0.0.0:8000`).

### Create an Initial Superuser Inside Docker

```bash
docker compose exec web python manage.py createsuperuser
```

---

## 3. Reverse Proxy & HTTPS (Nginx Example)

Terminate TLS at Nginx, Caddy, or a cloud load balancer and forward `X-Forwarded-Proto: https`:

```nginx
server {
    listen 443 ssl http2;
    server_name app.yourdomain.com;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto https;
    }

    location /media/ {
        alias /path/to/media/;
        expires 30d;
    }
}
```

> **Note:** Static files (`/static/*`) — including self-hosted `Amiri`, `Parastoo VF`, and `Mikhak VF` WOFF2 fonts, CSS, JS, and heritage artwork — are served directly with gzip/brotli compression and immutable cache headers by **WhiteNoise** (`CompressedManifestStaticFilesStorage`).

---

## 4. Production Verification Checklist

- [ ] `SECRET_KEY` is unique, ≥ 50 random characters, and never committed to git.
- [ ] `DJANGO_SETTINGS_MODULE=mysite.setting.prod` (`DEBUG=False`).
- [ ] `ALLOWED_HOSTS` and `CSRF_TRUSTED_ORIGINS` match your exact production domain(s).
- [ ] `SECURE_SSL_REDIRECT=True` behind HTTPS proxy (enables 1-year HSTS, `HttpOnly`/`Secure` session & CSRF cookies, `X-Frame-Options: DENY`).
- [ ] `GET /api/v1/health` returns HTTP `200` with `{"status": "ok"}`.
- [ ] Automated daily PostgreSQL backups configured (`pg_dump`).
- [ ] Translations compiled (`locale/*/LC_MESSAGES/django.mo` present — handled automatically by `Dockerfile`).

---

## 5. Database Backups & Upgrades

```bash
# Backup PostgreSQL
docker compose exec -T db pg_dump -U orchard orchard_db > backup_$(date +%Y%m%d).sql

# Zero-downtime-friendly release update
git pull origin main
docker compose up -d --build
```
