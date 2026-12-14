from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.team import Team


def lock_team(db: Session, team_id: int, *, missing_detail: str = "Team not found") -> None:
    locked = db.execute(
        update(Team).where(Team.id == team_id).values(name=Team.name),
        execution_options={"synchronize_session": False},
    )
    if locked.rowcount != 1:
        raise HTTPException(404, missing_detail)
