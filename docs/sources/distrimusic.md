# Fuente: Distrimusic

Registro de revisión (v1.2, D2, D15).

| Campo | Valor |
|---|---|
| Sitio | https://distrimusicstore.com |
| Acceso técnico | WooCommerce Store API pública (responde 200 sin autenticación) |
| Fecha de revisión | 2026-12-02 |
| **Decisión** | **`enabled=False`: los términos prohíben copiar, republicar o redistribuir su material** |

## `robots.txt` (2026-12-02)

No restringe `/wp-json/` (solo `wp-admin`, logs y `?add-to-cart=`). El permiso técnico no basta: mandan los términos.

## Términos y condiciones (https://distrimusicstore.com/terminos-y-condiciones/, 2026-12-02)

Se leyó el documento completo (≈ 1 500 palabras). Cláusula aplicable, literal:

> Licencia: A menos que se indique lo contrario, Distrimusic y/o sus licenciantes poseen los derechos de propiedad intelectual de todo el material en Distrimusic. Todos los derechos de propiedad intelectual son reservados. … No debes: Copiar o volver a publicar material de Distrimusic; Vender, alquilar o sublicenciar material de Distrimusic; Reproducir, duplicar o copiar material de Distrimusic; Redistribuir contenido de Distrimusic.

GearWatch mostraría nombres, precios e imágenes de sus productos, lo que es volver a publicar su material.

## Consecuencia

`enabled=False` en `app/sources.py`. Solo se activará con autorización **escrita** de la tienda (que se adjuntará a esta ficha).

Nota de transparencia: durante la investigación de v1.2 (2026-12-02) se hizo **una** lectura del catálogo por la API (4 páginas) para medir el clasificador, antes de leer estos términos. Esos datos no se ingirieron en la base ni se publican.
