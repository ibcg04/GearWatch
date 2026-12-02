# Fuente: Import Music

Registro de autorización y límites de uso (fuente original de v0.2; ficha formal en v1.2, D15).

| Campo | Valor |
|---|---|
| Sitio | https://importmusic.ec |
| Acceso | WooCommerce Store API pública: `/wp-json/wc/store/v1/products?category=<ids>&per_page=100` |
| Categorías | guitarras 41/42/44, amplificador-de-guitarra 52, pedaleras-efectos 97, estuches 280, accesorios-instrumentos-musicales 62, cables 265 |
| Fecha de revisión | 2026-12-02 |
| **Decisión** | **`enabled=True`** |

## `robots.txt` (2026-12-02)

Solo restringe `wp-admin`, logs y `?add-to-cart=`; el bloque de Yoast tiene `Disallow:` vacío. **No restringe `/wp-json/`.**

## Términos de uso (2026-12-02)

Las páginas legales publicadas son `politica-de-privacidad` (≈ 500 palabras) y `politica-privacidad` (≈ 830 palabras); se leyeron completas. Tratan de datos personales, cookies y devoluciones. **No hay términos y condiciones ni cláusulas sobre acceso automatizado, copia o reutilización del catálogo.** No es un análisis jurídico; ante un pedido de la tienda se aplica el interruptor.

## Límites y compromisos

Los mismos que [EcMusika](ecmusika.md): User-Agent identificado, 1 s entre páginas, `Retry-After`, una corrida cada 6 h como máximo, solo datos comerciales públicos y la imagen enlazada, sin evadir protecciones.

## Interruptor

`enabled=False` en `IMPORTMUSIC` (`app/sources.py`) o `UPDATE stores SET is_active = false WHERE slug = 'importmusic-ec'`.
