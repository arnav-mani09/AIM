import re

from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.models.game import Game
from app.models.game_upload import GameUpload


def _normalize(text: str | None) -> str:
    if not text:
        return ""
    normalized = re.sub(r"[^a-z0-9]+", " ", text.lower())
    return re.sub(r"\s+", " ", normalized).strip()


def _combined_upload_text(upload: GameUpload | None, title: str | None = None, notes: str | None = None) -> str:
    if upload is not None:
        return _normalize(f"{upload.title} {upload.notes or ''}")
    return _normalize(f"{title or ''} {notes or ''}")


def find_game_for_upload(db: Session, title: str | None, notes: str | None, *, team_id: int) -> Game | None:
    combined = _combined_upload_text(None, title=title, notes=notes)
    if not combined:
        return None
    games = db.query(Game).filter(or_(Game.home_team_id == team_id, Game.away_team_id == team_id)).all()
    matches = []
    for game in games:
        matchup = _normalize(game.matchup)
        if matchup and f" {matchup} " in f" {combined} ":
            matches.append(game)
    return matches[0] if len(matches) == 1 else None


def link_uploads_to_game(db: Session, game: Game) -> int:
    team_ids = {team_id for team_id in (game.home_team_id, game.away_team_id) if team_id is not None}
    if not team_ids or not _normalize(game.matchup):
        return 0
    db.flush()
    uploads = (
        db.query(GameUpload)
        .filter(GameUpload.game_id.is_(None), GameUpload.team_id.in_(team_ids))
        .order_by(GameUpload.uploaded_at.desc())
        .all()
    )
    updated = 0
    for upload in uploads:
        matched_game = find_game_for_upload(db, upload.title, upload.notes, team_id=upload.team_id)
        if matched_game is not None and matched_game.id == game.id:
            upload.game_id = game.id
            updated += 1
    if updated:
        db.commit()
    return updated
