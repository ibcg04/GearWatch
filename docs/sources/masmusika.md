# Fuente: Mas Musika

Registro de autorización y límites de uso (v1.3, mismo proceso que v1.2 D15).

| Campo | Valor |
|---|---|
| Sitio | https://masmusika.com |
| Acceso | WooCommerce Store API pública: `/wp-json/wc/store/v1/products?category=<ids>&per_page=100` |
| Categorías | guitarras 293 y subcategorías; amplificadores de guitarra y gabinetes; efectos y pedales-y-efectos; cables-para-instrumento; correas; bolsos y estuches (ids en `app/sources.py`) |
| Fecha de revisión | 2026-12-02 (términos revisados **antes** de consultar el catálogo) |
| **Decisión** | **`enabled=True`** |

## `robots.txt` (2026-12-02)

`User-agent: *` restringe `/wp-admin/`, `/wp-json/oembed/`, `/?p=` y parámetros `yith_wcan`, `filter_`, `query_type_` y `add-to-cart`. **No restringe `/wp-json/wc/store/`**; GearWatch no usa ninguno de los parámetros restringidos (solo `category`, `per_page` y `page`).

## Términos y condiciones (https://masmusika.com/terminos-y-condiciones/, 2026-12-02)

Se leyó el documento completo (≈ 3 300 palabras) y la política de privacidad (≈ 2 600 palabras). Tratan de registro, compras, pagos, envíos, garantías y datos personales. **No contienen cláusulas sobre acceso automatizado, extracción, copia ni republicación del catálogo**; la única prohibición es sobre ceder la clave o cuenta de usuario. No es un análisis jurídico; ante un pedido de la tienda se aplica el interruptor.

## Límites y compromisos

Los mismos que [EcMusika](ecmusika.md): User-Agent identificado, 1 s entre páginas, `Retry-After`, una corrida cada 6 h como máximo, solo datos comerciales públicos y la imagen enlazada (no copiada), sin evadir protecciones.

## Interruptor

`enabled=False` en `MASMUSIKA` (`app/sources.py`) o `UPDATE stores SET is_active = false WHERE slug = 'masmusika-ec'`.
