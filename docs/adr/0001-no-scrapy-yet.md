# ADR 0001 — No adoptar Scrapy todavía

- Estado: aceptado
- Fecha: 2026-12-01
- Versión: v0.2

## Contexto

El roadmap de v0.2 pide evaluar Scrapy. Hoy hay una sola fuente (Import Music), consumida mediante la WooCommerce Store API. La categoría de pedales tiene unos 24 productos, que caben en una página de `per_page=100`.

Scrapy ofrece un scheduler concurrente, AutoThrottle, middlewares de reintento, pipelines y exportadores. Está pensado para rastrear muchas páginas HTML y seguir enlaces.

## Decisión

No se adopta Scrapy en v0.2. El scraper sigue siendo un módulo con `requests` que hace lo siguiente:

- pagina según `X-WP-TotalPages`;
- reintenta solo los errores transitorios, con backoff y `Retry-After`;
- espera 1 s entre páginas;
- valida con dataclasses y exporta JSON de forma atómica.

## Motivos

- **No hay crawling.** La fuente es una API JSON paginada. No hay enlaces que seguir ni HTML que parsear.
- **El volumen es mínimo.** Son unas pocas peticiones por ejecución, así que la concurrencia de Scrapy no aporta nada y obligaría a limitarla para respetar a la tienda.
- **Costo de aprendizaje y de estructura.** Scrapy impone un proyecto con spiders, settings, pipelines y su propio ciclo de vida basado en Twisted. Para el tamaño actual eso es más código, no menos (YAGNI).
- **Las pruebas actuales son simples.** Con `monkeypatch` sobre `requests.get` se cubre todo sin red. Con Scrapy habría que simular sus `Response` y su motor.

## Cuándo reconsiderarlo

- Una fuente sin API que obligue a rastrear HTML con enlaces, paginación por enlaces o muchas páginas de detalle.
- Varias tiendas en paralelo con límites de ritmo por dominio (AutoThrottle). Esto se evaluará en v0.5 o v0.6.
- Si el volumen de peticiones por ejecución pasa de unos pocos cientos.

## Consecuencias

- La paginación, los reintentos y el ritmo se mantienen a mano en `scraper.py`. Las pruebas de red los cubren.
- Al llegar la segunda tienda (v0.5), la interfaz común de conectores debe permitir que un conector use Scrapy si su fuente lo justifica, sin obligar a los demás.
