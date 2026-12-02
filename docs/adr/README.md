# Decisiones de arquitectura (ADR)

| # | Decisión | Versión |
|---|----------|---------|
| 0001 | **PostgreSQL como única base.** SQLAlchemy 2 + Alembic; se aprovechan advisory locks, índices parciales, `ON CONFLICT` y `SKIP LOCKED` en lugar de Redis o colas. Consecuencia: no portable a SQLite. | v0.3 |
| 0002 | **Fuentes por la Store API pública de WooCommerce.** Tras el bloqueo anti-bot de Sytec, solo fuentes con API pública, `robots.txt` revisado, User-Agent identificable, 1 s entre páginas y `Retry-After`. Cada fuente se declara en `app/sources.py` y puede desactivarse; su revisión queda en `docs/sources/`. | v0.2, v0.5 |
| 0003 | **Matching por clave `marca:modelo`.** Reglas deterministas en lugar de similitud difusa: sin falsos positivos, con falsos negativos conocidos (modelos sin dígitos). Una tienda nunca aporta dos ofertas al mismo producto. | v0.5 |
| 0004 | **Historial solo en cambios.** Un punto por creación o cambio de precio, moneda o stock, en la misma transacción; mínimos, máximos y descuentos se calculan al consultar. | v0.6 |
| 0005 | **Tokens opacos.** 256 bits aleatorios, solo su SHA-256 en la base, 30 días; contraseñas con scrypt; límite de intentos por correo e IP con lock de PostgreSQL. Revocación inmediata sin claves de firma. | v0.8 |
| 0006 | **Bandeja de salida para correos.** Notificaciones `pending` creadas en la transacción de evaluación; envío posterior con `FOR UPDATE SKIP LOCKED`, reintentos y recuperación. Sin alertas duplicadas; entrega «al menos una vez». | v0.8 |
| 0007 | **Docker Compose detrás de nginx.** Una imagen backend (api, migrate, worker) y una frontend (nginx + proxy `/api`), un solo puerto publicado, TLS delante. Sin Kubernetes; el siguiente corte sería separar el worker. | v0.9 |

El razonamiento completo de cada decisión (alternativas y pruebas) está en el plan de la versión correspondiente en [`docs/plans/`](../plans/).
