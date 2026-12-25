import hashlib
import json

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models.clip import Clip
from app.models.film_segment import FilmSegment
from app.models.film_segment_request import FilmSegmentRequest


def reserve(db, actor_id, team_id, upload_id, operation, request_id, payload):
    if request_id is None:
        return None, None
    identity = (actor_id, team_id, upload_id, operation, str(request_id))
    fingerprint = hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    ).encode("utf-8")).hexdigest()
    record = FilmSegmentRequest(
        created_by_id=actor_id, team_id=team_id, upload_id=upload_id,
        operation=operation, client_request_id=str(request_id), fingerprint=fingerprint,
    )
    db.add(record)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.get(FilmSegmentRequest, identity)
        if existing is None:
            raise
        if existing.fingerprint != fingerprint:
            raise HTTPException(409, "client_request_id was already used for a different request")
        model, target_id = (FilmSegment, existing.segment_id) if operation == "create" else (Clip, existing.clip_id)
        target = db.get(model, target_id) if target_id is not None else None
        if target is None:
            raise HTTPException(409, "This request no longer has a result. Use a new client_request_id.")
        return None, target
    return record, None


def persist(db, record, target, operation):
    db.add(target)
    db.flush()
    if record is not None:
        setattr(record, "segment_id" if operation == "create" else "clip_id", target.id)
    db.commit()
    db.refresh(target)
