from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_session
from app.api.schemas import ErrorOut, HealthOut

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthOut, responses={503: {"model": ErrorOut}})
def health(session: Session = Depends(get_session)) -> HealthOut:
    session.execute(text("SELECT 1"))
    return HealthOut(status="ok")
