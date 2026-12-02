"""Cuentas, sesiones y favoritos (v0.8, D3-D6, D11, D15-D18).

Únicas rutas que escriben: cada una hace commit explícito.
"""
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.queries import best_offer_subquery
from app.api.routers.offers import Limit, OffsetQ
from app.api.schemas import BestOffer, ErrorOut, Money, Page
from app.auth import (
    DUMMY_HASH, MAX_PASSWORD, MIN_PASSWORD, hash_password, new_token, normalize_email,
    token_hash, valid_email, verify_password,
)
from app.models import (
    AuthToken, EmailVerification, LoginAttempt, Notification, Product, Store, User, Watch,
)

router = APIRouter(tags=["account"])

TOKEN_TTL = timedelta(days=30)
VERIFY_TTL = timedelta(hours=48)
MAX_RESENDS_PER_HOUR = 3
WINDOW = timedelta(minutes=15)
MAX_FAILS_EMAIL = 5
MAX_FAILS_IP = 30
_401 = {"detail": "no autenticado"}


class Credentials(BaseModel):
    email: str = Field(max_length=320)
    password: str = Field(min_length=1, max_length=MAX_PASSWORD)


class UserOut(BaseModel):
    id: int
    email: str
    created_at: datetime
    email_verified: bool = False


class VerifyIn(BaseModel):
    token: str = Field(min_length=1, max_length=200)


def _user_out(user: User) -> UserOut:
    return UserOut(id=user.id, email=user.email, created_at=user.created_at,
                   email_verified=user.email_verified_at is not None)


def _queue_verification(session: Session, user_id: int) -> None:
    """v1.0 D4/D12: token nuevo + correo `verify` en la bandeja, en la misma transacción."""
    token = new_token()
    verification_id = session.execute(
        pg_insert(EmailVerification).values(
            user_id=user_id, token_hash=token_hash(token),
            expires_at=datetime.now(timezone.utc) + VERIFY_TTL,
        ).returning(EmailVerification.id)
    ).scalar_one()
    session.add(Notification(kind="verify", user_id=user_id, verification_id=verification_id,
                             payload={"token": token}))


class TokenOut(BaseModel):
    token: str
    token_type: str = "bearer"
    expires_at: datetime


def client_ip(request: Request) -> str:
    """v1.7: tras el borde de Vercel la IP real llega en una cabecera que el borde fija
    (configurable con CLIENT_IP_HEADER); sin ella, el par directo (uvicorn/nginx, v0.9 D12)."""
    from app.config import get_setting

    header = get_setting("CLIENT_IP_HEADER")
    if header:
        value = request.headers.get(header, "").split(",")[0].strip()
        if value:
            return value[:64]
    return request.client.host if request.client else "unknown"


def _unauthorized() -> HTTPException:
    return HTTPException(status_code=401, detail=_401["detail"],
                         headers={"WWW-Authenticate": "Bearer"})


def _bearer(authorization: str | None) -> str:
    if not authorization:
        raise _unauthorized()
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not token.strip() or len(token) > 200:
        raise _unauthorized()
    return token.strip()


def current_user(
    authorization: Annotated[str | None, Header()] = None,
    session: Session = Depends(get_session),
) -> User:
    """D17: token por sha256 y vigente; cualquier otro caso → 401 uniforme."""
    token = _bearer(authorization)
    user = session.execute(
        select(User).join(AuthToken, AuthToken.user_id == User.id)
        .where(AuthToken.token_hash == token_hash(token), AuthToken.expires_at > func.now())
    ).scalar_one_or_none()
    if user is None:
        raise _unauthorized()
    return user


CurrentUser = Annotated[User, Depends(current_user)]


@router.post("/auth/register", status_code=201, response_model=UserOut,
             responses={409: {"model": ErrorOut}, 422: {"model": ErrorOut}})
def register(body: Credentials, session: Session = Depends(get_session)):
    email = normalize_email(body.email)
    if not valid_email(email):
        raise HTTPException(status_code=422, detail="correo no válido")
    if not MIN_PASSWORD <= len(body.password) <= MAX_PASSWORD:
        raise HTTPException(status_code=422,
                            detail=f"la contraseña debe tener entre {MIN_PASSWORD} y {MAX_PASSWORD} caracteres")
    user_id = session.execute(
        pg_insert(User).values(email=email, password_hash=hash_password(body.password))
        .on_conflict_do_nothing(index_elements=["email"]).returning(User.id)
    ).scalar()
    if user_id is None:
        session.rollback()
        raise HTTPException(status_code=409, detail="el correo ya está registrado")
    _queue_verification(session, user_id)
    session.commit()
    return _user_out(session.get(User, user_id))


@router.post("/auth/login", response_model=TokenOut,
             responses={401: {"model": ErrorOut}, 429: {"model": ErrorOut}})
def login(body: Credentials, request: Request, session: Session = Depends(get_session)):
    email = normalize_email(body.email)
    ip = client_ip(request)
    # D15: comprobación y registro del intento bajo un lock por correo, en una transacción.
    session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('login:' || :e, 0))"),
                    {"e": email})
    session.execute(delete(LoginAttempt).where(
        LoginAttempt.attempted_at < func.now() - timedelta(days=1)))
    since = func.now() - WINDOW
    by_email = session.execute(select(func.count()).where(
        LoginAttempt.email == email, LoginAttempt.attempted_at > since)).scalar_one()
    by_ip = session.execute(select(func.count()).where(
        LoginAttempt.ip == ip, LoginAttempt.attempted_at > since)).scalar_one()
    if by_email >= MAX_FAILS_EMAIL or by_ip >= MAX_FAILS_IP:
        session.commit()
        raise HTTPException(status_code=429, detail="demasiados intentos; espera unos minutos")
    user = session.execute(select(User).where(User.email == email)).scalar_one_or_none()
    ok = verify_password(body.password, user.password_hash if user else DUMMY_HASH)
    if user is None or not ok:
        session.add(LoginAttempt(email=email, ip=ip))
        session.commit()
        raise HTTPException(status_code=401, detail="credenciales inválidas")
    token = new_token()
    expires = datetime.now(timezone.utc) + TOKEN_TTL
    session.add(AuthToken(user_id=user.id, token_hash=token_hash(token), expires_at=expires))
    session.commit()
    return TokenOut(token=token, expires_at=expires)


@router.post("/auth/logout", status_code=204, responses={401: {"model": ErrorOut}})
def logout(
    user: CurrentUser,
    authorization: Annotated[str | None, Header()] = None,
    session: Session = Depends(get_session),
):
    session.execute(delete(AuthToken).where(
        AuthToken.user_id == user.id, AuthToken.token_hash == token_hash(_bearer(authorization))))
    session.commit()
    return Response(status_code=204)


@router.get("/me", response_model=UserOut, responses={401: {"model": ErrorOut}})
def me(user: CurrentUser):
    return _user_out(user)


@router.post("/auth/verify", response_model=UserOut, responses={400: {"model": ErrorOut}})
def verify(body: VerifyIn, session: Session = Depends(get_session)):
    """v1.0 D11: consumo atómico; cualquier fallo → 400 uniforme."""
    user_id = session.execute(
        update(EmailVerification)
        .where(EmailVerification.token_hash == token_hash(body.token),
               EmailVerification.used_at.is_(None), EmailVerification.expires_at > func.now())
        .values(used_at=func.now())
        .returning(EmailVerification.user_id)
    ).scalar()
    if user_id is None:
        session.rollback()
        raise HTTPException(status_code=400, detail="token inválido o caducado")
    session.execute(update(User).where(User.id == user_id).values(
        email_verified_at=func.coalesce(User.email_verified_at, func.now())))
    session.commit()
    return _user_out(session.get(User, user_id))


@router.post("/auth/verify/resend", status_code=204,
             responses={401: {"model": ErrorOut}, 429: {"model": ErrorOut}})
def resend_verification(user: CurrentUser, session: Session = Depends(get_session)):
    if user.email_verified_at is not None:
        return Response(status_code=204)
    # Lock por usuario: dos reenvíos simultáneos no superan el límite.
    session.execute(text("SELECT pg_advisory_xact_lock(hashtextextended('verify:' || :u, 0))"),
                    {"u": str(user.id)})
    recent = session.execute(select(func.count()).where(
        EmailVerification.user_id == user.id,
        EmailVerification.created_at > func.now() - timedelta(hours=1))).scalar_one()
    if recent >= MAX_RESENDS_PER_HOUR:
        session.rollback()
        raise HTTPException(status_code=429, detail="demasiados reenvíos; espera una hora")
    _queue_verification(session, user.id)
    session.commit()
    return Response(status_code=204)


# --- favoritos (D6, D7, D18) ----------------------------------------------------


class WatchIn(BaseModel):
    target_price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    currency: str | None = Field(default=None, pattern=r"^[A-Za-z]{3}$")


class WatchOut(BaseModel):
    product_id: int
    product_name: str
    image_url: str | None = None
    target_price: Money | None
    currency: str | None
    notified_price: Money | None
    best_offer: BestOffer | None
    created_at: datetime


def _watch_out(session: Session, watches: list[Watch]) -> list[WatchOut]:
    if not watches:
        return []
    best = best_offer_subquery()
    rows = session.execute(
        select(Product.id, Product.name, Product.image_url, best.c.current_price, best.c.currency,
               best.c.in_stock, Store.slug)
        .outerjoin(best, best.c.product_id == Product.id)
        .outerjoin(Store, Store.id == best.c.store_id)
        .where(Product.id.in_([w.product_id for w in watches]))
    ).all()
    info = {r[0]: r for r in rows}
    out = []
    for w in watches:
        _, name, image, price, cur, stock, slug = info[w.product_id]
        out.append(WatchOut(
            product_id=w.product_id, product_name=name, image_url=image, target_price=w.target_price,
            currency=w.currency, notified_price=w.notified_price, created_at=w.created_at,
            best_offer=BestOffer(current_price=price, currency=cur, in_stock=stock,
                                 store_slug=slug) if price is not None else None,
        ))
    return out


@router.get("/me/watches", response_model=Page[WatchOut], responses={401: {"model": ErrorOut}})
def list_watches(user: CurrentUser, limit: Limit = 20, offset: OffsetQ = 0,
                 session: Session = Depends(get_session)):
    cond = Watch.user_id == user.id
    total = session.execute(select(func.count(Watch.id)).where(cond)).scalar_one()
    watches = session.execute(
        select(Watch).where(cond).order_by(Watch.created_at.desc(), Watch.id.desc())
        .limit(limit).offset(offset)
    ).scalars().all()
    return Page[WatchOut](items=_watch_out(session, list(watches)), total=total,
                          limit=limit, offset=offset)


@router.put("/me/watches/{product_id}", response_model=WatchOut,
            responses={401: {"model": ErrorOut}, 404: {"model": ErrorOut}, 422: {"model": ErrorOut}})
def put_watch(product_id: int, body: WatchIn, user: CurrentUser,
              session: Session = Depends(get_session)):
    if (body.target_price is None) != (body.currency is None):
        raise HTTPException(status_code=422, detail="target_price y currency van juntos")
    if session.get(Product, product_id) is None:
        raise HTTPException(status_code=404, detail="producto no encontrado")
    currency = body.currency.upper() if body.currency else None
    watch = session.execute(
        select(Watch).where(Watch.user_id == user.id, Watch.product_id == product_id)
        .with_for_update()
    ).scalar_one_or_none()
    if watch is None:
        session.execute(
            pg_insert(Watch).values(user_id=user.id, product_id=product_id,
                                    target_price=body.target_price, currency=currency)
            .on_conflict_do_nothing(constraint="uq_watches_user_product")
        )
    elif (watch.target_price, watch.currency) != (body.target_price, currency):
        # D7: cambiar el objetivo rearma la alerta en un ciclo nuevo.
        watch.target_price, watch.currency = body.target_price, currency
        watch.notified_price = watch.notified_at = None
        watch.alert_cycle += 1
    session.commit()
    watch = session.execute(
        select(Watch).where(Watch.user_id == user.id, Watch.product_id == product_id)
    ).scalar_one()
    return _watch_out(session, [watch])[0]


@router.delete("/me/watches/{product_id}", status_code=204,
               responses={401: {"model": ErrorOut}, 404: {"model": ErrorOut}})
def delete_watch(product_id: int, user: CurrentUser, session: Session = Depends(get_session)):
    deleted = session.execute(delete(Watch).where(
        Watch.user_id == user.id, Watch.product_id == product_id)).rowcount
    session.commit()
    if not deleted:
        raise HTTPException(status_code=404, detail="favorito no encontrado")
    return Response(status_code=204)
