# Checklist de release

Para publicar una versión (por ejemplo `v1.0.0`). La etiqueta y el GitHub Release se crean **después** de fusionar el PR, desde `main`.

## Antes de fusionar

- [ ] CI en verde en el PR (backend, frontend, compose-smoke).
- [ ] `CHANGELOG.md` con la versión y la fecha; versión actualizada en `app/api/main.py` y `frontend/package.json`.
- [ ] Migraciones probadas en limpio (`alembic upgrade head` sobre base vacía) y sobre una copia de la base de la versión anterior; `downgrade -1` funciona.
- [ ] Prueba de humo local: `docker compose -f docker-compose.prod.yml up -d --build --wait`, `curl http://127.0.0.1:8080/api/health/ready`.

## Publicar (tras fusionar)

```bash
git checkout main && git pull
git tag -a v1.0.0 -m "GearWatch 1.0.0"
git push origin v1.0.0
gh release create v1.0.0 --title "GearWatch 1.0.0" --notes-file <(sed -n '/## \[1.0.0\]/,/## \[0.9.0\]/p' CHANGELOG.md | head -n -1)
```

## Desplegar

- [ ] Backup: `docker compose -f docker-compose.prod.yml exec -T db pg_dump -U gearwatch -Fc gearwatch > pre-1.0.0.dump`.
- [ ] Definir `PUBLIC_BASE_URL` en `.env` si se usa SMTP.
- [ ] `git checkout v1.0.0 && docker compose -f docker-compose.prod.yml up -d --build --wait`.
- [ ] Comprobar `/api/health/ready` y revisar los logs del `worker` tras su primera corrida (`delisted`, `delist_skipped_reason`).
