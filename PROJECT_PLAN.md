# GearWatch EC — Project Plan

## 1. Descripción del proyecto

GearWatch EC es una plataforma de monitoreo, comparación y seguimiento de precios de instrumentos musicales, accesorios y equipos de audio comercializados en Ecuador.

El proyecto nace de la dificultad de comparar precios entre diferentes tiendas musicales, identificar descuentos reales y conocer cuándo es conveniente adquirir un producto.

La plataforma recopilará información automáticamente mediante técnicas de web scraping y consumo de APIs, almacenará los datos obtenidos y permitirá consultar la evolución histórica de los precios.

Inicialmente, el proyecto estará enfocado en pedales y pedaleras de guitarra. Posteriormente, se ampliará a guitarras, amplificadores, bajos, interfaces de audio y otros equipos musicales.

## 2. Objetivos

### Objetivo funcional

Construir una plataforma que permita a los usuarios:

- Buscar instrumentos y equipos musicales.
- Comparar precios entre diferentes tiendas ecuatorianas.
- Consultar el historial de precios de un producto.
- Identificar descuentos reales.
- Monitorear la disponibilidad de productos.
- Recibir alertas cuando un producto alcance un precio determinado.
- Acceder directamente a la tienda original.

### Objetivo técnico y educativo

Este proyecto es un proyecto personal de aprendizaje y portafolio profesional.

Se busca desarrollar conocimientos prácticos en:

- Web scraping y web crawling.
- Consumo de APIs externas.
- Procesamiento y normalización de datos.
- Arquitectura de software.
- Diseño de bases de datos.
- Desarrollo de APIs REST.
- Automatización de procesos.
- Programación asíncrona.
- Testing.
- Docker y despliegue.
- Observabilidad y manejo de errores.

No se busca únicamente obtener un producto funcional, sino comprender las decisiones técnicas detrás de su implementación.

## 3. Stack tecnológico

| Componente | Tecnología |
|---|---|
| Lenguaje principal | Python |
| Scraping inicial | Requests + BeautifulSoup4 |
| Crawling avanzado | Scrapy |
| Contenido dinámico | Playwright |
| Backend | FastAPI |
| Validación | Pydantic |
| Base de datos | PostgreSQL |
| ORM | SQLAlchemy |
| Migraciones | Alembic |
| Frontend | React + TypeScript |
| Build tool | Vite |
| Gráficos | Recharts |
| Testing | Pytest |
| Contenedores | Docker |
| CI/CD | GitHub Actions |
| Control de versiones | Git |

Las tecnologías deben incorporarse progresivamente. No se deben instalar ni implementar todas desde el inicio.

> Nota (v0.1): la fuente inicial se consume mediante la API oficial de WooCommerce (Store API) en lugar de parsear HTML. Ver `docs/plans/v0.1.md`.

## 4. Arquitectura propuesta

El sistema tendrá una arquitectura de monolito modular, separando responsabilidades para permitir su evolución futura.

Flujo general:

1. Un proceso programado inicia la recolección de información.
2. Los conectores consultan las tiendas o APIs disponibles.
3. Los datos obtenidos son extraídos y validados.
4. Los productos y precios son normalizados.
5. Se identifican productos existentes y nuevas ofertas.
6. La información se almacena en PostgreSQL.
7. Se registran los cambios de precios.
8. FastAPI expone la información mediante endpoints REST.
9. El frontend consume la API y presenta los resultados.
10. El sistema de alertas notifica cambios relevantes.

Cada fuente de información debe tener su propio adaptador, evitando que la lógica específica de una tienda afecte al resto del sistema.

## 5. Estructura propuesta del repositorio

```text
GearWatch/
├── app/
│   ├── sources/
│   │   ├── base.py
│   │   ├── import_music.py
│   │   ├── sytec.py
│   │   └── mercadolibre.py
│   ├── models/
│   ├── schemas/
│   ├── services/
│   ├── repositories/
│   ├── normalization/
│   ├── database/
│   ├── api/
│   ├── jobs/
│   ├── config.py
│   └── main.py
├── frontend/
├── tests/
│   ├── unit/
│   ├── integration/
│   └── fixtures/
├── scripts/
├── docs/
│   ├── adr/
│   └── architecture/
├── data/
├── .github/
│   └── workflows/
├── .env.example
├── .gitignore
├── requirements.txt
├── docker-compose.yml
├── Dockerfile
├── PROJECT_PLAN.md
└── README.md
```

Esta estructura representa el estado objetivo del proyecto. No es necesario crear todos los directorios durante la primera versión.

## 6. Modelo de datos

### Store

Representa una tienda o fuente de información.

- id
- name
- website_url
- is_active
- created_at

### Product

Representa un producto independiente de la tienda que lo comercializa.

- id
- name
- brand
- model
- category
- description
- image_url
- created_at

### Offer

Representa una publicación comercial de un producto en una tienda determinada.

- id
- product_id
- store_id
- external_id
- original_name
- current_price
- currency
- product_url
- availability
- last_checked_at

### PriceHistory

Representa el precio observado de una oferta en un momento determinado.

- id
- offer_id
- price
- recorded_at

### PriceAlert

Representa una alerta configurada por un usuario.

- id
- user_id
- product_id
- target_price
- is_active
- created_at

Es importante diferenciar Product de Offer. Un mismo pedal puede estar disponible en tres tiendas distintas, por lo que debe existir un producto y tres ofertas, no tres productos independientes.

## 7. Roadmap de desarrollo

### v0.1 — Proof of Concept

Objetivo: comprobar que es posible extraer información comercial de una fuente real.

Alcance:

- Una sola tienda o fuente.
- Una sola categoría: pedales de guitarra.
- Extracción de nombre, precio y URL.
- Uso de Requests y BeautifulSoup cuando la fuente lo permita.
- Exportación de resultados a JSON.
- Manejo básico de errores HTTP.
- Validación de datos extraídos.

No implementar todavía PostgreSQL, FastAPI, React ni Scrapy.

Criterio de aceptación: ejecutar un script que obtenga productos reales y genere un archivo JSON con información estructurada.

### v0.2 — Crawling y robustez

- Soporte para paginación.
- Timeouts.
- Reintentos controlados.
- Logging.
- Rate limiting.
- Manejo de productos incompletos.
- Pruebas utilizando archivos HTML locales.
- Evaluación de Scrapy.

### v0.3 — Persistencia

- Integración con PostgreSQL.
- Modelos SQLAlchemy.
- Migraciones con Alembic.
- Implementación de Store, Product y Offer.
- Prevención de registros duplicados.
- Operaciones idempotentes.

Ejecutar dos veces el mismo proceso no debe generar productos duplicados.

### v0.4 — Backend REST

Implementar FastAPI y los siguientes endpoints iniciales:

```http
GET /health
GET /products
GET /products/{id}
GET /products/{id}/offers
GET /stores
GET /offers
```

Incorporar búsqueda, filtros, paginación y documentación OpenAPI.

### v0.5 — Multi-store

- Incorporar múltiples fuentes de información.
- Crear una interfaz común para los conectores.
- Normalizar nombres, marcas y modelos.
- Identificar productos equivalentes entre tiendas.
- Comparar precios.
- Registrar fallos de cada fuente de forma independiente.

### v0.6 — Historial y automatización

- Implementar PriceHistory.
- Ejecutar scrapers periódicamente.
- Detectar cambios de precio.
- Registrar disponibilidad.
- Calcular precios mínimos y máximos históricos.
- Controlar ejecuciones concurrentes.
- Evitar duplicación de registros históricos.

### v0.7 — Frontend

Desarrollar una interfaz utilizando React, TypeScript y Vite.

Pantallas principales:

- Catálogo de productos.
- Buscador.
- Filtros por categoría, marca y precio.
- Detalle de producto.
- Comparador de tiendas.
- Gráfico histórico de precios.
- Productos con mayores descuentos.

### v0.8 — Alertas

- Registro de usuarios.
- Autenticación.
- Lista de productos favoritos.
- Configuración de precios objetivo.
- Notificaciones por correo electrónico.
- Prevención de notificaciones duplicadas.

### v0.9 — Production Readiness

- Dockerización.
- CI/CD mediante GitHub Actions.
- Testing de integración.
- Gestión de secretos.
- Health checks.
- Logging estructurado.
- Monitoreo de errores.
- Documentación técnica.

### v1.0 — Release

Publicación de una plataforma funcional capaz de monitorear múltiples tiendas, comparar precios, mostrar históricos y generar alertas automáticas.

## 8. Principales desafíos técnicos

### Product Matching

Diferentes tiendas pueden publicar el mismo producto con nombres distintos.

Ejemplo:

- BOSS DS-1 Distortion
- Pedal Boss DS1
- Boss DS-1 Pedal de Distorsión

El sistema debe reconocer que estas publicaciones corresponden al mismo producto.

Inicialmente, utilizar normalización de texto, marca y modelo. Posteriormente, evaluar algoritmos de similitud de cadenas, fuzzy matching o embeddings si existe una necesidad real.

### Idempotencia

Los procesos de scraping deben poder ejecutarse repetidamente sin generar inconsistencias ni duplicados.

### Resiliencia

Si una tienda deja de responder, cambia su HTML o devuelve un error, las demás fuentes deben continuar funcionando.

### Calidad de datos

Se deben considerar:

- Precios con diferentes formatos.
- Productos sin precio.
- Productos agotados.
- Nombres inconsistentes.
- Descuentos incorrectos.
- Publicaciones eliminadas.
- Datos incompletos.

### Concurrencia

En versiones posteriores, será necesario ejecutar múltiples conectores simultáneamente, controlando la carga sobre las fuentes y evitando conflictos al escribir en la base de datos.

## 9. Restricciones de scraping

- Respetar los términos de servicio de las fuentes.
- Revisar robots.txt y las restricciones aplicables.
- Evitar solicitudes excesivas.
- Priorizar APIs oficiales cuando estén disponibles.
- No evadir CAPTCHA ni mecanismos de protección anti-bot.
- No recopilar información personal innecesaria.
- Mantener desacoplada la implementación de cada fuente.

## 10. Contexto del desarrollo anterior

El proyecto fue iniciado anteriormente utilizando Python y un entorno virtual.

Se intentó utilizar Sytec Ecuador como primera fuente de información para la categoría de pedales de guitarra.

Durante las pruebas:

- Se presentaron redirecciones inesperadas.
- Algunas solicitudes HTTP devolvieron el código 429.
- Al modificar el User-Agent se obtuvo una respuesta 200, pero el contenido correspondía a una pantalla de protección anti-bot y no al catálogo real.

Por este motivo, se decidió no continuar intentando evadir dicha protección.

También se consideraron Import Music Ecuador y Mercado Libre Ecuador como posibles fuentes alternativas.

Antes de seleccionar una fuente, se debe comprobar que actualmente permite obtener los datos requeridos mediante mecanismos autorizados.

El estado real del código existente debe determinarse inspeccionando el repositorio.

## 11. Principios de desarrollo

- KISS.
- YAGNI.
- DRY cuando exista duplicación real.
- Separación de responsabilidades.
- Bajo acoplamiento.
- Desarrollo incremental.
- Testing de funcionalidades críticas.
- Documentación de decisiones arquitectónicas mediante ADR.
- Commits pequeños y descriptivos.

Evitar implementar microservicios, Kubernetes, Redis, Kafka u otras tecnologías complejas sin una necesidad técnica demostrable.

El proyecto debe evolucionar según sus requerimientos reales.

## 12. Flujo de trabajo

- El trabajo se realiza en ramas de feature y se integra a `main` cuando está revisado.
- Commits pequeños y descriptivos, sin atribuciones de herramientas de IA como coautoras.
