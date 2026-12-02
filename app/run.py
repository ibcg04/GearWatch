"""Ejecuta las fuentes una vez, aisladas entre sí y con registro de cada corrida (v0.5, D10).

Uso: python -m app.run [--source slug ...] [--every MINUTOS]

Ciclo de cada fuente, sin mantener el lock global salvo dentro de `ingest()`:
  1. se inserta `source_runs` en estado `running` y se hace commit (transacción propia);
  2. se descarga, valida e ingiere (la ingesta es una única transacción);
  3. otra transacción independiente deja la fila en `ok` o `error`.
v0.6: lock de sesión por fuente (D8, D16), cierre de corridas abandonadas (D9).
"""
from __future__ import annotations

import argparse
import logging
import re
import sys
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timezone

from sqlalchemy import select, text, update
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

    products, discarded, received, expected, out_of_catalog = scraper.fetch_catalog(source)
    if not products:
        raise ValueError("ningún producto válido")
    from pathlib import Path

    from app.config import get_setting

    export_dir = get_setting("EXPORT_DIR")  # v1.7: /tmp en Vercel
    extra = {"output_dir": Path(export_dir)} if export_dir else {}
    path = scraper.export_json(products, discarded, received, expected, source=source,
                               out_of_catalog=out_of_catalog, **extra)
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


ABANDONED_AFTER = "1 hour"
_LOCK_KEY_SQL = "hashtextextended('gearwatch:source:' || :slug, 0)"


def _close_abandoned(engine: Engine, store_id: int) -> int:
    """D9: con el lock de la fuente tomado, ninguna corrida `running` vieja sigue viva."""
    with engine.begin() as conn:
        return conn.execute(text(
            "UPDATE source_runs SET status = 'error', error_type = 'Abandoned', "
            "error_message = 'corrida abandonada', finished_at = now() "
            f"WHERE store_id = :s AND status = 'running' "
            f"AND started_at < now() - interval '{ABANDONED_AFTER}'"), {"s": store_id}).rowcount


def run_source(
    engine: Engine,
    source: SourceConfig,
    collector: Callable[[SourceConfig], Export] = collect,
) -> SourceResult:
    if not source.enabled:
        return SourceResult(source.slug, "skipped", "fuente desactivada")
    try:
        lock_conn = engine.connect()
    except Exception as exc:
        message = sanitize_error(f"{type(exc).__name__}: {exc}")
        logger.error("%s: no se pudo registrar la ejecución: %s", source.slug, message)
        return SourceResult(source.slug, "error", f"registro: {message}")
    try:
        # D8/D16: lock de sesión en una conexión dedicada, retenida durante toda la corrida.
        got = lock_conn.execute(
            text(f"SELECT pg_try_advisory_lock({_LOCK_KEY_SQL})"), {"slug": source.slug}
        ).scalar()
        lock_conn.commit()
        if not got:
            return SourceResult(source.slug, "skipped", "otra corrida en curso")
        try:
            return _run_locked(engine, source, collector)
        finally:
            try:
                lock_conn.execute(
                    text(f"SELECT pg_advisory_unlock({_LOCK_KEY_SQL})"), {"slug": source.slug}
                )
                lock_conn.commit()
            except Exception:
                # Sin poder soltarlo, se descarta la conexión: PostgreSQL libera el lock al cerrarla.
                lock_conn.invalidate()
    finally:
        lock_conn.close()


def _run_locked(
    engine: Engine, source: SourceConfig, collector: Callable[[SourceConfig], Export]
) -> SourceResult:
    try:
        store_id, is_active = _ensure_store(engine, source)
        if not is_active:
            return SourceResult(source.slug, "skipped", "tienda inactiva")
        if closed := _close_abandoned(engine, store_id):
            logger.warning("%s: %d corrida(s) abandonada(s) cerradas", source.slug, closed)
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
                        delisted=report.delisted if report else None,
                        delist_skipped_reason=report.delist_skipped_reason if report else None,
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


MIN_EVERY_MINUTES = 60


def _print_results(results: list[SourceResult]) -> bool:
    for r in results:
        extra = f" {r.report}" if r.report else (f" {r.detail}" if r.detail else "")
        print(f"{r.slug}: {r.status}{extra}", flush=True)
    return all(r.status in ("ok", "skipped") for r in results)


def loop(
    engine: Engine,
    sources: list[SourceConfig],
    every_minutes: int,
    *,
    iterations: int | None = None,
    clock: Callable[[], float] = time.monotonic,
    sleep: Callable[[float], None] = time.sleep,
    collector: Callable[[SourceConfig], Export] = collect,
    after: Callable[[], None] | None = None,
) -> None:
    """D10: el intervalo cuenta desde el inicio de cada corrida; un fallo no detiene el bucle."""
    if every_minutes < MIN_EVERY_MINUTES:
        raise ValueError(f"el intervalo mínimo es {MIN_EVERY_MINUTES} minutos")
    period = every_minutes * 60
    done = 0
    while iterations is None or done < iterations:
        started = clock()
        try:
            _print_results(run_all(engine, sources, collector))
            if after is not None:
                after()  # v0.8 D10: alertas tras cada iteración
        except Exception as exc:  # run_all ya aísla fuentes; esto es una red de seguridad
            logger.error("iteración fallida: %s", sanitize_error(f"{type(exc).__name__}: {exc}"))
        done += 1
        if iterations is not None and done >= iterations:
            break
        sleep(max(0.0, period - (clock() - started)))


def main(argv: list[str] | None = None) -> int:
    from app.logging_setup import setup_cli_logging

    setup_cli_logging()
    parser = argparse.ArgumentParser(description="Ejecuta las fuentes configuradas.")
    parser.add_argument("--source", action="append", choices=sorted(SOURCES),
                        help="fuente a ejecutar (repetible); por defecto, todas")
    parser.add_argument("--every", type=int, metavar="MINUTOS",
                        help=f"repite cada MINUTOS (mínimo {MIN_EVERY_MINUTES}) hasta Ctrl+C")
    parser.add_argument("--no-alerts", action="store_true",
                        help="no evaluar ni enviar alertas al terminar")
    args = parser.parse_args(sys.argv[1:] if argv is None else argv)
    if args.every is not None and args.every < MIN_EVERY_MINUTES:
        parser.error(f"--every debe ser >= {MIN_EVERY_MINUTES}")
    sources = [get_source(s) for s in args.source] if args.source else list(SOURCES.values())

    from app.config import ConfigError
    from app.db import make_engine

    try:
        engine = make_engine()
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    def alerts() -> None:
        from app.alerts import run_alerts

        ev, dl = run_alerts(engine)
        print(f"alertas: triggered={ev.triggered} sent={dl.sent} retried={dl.retried} "
              f"failed={dl.failed}", flush=True)

    after = None if args.no_alerts else alerts
    try:
        if args.every is not None:
            try:
                loop(engine, sources, args.every, after=after)
            except KeyboardInterrupt:
                print("Detenido.")
            return 0
        ok = _print_results(run_all(engine, sources))
        if after is not None:
            after()
        return 0 if ok else 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    sys.exit(main())
