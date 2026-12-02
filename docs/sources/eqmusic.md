# Fuente: EQMusic

Registro de autorización y límites de uso (v1.3, mismo proceso que v1.2 D15).

| Campo | Valor |
|---|---|
| Sitio | https://eqmusic.net (tienda física en Guayaquil) |
| Acceso | WooCommerce Store API pública: `/wp-json/wc/store/v1/products?category=<ids>&per_page=100` |
| Categorías | guitarras 73 y subcategorías, amplificadores 174, pedales 2173, accesorios para guitarras 82 |
| Fecha de revisión | 2026-12-02 (términos revisados **antes** de consultar el catálogo) |
| **Decisión** | **`enabled=True`** |

## `robots.txt` (2026-12-02)

Solo restringe `wp-admin`, logs y `?add-to-cart=`. **No restringe `/wp-json/`.**

## Términos y condiciones (https://eqmusic.net/terminos-y-condiciones/, 2026-12-02)

Se leyó el documento completo (≈ 1 500 palabras) y la política de privacidad (≈ 760 palabras). Cláusulas relacionadas, literales:

> USO NO AUTORIZADO: En caso de que aplique (para venta de software, templetes, u otro producto de diseño y programación) usted no puede colocar uno de nuestros productos, modificado o sin modificar, en un CD, sitio web o ningún otro medio y ofrecerlos para la redistribución o la reventa de ningún tipo.

> PROPIEDAD: Usted no puede declarar propiedad intelectual o exclusiva a ninguno de nuestros productos … Todos los productos son propiedad de los proveedores del contenido.

Lectura: la restricción de redistribución se limita explícitamente a productos de software, plantillas y diseño que la tienda venda; no trata del catálogo, sus precios ni el acceso automatizado. GearWatch no redistribuye ni revende productos: enlaza a la ficha de la tienda. No es un análisis jurídico; ante un pedido de la tienda se aplica el interruptor.

## Límites y compromisos

Los mismos que [EcMusika](ecmusika.md).

## Interruptor

`enabled=False` en `EQMUSIC` (`app/sources.py`) o `UPDATE stores SET is_active = false WHERE slug = 'eqmusic-ec'`.

## Contacto

`info@eqmusic.net` (según su política de privacidad).
