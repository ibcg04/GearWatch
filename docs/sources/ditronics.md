# Fuente: Ditronics Ecuador

Registro de autorización y de límites de uso (v0.5, D1).

| Campo | Valor |
|---|---|
| Sitio | https://ditronics.ec |
| Acceso | WooCommerce Store API pública: `/wp-json/wc/store/v1/products?category=303&per_page=100` |
| Categorías | v1.2: guitarras 129/128/130, amplificadores-de-guitarra 278, pedaleras 303, cables-y-accesorios 656 (antes solo 303) |
| Fecha de revisión | 2026-12-01 |

## Revisión de `robots.txt` (2026-12-01)

Permite `User-agent: *` con `Allow: /`. Solo restringe `/wp-admin/`, `/wp-includes/`, carrito, pago, cuenta y parámetros `?orderby=`, `?filter_` y `?add-to-cart=`. **No restringe `/wp-json/`.**

## Revisión de los términos de uso (2026-12-01)

Se leyó https://ditronics.ec/terminos-condiciones/ buscando por palabras clave (scraping, automatizado, robot, extracción, copia, reproducción, propiedad intelectual). **No se encontró ninguna cláusula sobre acceso automatizado, extracción ni reproducción de contenido**; los términos tratan de registro de usuarios, pagos, envíos y garantías. Fue una búsqueda por palabras clave, no un análisis jurídico: si la tienda publica o aplica reglas distintas, se aplica el interruptor de abajo.

## Límites y compromisos

- User-Agent identificado: `GearWatch/<versión> (+personal learning project)`.
- `per_page=100`, 1 s de pausa entre páginas, reintentos acotados con `Retry-After` (ver `scraper.py`).
- Uso manual: como mucho una ejecución diaria. No hay ejecución periódica hasta v0.6.
- Se guardan solo datos comerciales públicos del catálogo: nombre, precio, moneda, URL, stock, categorías y la URL de la miniatura (v1.1: la imagen se enlaza, no se copia). No se guardan descripciones.
- Sin evadir protecciones: ante un `403`/`429` persistente o una página anti-bot la fuente falla y queda registrada en `source_runs`.

## Interruptor de desactivación

Se desactiva de inmediato ante un bloqueo, un requerimiento de la tienda o un cambio de términos:

1. `enabled=False` en `DITRONICS` (`app/sources.py`), o
2. `UPDATE stores SET is_active = false WHERE slug = 'ditronics-ec'`.

`python -m app.run` y `python scraper.py --source ditronics-ec` omiten la fuente en ambos casos.

## Contacto

Datos públicos de la tienda en sus propios términos: `info@ditronics.ec`.
