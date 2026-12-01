from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.schemas import ErrorOut, StoreOut
from app.models import Store

router = APIRouter(tags=["stores"])


@router.get("/stores", response_model=list[StoreOut], responses={503: {"model": ErrorOut}})
def list_stores(session: Session = Depends(get_session)):
    return session.execute(select(Store).order_by(Store.id)).scalars().all()
