# Despliegue

Requisitos: un host con Docker y Docker Compose, y un proxy TLS delante (Caddy, Traefik o el balanceador del proveedor).

## Primer despliegue

```bash
git clone https://github.com/ibcg04/GearWatch.git && cd GearWatch
cp .env.example .env        # define al menos POSTGRES_PASSWORD (larga y aleatoria)
docker compose -f docker-compose.prod.yml up -d --build --wait
curl http://127.0.0.1:8080/api/health/ready
```

`migrate` aplica las migraciones y termina; `api` y `worker` arrancan después. `web` escucha en `127.0.0.1:8080` y el proxy TLS reenvía a ese puerto.

## TLS y cabeceras

- Terminar HTTPS en el proxy y redirigir HTTP → HTTPS.
- Añadir `Strict-Transport-Security: max-age=31536000; includeSubDomains` en el proxy TLS (el nginx interno sirve HTTP).
- nginx sobrescribe `X-Forwarded-For` con la IP que ve; la API solo confía en nginx (`--forwarded-allow-ips 172.28.0.10`).

## Secretos

- Solo en el `.env` del host (permisos `600`), nunca en el repositorio ni en las imágenes.
- Rotar `POSTGRES_PASSWORD`: `ALTER USER gearwatch PASSWORD '...'`, actualizar `.env` y `docker compose -f docker-compose.prod.yml up -d`.
- Rotar `SMTP_PASSWORD` o `SENTRY_DSN`: actualizar `.env` y reiniciar `api` y `worker`.

## Copias de seguridad

```bash
# diario, desde el cron del host
docker compose -f docker-compose.prod.yml exec -T db pg_dump -U gearwatch -Fc gearwatch > backup-$(date +%F).dump
# restaurar
docker compose -f docker-compose.prod.yml exec -T db pg_restore -U gearwatch -d gearwatch --clean < backup.dump
```

## Actualizar

```bash
git pull && docker compose -f docker-compose.prod.yml up -d --build --wait
```

## Observabilidad

- `docker compose -f docker-compose.prod.yml logs -f api worker`: JSON, una línea por evento; filtrar por `request_id`.
- Para Sentry: añadir `sentry-sdk` a `requirements.txt`, reconstruir y definir `SENTRY_DSN`.

## Vercel (v1.7)

Producción: https://riffscout-ten.vercel.app

| Pieza | En Vercel |
|---|---|
| Web | Sitio estático (`frontend/dist`), mismas cabeceras de seguridad que nginx (`vercel.json`). |
| API | Función Python `api/index.py` (FastAPI montada en `/api`), `maxDuration` 300 s. |
| Base | Neon Postgres (Marketplace de Vercel). Se usa `DATABASE_URL_UNPOOLED`: el pooler rompe los locks de sesión y `statement_timeout`. |
| Worker | Vercel Cron diario (plan Hobby): una tienda por hora de 06:00 a 10:00 UTC y alertas a las 11:00 UTC (`/api/cron/*`, protegido con `CRON_SECRET`). |

Variables de producción: `DATABASE_URL`/`DATABASE_URL_UNPOOLED` (las crea Neon), `CRON_SECRET`, `CLIENT_IP_HEADER=x-real-ip`, `LOG_FORMAT=json`, `EXPORT_DIR=/tmp/riffscout-exports`. Para correos: `SMTP_*`, `MAIL_FROM` y `PUBLIC_BASE_URL`.

```bash
npx vercel login && npx vercel link --project riffscout
npx vercel env pull .env.local                 # credenciales de Neon (no versionar)
DATABASE_URL=<DATABASE_URL_UNPOOLED> alembic upgrade head
npx vercel deploy --prod
```

Logs: `npx vercel logs --deployment riffscout-ten.vercel.app`.
