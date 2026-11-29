from datetime import datetime
from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.api import deps
from app.api.v1.routes.players import require_roster_manager
from app.services.ingestion import StatsIngestionService

router = APIRouter(prefix="/ingest", tags=["ingestion"])
MAX_CSV_BYTES = 5 * 1024 * 1024


@router.post("/possessions")
def ingest_possessions(
    team_id: int,
    matchup: str = Form(..., min_length=1, max_length=200),
    scheduled_at: datetime = Form(...),
    file: UploadFile = File(...),
    db: Session = Depends(deps.get_db_session),
    current_user=Depends(deps.get_current_user),
    _membership=Depends(require_roster_manager),
):
    content = file.file.read(MAX_CSV_BYTES + 1)
    if len(content) > MAX_CSV_BYTES:
        raise HTTPException(status_code=413, detail="CSV must be 5 MiB or smaller")
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise HTTPException(status_code=422, detail="CSV must use UTF-8 encoding") from exc
    matchup = matchup.strip()
    if not matchup:
        raise HTTPException(status_code=422, detail="Matchup must not be blank")
    service = StatsIngestionService(db)
    game = service.ingest_possession_csv(text, matchup, scheduled_at, team_id=team_id, user_id=current_user.id)
    return {"game_id": game.id, "matchup": game.matchup}
