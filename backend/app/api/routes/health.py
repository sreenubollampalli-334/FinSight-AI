from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database.session import get_db
from app.schemas.errors import ErrorResponse

router = APIRouter(tags=["system"])
APP_VERSION = "0.1.0"


@router.get("/")
def root(settings: Settings = Depends(get_settings)):
    return {
        "application": settings.app_name,
        "version": APP_VERSION,
        "status": "running",
        "message": "Backend running successfully",
    }


@router.get("/health")
def health():
    return {"status": "healthy"}


@router.get("/ready", responses={503: {"model": ErrorResponse}})
def ready(db: Session = Depends(get_db)):
    db.execute(text("SELECT 1"))
    return {"status": "ready"}
