# Fuente: EcMusika

Registro de autorización y límites de uso (v1.2, D2, D15).

| Campo | Valor |
|---|---|
| Sitio | https://www.ecmusika.com.ec |
| Acceso | WooCommerce Store API pública: `/wp-json/wc/store/v1/products?category=<ids>&per_page=100` |
| Categorías | guitarras 54, 55, 56, 57; amplificadores-de-instrumentos 78; accesorios-cuerdas 74 |
| Fecha de revisión | 2026-12-02 |
| **Decisión** | **`enabled=True`** |

## `robots.txt` (https://www.ecmusika.com.ec/robots.txt, 2026-12-02)

`User-agent: *` con `Disallow:` vacío en el bloque de Yoast; el bloque de WooCommerce solo restringe `wp-admin`, logs y `?add-to-cart=`. **No restringe `/wp-json/`.**

## Términos de uso (2026-12-02)

Se listaron todas las páginas publicadas del sitio (`/wp-json/wp/v2/pages`): Inicio, Contáctanos, Acerca de Nosotros, Home, Mi cuenta, Carrito, Tienda y Checkout. **El sitio no publica términos y condiciones ni política de uso**, así que no hay ninguna cláusula sobre acceso automatizado o reutilización del catálogo. No es un análisis jurídico; si la tienda publica reglas o pide que no se use su catálogo, se aplica el interruptor.

## Límites y compromisos

- User-Agent identificado: `GearWatch/<versión> (+personal learning project)`.
- Una consulta por página de 100 productos, 1 s entre páginas, `Retry-After` respetado; una corrida cada 6 h como máximo (`--every 360`).
- Solo datos comerciales públicos: nombre, precio, moneda, URL, stock, categorías y la URL de la miniatura (la imagen se enlaza, no se copia).
- Sin evadir protecciones: un `403`/`429` persistente hace fallar la fuente y queda en `source_runs`.

## Interruptor

`enabled=False` en `ECMUSIKA` (`app/sources.py`) o `UPDATE stores SET is_active = false WHERE slug = 'ecmusika-ec'`.

## Contacto

Página https://www.ecmusika.com.ec/contactanos/.
