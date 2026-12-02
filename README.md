# RiffScout

**Explorador de instrumentos y ofertas.** (El proyecto se llamaba GearWatch; el repositorio y los nombres internos del código lo conservan.)

Comparador de precios de equipo musical en tiendas ecuatorianas: catálogo unificado, historial de precios y alertas por correo.

## Inicio rápido

```bash
cp .env.example .env    # define POSTGRES_PASSWORD
docker compose -f docker-compose.prod.yml up -d --build --wait
# abre http://127.0.0.1:8080
```

Desarrollo local: base con `docker compose up -d db`, backend con `.venv` + `uvicorn app.api.main:app`, frontend con `cd frontend && npm run dev`. Pruebas: `python -m pytest` y `cd frontend && npm test`.

Documentación: [arquitectura](docs/architecture.md) · [despliegue](docs/deploy.md) · [ADRs](docs/adr/README.md) · [planes por versión](docs/plans/).

## Persistencia (v0.3)

Requiere Docker. La app corre en el venv; solo PostgreSQL va en contenedor.

```bash
cp .env.example .env            # ajusta valores si hace falta (.env no se versiona)
docker compose up -d            # PostgreSQL 17 en 127.0.0.1:5432
pip install -r requirements.txt -r requirements-dev.txt
alembic upgrade head            # crea el esquema (usa DATABASE_URL de .env)

python scraper.py               # exporta data/products_<ts>.json
python -m app.ingest data/products_<ts>.json
```

Reingestar el mismo archivo no cambia nada (`unchanged=N`); un export más viejo no pisa datos más recientes.

### Pruebas

```bash
python -m pytest
```

Las de integración usan la base `gearwatch_test` (la crea el fixture) y se saltan si `TEST_DATABASE_URL` no está definida. Nunca tocan `gearwatch`.

### Verificación real (2026-12-01)

Scraper → ingesta → reingesta del mismo archivo: `created=22` y luego `unchanged=22`; `psql` muestra 1 tienda, 22 productos y 22 ofertas.

## API REST (v0.4)

Solo lectura sobre los datos de PostgreSQL. Con la base levantada y migrada:

```bash
uvicorn app.api.main:app --reload     # http://127.0.0.1:8000/docs
```

| Endpoint | Descripción |
|---|---|
| `GET /health` | `{"status":"ok"}`; `503` si la base no responde |
| `GET /stores` | Tiendas |
| `GET /products` | Productos con su `best_offer`. Filtros: `q`, `store`, `category`, `min_price`, `max_price`, `in_stock`. Orden: `sort` = `price`, `-price`, `name`, `-name`, `newest` |
| `GET /products/{id}` | Detalle de un producto (`404` si no existe) |
| `GET /products/{id}/offers` | Ofertas del producto |
| `GET /offers` | Ofertas, con los mismos filtros y `product_id` |

Paginación: `limit` (1–100, por defecto 20) y `offset` (0–10 000). La respuesta es `{items, total, limit, offset}`. Los precios salen como texto (`"59.90"`). Si cambian los datos entre dos peticiones (por ejemplo, una ingesta), las páginas pueden desplazarse.

### Verificación real (2026-12-01)

Con `uvicorn` levantado sobre los 22 productos ingeridos: `/health` da `ok`; `/products?limit=2&sort=price` devuelve `total=22`; `offset=5&limit=5` devuelve los ids 6 a 10; `/docs` responde `200` y OpenAPI lista las 6 rutas; un id inexistente da `404`.

## Multi-tienda (v0.5)

Dos fuentes WooCommerce, ambas con la categoría de pedales: **Import Music** (`importmusic-ec`) y **Ditronics Ecuador** (`ditronics-ec`). El registro de autorización de cada fuente está en `docs/sources/`.

```bash
python scraper.py --source ditronics-ec      # exporta data/products_<ts>.json de esa tienda
python -m app.ingest data/products_<ts>.json # la tienda se toma del propio export
python -m app.run                            # todas las fuentes: descarga, ingesta y registro
python -m app.run --source ditronics-ec      # solo una
python -m app.match --dry-run                # propone fusiones sin escribir
python -m app.match                          # completa claves y fusiona
```

- **Matching**: un producto es el mismo en dos tiendas solo si coinciden marca **y** modelo extraídos del nombre (`app/normalize.py`). Si falta alguno, no se unen: se prefiere no unir a unir mal. Una tienda nunca tiene dos ofertas en un mismo producto.
- **Fallos aislados**: `app.run` registra cada ejecución en `source_runs`. Si una fuente falla, las demás se procesan igual y el código de salida es distinto de 0.
- **Desactivar una fuente**: `enabled=False` en `app/sources.py` o `stores.is_active = false`.
- **API nueva**: `GET /products/{id}/comparison` (precios de cada tienda y diferencia contra la mejor oferta), `min_offers` y los campos `offers_count` y `stores_count` en `/products`, y `last_run` en `/stores`.

### Verificación real (2026-12-01)

`python -m app.run` ingirió Import Music (22 productos) y Ditronics (35) y dejó dos filas `ok` en `source_runs`; `app.match` completó 5 claves. **Las dos tiendas no comparten ninguna marca** (Import Music: Ampeg, Hotone, Line 6, Orange, Vox; Ditronics: Boss, Dunlop, Mooer, Nux, Zoom), así que hoy no hay productos para comparar: `min_offers=2` devuelve 0. La unión entre tiendas se prueba con fixtures controlados. La evidencia está en `docs/evidence/v0.5-matching.json`.

## Historial y automatización (v0.6)

```bash
alembic upgrade head                        # crea price_history y rellena un punto por oferta
python -m app.run                           # una corrida de todas las fuentes
python -m app.run --every 360               # repite cada 6 h (mínimo 60 min) hasta Ctrl+C
```

- **Historial**: `price_history` guarda un punto cuando una oferta se crea o cambia precio, moneda o stock, en la misma transacción. Una corrida sin cambios no escribe nada; `UNIQUE(offer_id, observed_at)` impide duplicados.
- **Detección de cambios**: cada corrida cuenta `price_changes` y `availability_changes` en `source_runs`.
- **Concurrencia**: cada fuente toma un lock de PostgreSQL; si ya hay otra corrida de esa fuente, la nueva queda `skipped`. Las corridas `running` de más de 1 h se cierran como `Abandoned`.
- **API nueva**: `GET /offers/{id}/history`, `GET /products/{id}/price-stats` (mínimo, máximo, primero y último por moneda) y `GET /price-changes?since=` (por defecto, últimos 7 días).
- **Programación en Windows**: como alternativa a `--every`, crear una tarea en el Programador de tareas que ejecute `.venv\Scripts\python.exe -m app.run` en la carpeta del proyecto.

### Verificación real (2026-12-02)

La migración rellenó 57 puntos (uno por oferta). La primera corrida detectó un cambio de disponibilidad en Ditronics (58 puntos); la segunda, sin cambios, no añadió ninguno. Evidencia en `docs/evidence/v0.6-history.json`.

## Frontend (v0.7)

```bash
uvicorn app.api.main:app --port 8000   # API
cd frontend && npm install && npm run dev   # http://localhost:5173
```

React + TypeScript + Vite en `frontend/`. El navegador llama a `/api/*` y Vite lo reenvía a la API (`VITE_API_TARGET` cambia el destino), así que el backend no abre CORS.

- **Catálogo** (`/`): buscador, filtros por marca, categoría, precio y stock, orden y paginación; todo queda en la URL.
- **Detalle** (`/products/:id`): comparador de tiendas, gráfico escalonado del historial (SVG propio) y mínimo/máximo histórico.
- **Descuentos** (`/deals`): ofertas en stock por debajo de su máximo registrado.
- **API nueva**: `brand` en `/products`, `GET /facets`, `GET /deals`, `GET /products/{id}/history`.
- Pruebas: `npm test` (Vitest + Testing Library), `npm run build` (incluye `tsc`).

### Verificación real (2026-12-02)

Con la API y Vite levantados, `/api/facets` devuelve 8 marcas reales (Boss 17, Nux 10, Zoom 5…), `brand=boss` filtra y `/products/1/history` devuelve su serie. `/deals` está vacío: aún no hay bajadas de precio registradas.

## Alertas (v0.8)

```bash
alembic upgrade head            # users, auth_tokens, login_attempts, watches, notifications
python -m app.alerts            # evalúa y envía alertas
python -m app.run --every 360   # corre las fuentes y luego las alertas (--no-alerts para omitirlas)
```

- **Cuentas**: `POST /auth/register`, `POST /auth/login` (token Bearer de 30 días; en la base solo su sha256), `POST /auth/logout`, `GET /me`. Contraseñas con scrypt. 5 fallos por correo o 30 por IP en 15 min → 429.
- **Favoritos**: `GET/PUT/DELETE /me/watches/{product_id}` con precio objetivo opcional (`target_price` + `currency`).
- **Alertas**: se avisa cuando la oferta en stock más barata alcanza el objetivo, y otra vez solo si baja más. Si vuelve a subir por encima, la alerta se rearma. Los correos pasan por una bandeja (`notifications`) con reintentos (máx. 5). La entrega es *al menos una vez*: si el proceso muere justo después de enviar, ese correo puede repetirse.
- **Correo**: sin `SMTP_HOST` en `.env` los correos solo se registran en el log. Con SMTP: `SMTP_HOST`, `SMTP_PORT` (587), `SMTP_USER`, `SMTP_PASSWORD`, `MAIL_FROM`.
- **Frontend**: inicio de sesión/registro, «Seguir» con precio objetivo en el detalle y «Mis favoritos». El token vive en `sessionStorage`.

### Verificación real (2026-12-02)

En la base de desarrollo: registro, login, un favorito con objetivo por encima del precio actual → la primera evaluación generó y «envió» 1 alerta (mailer de consola); la segunda, 0. Tras logout, `/me` devuelve 401. El usuario de prueba se borró después.

## Production readiness (v0.9)

- **Docker**: `Dockerfile` (backend: api, migrate, worker), `frontend/Dockerfile` (nginx con la SPA y proxy `/api`), `docker-compose.prod.yml` con un solo puerto publicado.
- **CI**: GitHub Actions corre pruebas backend contra PostgreSQL (falla si las de integración se saltarían), pruebas y build del frontend, y una prueba de humo del Compose.
- **Health**: `/health` (vivo) y `/health/ready` (base + migraciones). `/health` ya no consulta la base.
- **Logs**: `LOG_FORMAT=json` con `request_id` (`X-Request-ID`); credenciales y tokens se ocultan. Errores no controlados → 500 con `request_id`; Sentry opcional (`SENTRY_DSN`).
- **Documentación**: arquitectura, ADRs y guía de despliegue en `docs/`.

### Verificación real (2026-12-02)

`docker compose -f docker-compose.prod.yml up -d --build --wait` levantó db, migrate, api, worker y web sanos. A través de nginx: `/api/health/ready` → ok, `/api/products` con datos, la SPA sirve rutas profundas y las cabeceras de seguridad están presentes. El worker ingirió las dos tiendas y evaluó alertas. Un login con `X-Forwarded-For: 1.2.3.4` registró la IP real, no la falsificada.

## Versión 1.0

- **Ofertas retiradas**: cuando una tienda deja de publicar una oferta, una corrida completa la marca como no publicada (sin stock y con su punto de historial). No cuenta para la mejor oferta, descuentos ni alertas, y vuelve sola si reaparece. Si una corrida trae menos de la mitad del catálogo, no se retira nada.
- **Verificación de correo**: las alertas solo se envían a correos verificados. El registro manda un enlace (`/verify?token=…`, 48 h, un uso); se puede reenviar desde el aviso de la web.
- Cambios completos en [`CHANGELOG.md`](CHANGELOG.md); cómo publicar una versión en [`docs/release.md`](docs/release.md).

### Verificación real (2026-12-02)

Con `docker-compose.prod.yml` y datos reales: la primera corrida (código previo al ajuste D17) quedó «incompleta» porque ambas tiendas siempre descartan productos con precio 0; tras el ajuste, la corrida es completa, no retira nada (no faltaba nada) y registra `last_full_scan_at`. Registro vía nginx → correo de verificación en la bandeja → enviado por `app.alerts` (mailer de consola). Un token falso da 400 uniforme. Esta verificación destapó que el token se guardaba como JSON `null` en lugar de borrarse; corregido y cubierto por pruebas.

## Más tiendas y categorías (v1.2)

- **Categorías propias**: guitarras, amplificadores, pedales, pedaleras, cables, correas y forros (`app/taxonomy.py`). Cada producto se clasifica por su nombre (reglas por palabra completa, la primera que aparece gana) y, si no basta, por la categoría de la tienda. Lo que no encaja (cuerdas, púas, soportes, afinadores…) no entra al catálogo.
- **API**: `/products?category=` usa estas categorías (otro valor → 422); el slug de la tienda pasa a `source_category` en `/products` y `/offers`. `/facets` devuelve las categorías propias.
- **Fuentes**: Import Music, Ditronics y **EcMusika** activas. AudioPro Music y Distrimusic están registradas pero **desactivadas**: sus términos prohíben el acceso automatizado o republicar su material (`docs/sources/`).
- **Frontend**: chips de categoría sobre el catálogo.
- `python -m app.reclassify [--dry-run] [--force]` recalcula la categoría de los productos existentes.

### Verificación real (2026-12-02)

756 productos publicados de 3 tiendas, todos clasificados (guitarras 384, amplificadores 129, cables 92, pedales 68, forros 39, pedaleras 27, correas 17); 25 productos ya se comparan entre tiendas. Detalle en `docs/evidence/v1.2-catalog.json`.

## Más tiendas (v1.3)

- Nuevas fuentes activas: **Mas Musika** y **EQMusic** (Guayaquil). Sus términos se revisaron **antes** de consultar el catálogo (`docs/sources/masmusika.md`, `docs/sources/eqmusic.md`).
- Activas: Import Music, Ditronics, EcMusika, Mas Musika y EQMusic. Desactivadas por sus términos: AudioPro Music y Distrimusic.
- Una prueba comprueba que la CSP de nginx permite las imágenes de todas las tiendas activas (v1.2 olvidó la de EcMusika).
- **Accesorios** reemplaza a «correas» y «forros»: correas, seguros de correa, fundas, estuches y gig bags, soportes y pedestales de guitarra o bajo, afinadores y capos. Quedan seis categorías: guitarras, amplificadores, pedales, pedaleras, cables y accesorios. Un soporte solo cuenta si es para guitarra o bajo (un pedestal de teclado queda fuera). Las migraciones `1650a6478b6e` y `ef88e0e848a9` pasan las correas y los forros existentes a accesorios.

### Verificación real (2026-12-02)

Tras añadir accesorios y corregir los slugs de Mas Musika: guitarras 756, accesorios 257, amplificadores 193, pedales 166, cables 146, pedaleras 40. Los 22 soportes de guitarra que aparecían como guitarras quedaron en accesorios.

## Accesorios con subcategorías (v1.5)

- Categorías principales: **guitarras, amplificadores, pedales, pedaleras y accesorios**. Accesorios es «todo lo demás» de guitarra (cables incluidos).
- Subcategorías de accesorios, filtrables con `?subcategory=` y en la web con una segunda fila de chips: cables, correas, forros y estuches, soportes, cuerdas, púas, afinadores, capos, limpieza, interfaces, ecualizadores, fuentes de poder, inalámbricos, repuestos y otros.
- Ahora entran cuerdas, púas, kits de limpieza, interfaces de guitarra, ecualizadores, fuentes de poder y repuestos (pastillas, perillas, cejuelas). Siguen fuera otros instrumentos (batería, teclado, viento, violín), micrófonos de voz, parlantes e iluminación.
- Migración `7645e92adbc3`: añade `products.subcategory` y pasa `cables` a accesorios; luego `python -m app.reclassify --force`.

### Verificación real (2026-12-02)

Accesorios 1 356 (púas 331, cuerdas 292, cables 167, correas 146, repuestos 116, forros 79, capos 37, limpieza 35, soportes 33, afinadores 28, inalámbricos 15, fuentes 12, ecualizadores 8, interfaces 2, otros 55), guitarras 750, pedales 204, amplificadores 193, pedaleras 40.

## Bajos (v1.6)

- **Bajos** es categoría principal. Los amplificadores de bajo van a Amplificadores; cuerdas, fundas y pastillas de bajo, a sus subcategorías de Accesorios. Contrabajos y «sub-bajos» (parlantes) quedan fuera.
- «Bass» en un nombre es una palabra débil: «Bass Big Muff Fuzz» es un pedal y, si la tienda dice amplificador («Ampeg Rocket Bass»), manda la tienda.
- Se añadieron las categorías de bajos y amplificadores de bajo de las 5 tiendas activas; llegan en la siguiente corrida del worker.
