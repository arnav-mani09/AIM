from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.models.game_upload import GameUpload
from app.models.film_upload_request import FilmUploadRequest
from app.models.shot_event import ShotEvent

router = APIRouter(tags=["health"])


@router.get("/ready")
def film_database_readiness(db: Session = Depends(get_db_session)):
    try:
        film = GameUpload.__table__
        replay = FilmUploadRequest.__table__
        shots = ShotEvent.__table__
        tables = film.outerjoin(replay, replay.c.upload_id == film.c.id).outerjoin(shots, shots.c.upload_id == film.c.id)
        db.execute(select(film, replay, shots).select_from(tables).limit(0))
        db.rollback()
    except Exception:
        try:
            db.rollback()
        except Exception:
            pass
        return JSONResponse(
            status_code=503,
            headers={"Cache-Control": "no-store"},
            content={
                "status": "not_ready", "scope": "film_database",
                "checks": {"film_database": "unavailable_or_incompatible"},
            },
        )
    return JSONResponse(
        headers={"Cache-Control": "no-store"},
        content={"status": "ready", "scope": "film_database", "checks": {"film_database": "compatible"}},
    )
