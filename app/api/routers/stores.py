from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.schemas import ErrorOut, LastRun, StoreOut
from app.models import SourceRun, Store

router = APIRouter(tags=["stores"])

STALE_AFTER = timedelta(hours=1)


@router.get("/stores", response_model=list[StoreOut], responses={503: {"model": ErrorOut}})
def list_stores(session: Session = Depends(get_session)):
    stores = session.execute(select(Store).order_by(Store.id)).scalars().all()
    # Última ejecución de cada tienda: una sola consulta, sin N+1.
    runs = session.execute(
        select(SourceRun).distinct(SourceRun.store_id).order_by(SourceRun.store_id, SourceRun.id.desc())
    ).scalars().all()
    last = {r.store_id: r for r in runs}
    now = datetime.now(timezone.utc)
    result = []
    for store in stores:
        out = StoreOut.model_validate(store)
        run = last.get(store.id)
        if run is not None:
            out.last_run = LastRun(
                status=run.status,
                started_at=run.started_at,
                finished_at=run.finished_at,
                is_stale=run.status == "running" and now - run.started_at > STALE_AFTER,
            )
        result.append(out)
    return result
