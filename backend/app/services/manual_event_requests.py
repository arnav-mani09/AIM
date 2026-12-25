import hashlib
import json

from fastapi import HTTPException
from sqlalchemy.exc import IntegrityError

from app.models.manual_event_request import ManualEventRequest
from app.models.possession import Possession
from app.models.shot_event import ShotEvent


def reserve(db, actor_id, team_id, resource_id, operation, request_id, payload):
    if request_id is None:
        return None, None
    identity = (actor_id, team_id, resource_id, operation, str(request_id))
    fingerprint = hashlib.sha256(json.dumps(
        payload, sort_keys=True, separators=(",", ":"), ensure_ascii=True,
    ).encode("utf-8")).hexdigest()
    record = ManualEventRequest(
        created_by_id=actor_id, team_id=team_id, resource_id=resource_id,
        operation=operation, client_request_id=str(request_id), fingerprint=fingerprint,
    )
    db.add(record)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        existing = db.get(ManualEventRequest, identity)
        if existing is None:
            raise
        if existing.fingerprint != fingerprint:
            raise HTTPException(409, "client_request_id was already used for a different request")
        if operation == "swap_event_teams":
            return None, True
        model, target_id = ((Possession, existing.possession_id) if operation == "create_possession"
                            else (ShotEvent, existing.event_id))
        target = db.get(model, target_id) if target_id is not None else None
        if target is None or getattr(target, "status", None) == "deleted":
            raise HTTPException(409, "This request no longer has a result. Use a new client_request_id.")
        return None, target
    return record, None


def persist(db, record, target):
    db.add(target)
    db.flush()
    if record is not None:
        setattr(record, "possession_id" if isinstance(target, Possession) else "event_id", target.id)
    db.commit()
    db.refresh(target)
