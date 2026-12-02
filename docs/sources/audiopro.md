# Fuente: AudioPro Music

Registro de revisión (v1.2, D2, D15).

| Campo | Valor |
|---|---|
| Sitio | https://audiopromusic.com |
| Acceso técnico | WooCommerce Store API pública (responde 200 sin autenticación) |
| Fecha de revisión | 2026-12-02 |
| **Decisión** | **`enabled=False`: los términos prohíben el acceso automatizado no autorizado y la reproducción del contenido** |

## `robots.txt` (2026-12-02)

No restringe `/wp-json/` (solo `wp-admin`, logs y `?add-to-cart=`). El permiso técnico no basta: mandan los términos.

## Términos y condiciones (https://audiopromusic.com/terminos-y-condiciones/, 2026-12-02)

Se leyó el documento completo (≈ 2 800 palabras). Cláusulas aplicables, literales:

> 5.2 … Asimismo, el uso de cualquier método o sistema, de computación o no, por parte del Usuario y/o terceros en favor de éste a los fines de la utilización de los Servicios, que no estén expresamente autorizados por la Empresa en éstos Términos y Condiciones y/o por otro medio expreso, queda prohibido …

> Queda prohibido: Reproducir, duplicar, copiar, vender, revender o explotar, total o parcialmente el Servicio, Productos y/o su contenido sin el consentimiento expreso y por escrito de la Empresa.

> 7.2 El contenido del Sitio, así como la marca … la base de datos y los diseños en general son propiedad de la Empresa …
> 7.3 La reproducción total o parcial sin autorización de la Empresa y/o el uso indebido de los contenidos presentes está totalmente prohibida.

## Consecuencia

La fuente queda registrada en `app/sources.py` con `enabled=False`; `app.run` y `scraper.py` la omiten. Solo se activará con autorización **escrita** de la tienda (que se adjuntará a esta ficha).

Nota de transparencia: durante la investigación de v1.2 (2026-12-02) se hizo **una** lectura del catálogo por la API (3 páginas) para medir el clasificador, antes de leer estos términos. Esos datos no se ingirieron en la base ni se publican.
