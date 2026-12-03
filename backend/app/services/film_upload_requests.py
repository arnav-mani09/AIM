import re
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import update
from sqlalchemy.orm import Session

from app.models.film_upload_request import FilmUploadRequest
from app.models.game_upload import GameUpload
from app.models.team import Team


TOMBSTONE_DETAIL = "This film upload request was cancelled or deleted. Start a new upload to send this film again."
CONFLICT_DETAIL = "client_request_id was already used for a different film upload"


def lock_team(db: Session, team_id: int, *, missing_detail: str = "Team not found") -> None:
    locked = db.execute(
        update(Team).where(Team.id == team_id).values(name=Team.name),
        execution_options={"synchronize_session": False},
    )
    if locked.rowcount != 1:
        raise HTTPException(404, missing_detail)


def bind(db: Session, upload: GameUpload, request_info: dict) -> FilmUploadRequest:
    record = FilmUploadRequest(
        team_id=upload.team_id, uploaded_by_id=upload.uploaded_by_id,
        client_request_id=request_info["id"], fingerprint=request_info["sha256"], upload_id=upload.id,
    )
    db.add(record)
    db.flush()
    return record


def replay(db: Session, team_id: int, user_id: int, request_info: dict) -> GameUpload | None:
    record = db.query(FilmUploadRequest).filter_by(
        team_id=team_id, uploaded_by_id=user_id, client_request_id=request_info["id"],
    ).populate_existing().first()
    if record is not None:
        if record.fingerprint != request_info["sha256"]:
            raise HTTPException(409, CONFLICT_DETAIL)
        upload = db.query(GameUpload).filter_by(
            id=record.upload_id, team_id=team_id, uploaded_by_id=user_id,
        ).populate_existing().first() if record.upload_id is not None else None
        if upload is None:
            raise HTTPException(409, TOMBSTONE_DETAIL)
        return upload
    upload = db.query(GameUpload).filter(
        GameUpload.team_id == team_id,
        GameUpload.uploaded_by_id == user_id,
        GameUpload.events_info["film_upload_request"]["id"].as_string() == request_info["id"],
    ).populate_existing().first()
    if upload is not None:
        if upload.events_info["film_upload_request"].get("sha256") != request_info["sha256"]:
            raise HTTPException(409, CONFLICT_DETAIL)
        bind(db, upload, request_info)
        db.commit()
    return upload


def tombstone(db: Session, upload: GameUpload) -> None:
    record = db.query(FilmUploadRequest).filter_by(upload_id=upload.id).populate_existing().first()
    if record is None:
        metadata = upload.events_info
        if not isinstance(metadata, dict):
            return
        info = metadata.get("film_upload_request")
        if not isinstance(info, dict) or upload.uploaded_by_id is None:
            return
        request_id, fingerprint = info.get("id"), info.get("sha256")
        if not isinstance(request_id, str) or not isinstance(fingerprint, str):
            return
        try:
            canonical_id = str(UUID(request_id))
        except ValueError:
            return
        if request_id != canonical_id or re.fullmatch(r"[0-9a-f]{64}", fingerprint) is None:
            return
        record = db.query(FilmUploadRequest).filter_by(
            team_id=upload.team_id, uploaded_by_id=upload.uploaded_by_id, client_request_id=request_id,
        ).populate_existing().first()
        if record is None:
            record = bind(db, upload, info)
        elif record.fingerprint != fingerprint or record.upload_id not in (None, upload.id):
            raise HTTPException(409, CONFLICT_DETAIL)
    record.upload_id = None
    db.flush()
