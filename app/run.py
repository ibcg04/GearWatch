"""Ejecuta las fuentes una vez, aisladas entre sí y con registro de cada corrida (v0.5, D10).

Uso: python -m app.run [--source slug ...]

Ciclo de cada fuente, sin mantener el lock global salvo dentro de `ingest()`:
  1. se inserta `source_runs` en estado `running` y se hace commit (transacción propia);
  2. se descarga, valida e ingiere (la ingesta es una única transacción);
  3. otra transacción independiente deja la fila en `ok` o `error`.
Programar ejecuciones periódicas y evitar corridas concurrentes es de v0.6.
"""
from __future__ import annotations

import argparse
import logging
import re
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.ingest import Export, IngestReport, ingest, load_export
from app.models import SourceRun, Store
from app.sources import SOURCES, SourceConfig, get_source

logger = logging.getLogger("gearwatch.run")

MAX_ERROR_LEN = 300
_USERINFO_RE = re.compile(r"(?<=//)[^/\s@]+@")
_QUERY_RE = re.compile(r"\?[^\s'\"]*")


@dataclass
class SourceResult:
    slug: str
    status: str  # ok | error | skipped
    detail: str = ""
    report: IngestReport | None = None


def sanitize_error(message: str) -> str:
    """Quita credenciales y cadenas de consulta de las URLs y trunca el texto."""
    cleaned = _USERINFO_RE.sub("", message)
    cleaned = _QUERY_RE.sub("", cleaned)
    cleaned = " ".join(cleaned.split())
    return cleaned[:MAX_ERROR_LEN]


def collect(source: SourceConfig) -> Export:
    """Descarga la fuente, deja el JSON auditable en data/ y lo vuelve a leer."""
    import scraper

    products, discarded, received, expected = scraper.fetch_catalog(source)
    if not products:
        raise ValueError("ningún producto válido")
    path = scraper.export_json(products, discarded, received, expected, source=source)
    return load_export(path)


def _ensure_store(engine: Engine, source: SourceConfig) -> tuple[int, bool]:
    """Devuelve (id, is_active) de la tienda, creándola si no existe."""
    with Session(engine) as session, session.begin():
        session.execute(
            pg_insert(Store)
            .values(slug=source.slug, name=source.name, website_url=source.website_url)
            .on_conflict_do_nothing(index_elements=["slug"])
        )
        row = session.execute(
            select(Store.id, Store.is_active).where(Store.slug == source.slug)
        ).one()
        return row.id, row.is_active


def run_source(
    engine: Engine,
    source: SourceConfig,
    collector: Callable[[SourceConfig], Export] = collect,
) -> SourceResult:
    if not source.enabled:
        return SourceResult(source.slug, "skipped", "fuente desactivada")
    try:
        store_id, is_active = _ensure_store(engine, source)
        if not is_active:
            return SourceResult(source.slug, "skipped", "tienda inactiva")
        with Session(engine) as session, session.begin():
            run = SourceRun(
                store_id=store_id, started_at=datetime.now(timezone.utc), status="running"
            )
            session.add(run)
            session.flush()
            run_id = run.id
    except Exception as exc:  # no se pudo ni registrar el inicio
        message = sanitize_error(f"{type(exc).__name__}: {exc}")
        logger.error("%s: no se pudo registrar la ejecución: %s", source.slug, message)
        return SourceResult(source.slug, "error", f"registro: {message}")

    status, error_type, error_message = "error", "Unknown", None
    report: IngestReport | None = None
    received: int | None = None
    try:
        export = collector(source)
        received = len(export.offers)
        report = ingest(engine, export, source)
        status, error_type = "ok", None
    except Exception as exc:
        error_type = type(exc).__name__
        error_message = sanitize_error(str(exc))
        logger.error("%s: falló (%s): %s", source.slug, error_type, error_message)
    finally:
        try:
            with Session(engine) as session, session.begin():
                session.execute(
                    update(SourceRun)
                    .where(SourceRun.id == run_id)
                    .values(
                        finished_at=datetime.now(timezone.utc),
                        status=status,
                        error_type=error_type,
                        error_message=error_message,
                        received=received,
                        created=report.created if report else None,
                        updated=report.updated if report else None,
                        price_changes=report.price_changes if report else None,
                        availability_changes=report.availability_changes if report else None,
                    )
                )
        except Exception as exc:
            logger.error("%s: no se pudo cerrar el registro: %s", source.slug,
                         sanitize_error(f"{type(exc).__name__}: {exc}"))
            status, error_message = "error", "no se pudo cerrar el registro de la ejecución"
    return SourceResult(source.slug, status, error_message or "", report)


def run_all(
    engine: Engine,
    sources: list[SourceConfig],
    collector: Callable[[SourceConfig], Export] = collect,
) -> list[SourceResult]:
    """El fallo de una fuente no detiene a las demás."""
    return [run_source(engine, s, collector) for s in sources]


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Ejecuta las fuentes configuradas una vez.")
    parser.add_argument("--source", action="append", choices=sorted(SOURCES),
                        help="fuente a ejecutar (repetible); por defecto, todas")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    sources = [get_source(s) for s in args.source] if args.source else list(SOURCES.values())

    from app.config import ConfigError
    from app.db import make_engine

    try:
        engine = make_engine()
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    try:
        results = run_all(engine, sources)
    finally:
        engine.dispose()
    for r in results:
        extra = f" {r.report}" if r.report else (f" {r.detail}" if r.detail else "")
        print(f"{r.slug}: {r.status}{extra}")
    return 0 if all(r.status in ("ok", "skipped") for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
