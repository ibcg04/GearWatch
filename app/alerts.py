"""Alertas de precio objetivo (v0.8, D7-D10, D13, D14, D19, D21).

Uso: python -m app.alerts

1. `evaluate`: en una transacción con el lock global de ingesta y los watches bloqueados,
   decide qué alertas disparan y deja filas `pending` en `notifications`.
2. `deliver`: reclama filas con SKIP LOCKED, envía fuera de la transacción y marca el resultado.
La entrega es al menos una vez (D21).
"""
from __future__ import annotations

import logging
import os
import smtplib
import sys
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Protocol

from sqlalchemy import and_, null, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.ingest import ADVISORY_LOCK_KEY
from app.models import Notification, Offer, Product, Store, User, Watch
from app.run import sanitize_error

logger = logging.getLogger("gearwatch.alerts")

MAX_ATTEMPTS = 5
CLAIM_BATCH = 50
STALE_CLAIM = "15 minutes"


@dataclass
class EvalReport:
    triggered: int = 0
    rearmed: int = 0


@dataclass
class DeliveryReport:
    sent: int = 0
    retried: int = 0
    failed: int = 0
    recovered: int = 0


@dataclass(frozen=True)
class Mail:
    to: str
    subject: str
    body: str


class Mailer(Protocol):
    def send(self, mail: Mail) -> None: ...


class ConsoleMailer:
    """D9: predeterminado sin SMTP; solo registra."""

    def __init__(self) -> None:
        self.outbox: list[Mail] = []

    def send(self, mail: Mail) -> None:
        self.outbox.append(mail)
        logger.info("Correo a %s: %s", mail.to, mail.subject)


class SmtpMailer:
    def __init__(self, host: str, port: int, user: str | None, password: str | None, sender: str):
        self.host, self.port, self.user, self.password, self.sender = host, port, user, password, sender

    def send(self, mail: Mail) -> None:
        msg = EmailMessage()
        msg["From"], msg["To"], msg["Subject"] = self.sender, mail.to, mail.subject
        msg.set_content(mail.body)
        with smtplib.SMTP(self.host, self.port, timeout=20) as smtp:
            smtp.starttls()
            if self.user:
                smtp.login(self.user, self.password or "")
            smtp.send_message(msg)


def mailer_from_env() -> Mailer:
    host = os.environ.get("SMTP_HOST")
    if not host:
        return ConsoleMailer()
    return SmtpMailer(
        host, int(os.environ.get("SMTP_PORT", "587")), os.environ.get("SMTP_USER"),
        os.environ.get("SMTP_PASSWORD"), os.environ.get("MAIL_FROM", "gearwatch@localhost"),
    )


def _best_in_stock(session: Session, product_id: int, currency: str) -> Offer | None:
    return session.execute(
        select(Offer).where(Offer.product_id == product_id, Offer.currency == currency,
                            Offer.in_stock.is_(True), Offer.is_listed.is_(True))
        .order_by(Offer.current_price.asc(), Offer.id.asc()).limit(1)
    ).scalar_one_or_none()


def evaluate(engine: Engine) -> EvalReport:
    """D7: dispara si precio ≤ objetivo y (sin aviso previo o más bajo que el último)."""
    report = EvalReport()
    with Session(engine) as session, session.begin():
        session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": ADVISORY_LOCK_KEY})
        watches = session.execute(
            select(Watch).join(User, User.id == Watch.user_id)
            .where(Watch.target_price.isnot(None), User.email_verified_at.isnot(None))  # v1.0 D5
            .order_by(Watch.id).with_for_update(of=Watch)
        ).scalars().all()
        for w in watches:
            best = _best_in_stock(session, w.product_id, w.currency)
            if best is None or best.current_price > w.target_price:
                if w.notified_price is not None:
                    w.notified_price = w.notified_at = None
                    w.alert_cycle += 1
                    report.rearmed += 1
                continue
            if w.notified_price is not None and best.current_price >= w.notified_price:
                continue
            inserted = session.execute(
                pg_insert(Notification).values(
                    watch_id=w.id, user_id=w.user_id, offer_id=best.id, alert_cycle=w.alert_cycle,
                    price=best.current_price, currency=best.currency,
                ).on_conflict_do_nothing(constraint="uq_notifications_cycle_price")
                .returning(Notification.id)
            ).scalar() is not None
            w.notified_price = best.current_price
            w.notified_at = text("now()")
            report.triggered += inserted
    return report


def _compose(session: Session, n: Notification) -> Mail:
    if n.kind == "verify":
        return _compose_verify(session, n)
    return _compose_alert(session, n)


def _compose_verify(session: Session, n: Notification) -> Mail:
    """v1.0 D4/D6: el token en claro solo vive en `payload` hasta el envío."""
    from app.config import get_setting

    email = session.execute(select(User.email).where(User.id == n.user_id)).scalar_one()
    base = (get_setting("PUBLIC_BASE_URL") or "http://127.0.0.1:8080").rstrip("/")
    token = (n.payload or {}).get("token", "")
    body = (
        "Confirma tu correo para recibir alertas de precio de RiffScout:\n\n"
        f"{base}/verify?token={token}\n\n"
        "El enlace caduca en 48 horas. Si no creaste una cuenta, ignora este mensaje."
    )
    return Mail(to=email, subject="Confirma tu correo en RiffScout", body=body)


def _compose_alert(session: Session, n: Notification) -> Mail:
    email, product, target, store, url = session.execute(
        select(User.email, Product.name, Watch.target_price, Store.name, Offer.product_url)
        .join(Watch, Watch.user_id == User.id)
        .join(Product, Product.id == Watch.product_id)
        .join(Offer, Offer.id == n.offer_id)
        .join(Store, Store.id == Offer.store_id)
        .where(Watch.id == n.watch_id)
    ).one()
    body = (
        f"{product} está a {n.price} {n.currency} en {store}.\n"
        f"Tu precio objetivo: {target} {n.currency}.\n\n{url}\n\n"
        "Recibes este aviso porque sigues este producto en RiffScout."
    )
    return Mail(to=email, subject=f"Bajó de precio: {product}", body=body)


def deliver(engine: Engine, mailer: Mailer) -> DeliveryReport:
    report = DeliveryReport()
    with Session(engine) as session, session.begin():
        # D14: reclamos de procesos muertos vuelven a la cola.
        report.recovered = session.execute(
            update(Notification)
            .where(Notification.status == "sending",
                   Notification.claimed_at < text(f"now() - interval '{STALE_CLAIM}'"))
            .values(status="pending", claimed_at=None)
        ).rowcount
    tried: set[int] = set()  # un intento por fila y ejecución
    while True:
        with Session(engine) as session, session.begin():
            batch = session.execute(
                select(Notification)
                .where(Notification.status == "pending", Notification.id.notin_(tried or {0}))
                .order_by(Notification.id).limit(CLAIM_BATCH)
                .with_for_update(skip_locked=True)
            ).scalars().all()
            if not batch:
                break
            for n in batch:
                n.status, n.claimed_at = "sending", text("now()")
            mails = [(n.id, _compose(session, n)) for n in batch]
            tried.update(nid for nid, _ in mails)
        for nid, mail in mails:
            try:
                mailer.send(mail)
                values = dict(status="sent", sent_at=text("now()"), last_error=None, payload=null())
                report.sent += 1
            except Exception as exc:
                error = sanitize_error(f"{type(exc).__name__}: {exc}")
                values = dict(attempts=Notification.attempts + 1, last_error=error,
                              status=text(f"CASE WHEN attempts + 1 >= {MAX_ATTEMPTS} "
                                          "THEN 'failed' ELSE 'pending' END"))
                logger.warning("Envío %d falló: %s", nid, error)
            with Session(engine) as session, session.begin():
                session.execute(update(Notification).where(
                    and_(Notification.id == nid, Notification.status == "sending")).values(**values))
                if "sent_at" not in values:
                    status = session.execute(
                        select(Notification.status).where(Notification.id == nid)).scalar_one()
                    if status == "failed":
                        # D12: el token no se conserva tras un fallo definitivo.
                        session.execute(update(Notification).where(Notification.id == nid)
                                        .values(payload=null()))
                        report.failed += 1
                    else:
                        report.retried += 1
    return report


def run_alerts(engine: Engine, mailer: Mailer | None = None) -> tuple[EvalReport, DeliveryReport]:
    ev = evaluate(engine)
    return ev, deliver(engine, mailer or mailer_from_env())


def main() -> int:
    from app.logging_setup import setup_cli_logging

    setup_cli_logging()
    from app.config import ConfigError
    from app.db import make_engine

    try:
        engine = make_engine()
    except ConfigError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    try:
        ev, dl = run_alerts(engine)
    finally:
        engine.dispose()
    print(f"triggered={ev.triggered} rearmed={ev.rearmed} sent={dl.sent} "
          f"retried={dl.retried} failed={dl.failed} recovered={dl.recovered}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
