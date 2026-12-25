import hashlib
import json
import math
import re
from pathlib import Path
from uuid import uuid4

import sentry_sdk
from botocore.exceptions import BotoCoreError, ClientError
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from sqlalchemy import or_
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.api import deps
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.models.game_upload import GameUpload
from app.models.game import Game
from app.models.film_segment import FilmSegment
from app.models.clip import Clip
from app.schemas.game_upload import (
    FilmUploadStart,
    FilmIntakeCapabilities,
    FilmImportStart,
    FilmUploadStarted,
    GameUploadRead,
    PlaybackUrl,
    SignedPart,
    SignPartsRequest,
    UploadedPart,
)
from app.schemas.film_segment import FilmSegmentRead, FilmSegmentCreate, FilmSegmentPublish
from app.schemas.film_game import FilmGamePatch
from app.schemas.shot_event import (
    EventTeamSwap,
    PlayEventCreate,
    PlayEventRead,
    ShotEventCreate,
    ShotEventPatch,
    ShotEventRead,
    ShotEventsRead,
)
from app.models.shot_event import ShotEvent
from app.services import shot_events
from app.schemas.clip import ClipRead
from app.services import storage
from app.services import film_upload_requests
from app.services import film_segment_requests
from app.services import manual_event_requests
from app.services.film_processing import FilmProcessingService, ORPHANED_PROCESSING_ERROR
from app.services.clip_stats import link_clip_to_possessions, hydrate_clip_stats
from app.services.game_matching import find_game_for_upload
from app.services.film_import import check_import_available, launch_import, refresh_import
from app.services.film_ranges import valid_film_range


class FilmRoute(APIRoute):
    def get_route_handler(self):
        handler = super().get_route_handler()

        async def sanitized_handler(request):
            if self.path.endswith("/import"):
                with sentry_sdk.isolation_scope() as scope:
                    scope.add_event_processor(lambda event, hint: None)
                    try:
                        return await handler(request)
                    except RequestValidationError:
                        raise HTTPException(422, "Invalid film import request. Title and an authorized source_url are required.") from None
                    except HTTPException:
                        raise
                    except Exception:
                        raise HTTPException(503, "Film import is unavailable. Upload a file or try again later.") from None
            return await handler(request)

        return sanitized_handler


router = APIRouter(prefix="/teams/{team_id}/film", tags=["film"], route_class=FilmRoute)

ALLOWED_FILM_TYPES = {"video/mp4": ".mp4", "video/quicktime": ".mov"}
MAX_FILM_BYTES = 5 * 1024**3
# R2 needs every part except the last to be the same size. 64 MB keeps a
# 2 GB game at ~35 parts and a retried part cheap to resend.
FILM_PART_BYTES = 64 * 1024**2
MAX_PARTS = 10_000


def _get_upload(db: Session, team_id: int, upload_id: int, *, for_update: bool = False) -> GameUpload:
    query = (
        db.query(GameUpload)
        .filter(GameUpload.id == upload_id, GameUpload.team_id == team_id)
    )
    if for_update:
        query = query.populate_existing().with_for_update()
    upload = query.first()
    if not upload:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Upload not found")
    return upload


def _get_upload_in_progress(db: Session, team_id: int, upload_id: int) -> tuple[GameUpload, str]:
    upload = _get_upload(db, team_id, upload_id)
    key = storage.key_from_storage_url(upload.storage_url)
    if upload.status != "uploading" or not upload.storage_upload_id or not key:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Upload is not in progress")
    return upload, key


def _get_game(db: Session, team_id: int, game_id: int) -> Game:
    game = db.query(Game).filter(
        Game.id == game_id,
        or_(Game.home_team_id == team_id, Game.away_team_id == team_id),
    ).first()
    if not game:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found")
    return game


def _storage_error(exc: Exception) -> HTTPException:
    message = f"[FILM] Storage operation failed ({type(exc).__name__})"
    print(message)
    sentry_sdk.capture_message(message, level="error")
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail="Film storage is unavailable, try again")


def _process_upload_async(upload_id: int) -> None:
    db = SessionLocal()
    try:
        FilmProcessingService(db).start(upload_id)
    finally:
        db.close()


def _refresh_processing(db: Session, uploads: list[GameUpload]) -> None:
    """Pick up finished worker jobs so the page sees them on its next poll."""
    service = FilmProcessingService(db)
    for upload in uploads:
        if upload.status == "importing":
            refresh_import(db, upload.id)
            db.refresh(upload)
        if upload.status == "processing":
            service.refresh(upload.id)
            db.refresh(upload)


@router.post("/{upload_id}/processing/retry", response_model=GameUploadRead)
def retry_film_processing(
    team_id: int,
    upload_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    upload = _get_upload(db, team_id, upload_id, for_update=True)
    if (upload.storage_upload_id or upload.import_job_id
            or (upload.import_started_at is not None and not upload.size_bytes)
            or upload.status not in {"error", "processing", "ready"}):
        raise HTTPException(409, "Film intake is not complete; processing cannot be retried.")
    if (not storage.key_from_storage_url(upload.storage_url)
            or not upload.storage_url.startswith(f"r2://{get_settings().r2_bucket}/")):
        raise HTTPException(409, "Film has no valid stored source for processing.")
    if upload.processing_error == ORPHANED_PROCESSING_ERROR:
        raise HTTPException(409, ORPHANED_PROCESSING_ERROR)
    if upload.status in {"processing", "ready"}:
        db.commit()
        return upload
    if upload.processing_job_id:
        raise HTTPException(409, "Film still has an active processing worker.")
    upload.status = "processing"
    upload.processing_error = None
    upload.processing_started_at = None
    upload.processing_attempts = 0
    db.commit()
    db.refresh(upload)
    background_tasks.add_task(_process_upload_async, upload.id)
    return upload


@router.patch("/{upload_id}/game", response_model=GameUploadRead)
def update_film_game(
    team_id: int,
    upload_id: int,
    payload: FilmGamePatch,
    db: Session = Depends(deps.get_db_session),
    membership=Depends(deps.require_team_membership),
):
    if membership.role not in {"coach", "admin"}:
        raise HTTPException(403, "Coach or admin role required")
    upload = _get_upload(db, team_id, upload_id, for_update=True)
    game = _get_game(db, team_id, payload.game_id) if payload.game_id is not None else None
    upload.game = game
    db.commit()
    db.refresh(upload)
    return upload


@router.get("/capabilities", response_model=FilmIntakeCapabilities)
def film_intake_capabilities(
    team_id: int,
    _membership=Depends(deps.require_team_membership),
):
    settings = get_settings()
    if not settings.film_import_enabled:
        import_status = "disabled"
        message = "Link import is not enabled. You can still upload an MP4 or MOV from your device."
    elif not settings.film_import_allowed_hosts.strip():
        import_status = "unconfigured"
        message = "Link import needs an enabled download provider. You can still upload a video file."
    else:
        import_status = "configured"
        message = "Link import is configured for authorized direct downloads. Watch pages and sign-in links are not supported; the server validates each download."
    return FilmIntakeCapabilities(
        link_import_enabled=import_status == "configured",
        link_import_status=import_status,
        link_import_message=message,
        max_size_bytes=MAX_FILM_BYTES,
        content_types=sorted(ALLOWED_FILM_TYPES),
    )


@router.get("", response_model=list[GameUploadRead])
def list_game_uploads(
    team_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    uploads = (
        db.query(GameUpload)
        .filter(GameUpload.team_id == team_id)
        .order_by(GameUpload.uploaded_at.desc())
        .all()
    )
    _refresh_processing(db, uploads)
    return uploads


@router.get("/{upload_id}", response_model=GameUploadRead)
def get_game_upload(
    team_id: int,
    upload_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    upload = _get_upload(db, team_id, upload_id)
    _refresh_processing(db, [upload])
    return upload


@router.post("/import", response_model=GameUploadRead, status_code=status.HTTP_202_ACCEPTED)
def import_film(
    team_id: int,
    payload: FilmImportStart,
    db: Session = Depends(deps.get_db_session),
    current_user=Depends(deps.get_current_user),
    _membership=Depends(deps.require_team_membership),
):
    from datetime import datetime

    source_url = check_import_available(payload.source_url.get_secret_value())
    request_info = None
    if payload.client_request_id is not None:
        request_info = {
            "id": str(payload.client_request_id),
            "sha256": hashlib.sha256(json.dumps(
                {"kind": "link_import", "source_url": source_url,
                 **payload.model_dump(mode="json", exclude={"client_request_id", "source_url"} | (
                     {"game_id"} if payload.game_id is None else set()
                 ))},
                sort_keys=True, separators=(",", ":"), ensure_ascii=True,
            ).encode("utf-8")).hexdigest(),
        }
        film_upload_requests.lock_team(db, team_id)
        if payload.game_id is not None:
            _get_game(db, team_id, payload.game_id)
        existing = film_upload_requests.replay(db, team_id, current_user.id, request_info)
        if existing is not None:
            if existing.status == "importing" and existing.import_job_id is None:
                db.commit()
                launch_import(db, existing, source_url)
            return existing
    game = _get_game(db, team_id, payload.game_id) if payload.game_id is not None else find_game_for_upload(
        db, payload.title, payload.notes, team_id=team_id,
    )
    upload = GameUpload(
        team_id=team_id, uploaded_by_id=current_user.id, title=payload.title,
        game_id=game.id if game else None,
        notes=payload.notes, valley_jersey=payload.valley_jersey, opponent_jersey=payload.opponent_jersey,
        storage_url=storage.to_storage_url(f"teams/{team_id}/film/{uuid4().hex}.mp4"),
        status="importing", import_started_at=datetime.utcnow(),
        events_info={"film_upload_request": request_info} if request_info is not None else None,
    )
    db.add(upload)
    if request_info is not None:
        db.flush()
        film_upload_requests.bind(db, upload, request_info)
    db.commit()
    db.refresh(upload)
    launch_import(db, upload, source_url)
    return upload


@router.post("/uploads", response_model=FilmUploadStarted, status_code=status.HTTP_201_CREATED)
def start_film_upload(
    team_id: int,
    payload: FilmUploadStart,
    db: Session = Depends(deps.get_db_session),
    current_user=Depends(deps.get_current_user),
    _membership=Depends(deps.require_team_membership),
):
    """Start a chunked upload straight to R2. The browser then PUTs each part to a signed URL."""
    extension = ALLOWED_FILM_TYPES.get(payload.content_type)
    if not extension:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Film must be an MP4 or MOV video")
    if payload.size_bytes > MAX_FILM_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Film must be 5 GB or smaller")
    request_info = None
    if payload.client_request_id is not None:
        request_info = {
            "id": str(payload.client_request_id),
            "sha256": hashlib.sha256(json.dumps(
                payload.model_dump(mode="json", exclude={"client_request_id"}),
                sort_keys=True, separators=(",", ":"), ensure_ascii=True,
            ).encode("utf-8")).hexdigest(),
        }
        film_upload_requests.lock_team(db, team_id)
        if payload.game_id is not None:
            _get_game(db, team_id, payload.game_id)
        existing = film_upload_requests.replay(db, team_id, current_user.id, request_info)
        if existing is not None:
            return FilmUploadStarted(
                upload=existing,
                part_size=FILM_PART_BYTES,
                part_count=math.ceil(existing.size_bytes / FILM_PART_BYTES),
            )
    game = _get_game(db, team_id, payload.game_id) if payload.game_id is not None else find_game_for_upload(
        db, payload.title, payload.notes, team_id=team_id,
    )

    key = f"teams/{team_id}/film/{uuid4().hex}{Path(payload.filename).suffix.lower() or extension}"
    try:
        storage_upload_id = storage.create_multipart_upload(key, payload.content_type)
    except (BotoCoreError, ClientError, storage.StorageNotConfigured) as exc:
        raise _storage_error(exc) from exc

    upload = GameUpload(
        team_id=team_id,
        uploaded_by_id=current_user.id,
        title=payload.title,
        notes=payload.notes,
        storage_url=storage.to_storage_url(key),
        storage_upload_id=storage_upload_id,
        size_bytes=payload.size_bytes,
        status="uploading",
        game_id=game.id if game else None,
        valley_jersey=payload.valley_jersey,
        opponent_jersey=payload.opponent_jersey,
        events_info={"film_upload_request": request_info} if request_info is not None else None,
    )
    db.add(upload)
    if request_info is not None:
        db.flush()
        film_upload_requests.bind(db, upload, request_info)
    db.commit()
    db.refresh(upload)
    return FilmUploadStarted(
        upload=upload,
        part_size=FILM_PART_BYTES,
        part_count=math.ceil(payload.size_bytes / FILM_PART_BYTES),
    )


@router.post("/{upload_id}/upload/sign", response_model=list[SignedPart])
def sign_film_upload_parts(
    team_id: int,
    upload_id: int,
    payload: SignPartsRequest,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    upload, key = _get_upload_in_progress(db, team_id, upload_id)
    part_count = math.ceil((upload.size_bytes or 0) / FILM_PART_BYTES)
    if any(n < 1 or n > min(part_count, MAX_PARTS) for n in payload.part_numbers):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Part number out of range")
    try:
        return [
            SignedPart(part_number=n, url=storage.presign_upload_part(key, upload.storage_upload_id, n))
            for n in payload.part_numbers
        ]
    except (BotoCoreError, ClientError) as exc:
        raise _storage_error(exc) from exc


@router.get("/{upload_id}/upload/parts", response_model=list[UploadedPart])
def list_film_upload_parts(
    team_id: int,
    upload_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    """Parts R2 already has, so an interrupted upload can resume."""
    upload, key = _get_upload_in_progress(db, team_id, upload_id)
    try:
        try:
            parts = storage.list_parts(key, upload.storage_upload_id)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "NoSuchUpload":
                raise
            try:
                size = storage.object_size(key)
                if (
                    type(size) is not int or size < 0
                    or type(upload.size_bytes) is not int or upload.size_bytes <= 0
                ):
                    raise ValueError("Film object size could not be verified")
            except (KeyError, TypeError, ValueError) as head_exc:
                raise _storage_error(head_exc) from head_exc
            if size != upload.size_bytes:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The completed film size does not match this upload.") from None
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Film bytes already received; complete the upload to reconcile its state.",
            ) from None
    except (BotoCoreError, ClientError, storage.StorageNotConfigured) as exc:
        raise _storage_error(exc) from exc
    return [UploadedPart(part_number=p["part_number"], size=p["size"]) for p in parts]


@router.post("/{upload_id}/upload/complete", response_model=GameUploadRead)
def complete_film_upload(
    team_id: int,
    upload_id: int,
    background_tasks: BackgroundTasks,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    upload = _get_upload(db, team_id, upload_id, for_update=True)
    key = storage.key_from_storage_url(upload.storage_url)
    if key and not upload.storage_upload_id and upload.status in {"processing", "ready", "error"}:
        return upload
    if not key or upload.status != "uploading" or not upload.storage_upload_id:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Upload is not in progress")
    try:
        try:
            parts = sorted(storage.list_parts(key, upload.storage_upload_id), key=lambda part: part["part_number"])
            expected_parts = math.ceil(upload.size_bytes / FILM_PART_BYTES)
            received = sum(part["size"] for part in parts)
            valid_layout = len(parts) == expected_parts and all(
                part["part_number"] == index + 1
                and part["size"] == min(FILM_PART_BYTES, upload.size_bytes - index * FILM_PART_BYTES)
                for index, part in enumerate(parts)
            )
            if not valid_layout:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=f"Upload incomplete or invalid: {len(parts)} of {expected_parts} parts, {received} of {upload.size_bytes} bytes",
                )
            storage.complete_multipart_upload(key, upload.storage_upload_id, parts)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "NoSuchUpload":
                raise
            if storage.object_size(key) != upload.size_bytes:
                raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="The completed film size does not match this upload.") from None
    except (BotoCoreError, ClientError, storage.StorageNotConfigured) as exc:
        raise _storage_error(exc) from exc

    upload.storage_upload_id = None
    upload.status = "processing"
    db.commit()
    db.refresh(upload)
    background_tasks.add_task(_process_upload_async, upload.id)
    return upload


@router.delete("/{upload_id}/upload", status_code=status.HTTP_204_NO_CONTENT)
def abort_film_upload(
    team_id: int,
    upload_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    film_upload_requests.lock_team(db, team_id, missing_detail="Upload not found")
    upload = _get_upload(db, team_id, upload_id, for_update=True)
    key = storage.key_from_storage_url(upload.storage_url)
    if upload.status != "uploading" or not upload.storage_upload_id or not key:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Upload is not in progress")
    try:
        try:
            storage.abort_multipart_upload(key, upload.storage_upload_id)
        except ClientError as exc:
            if exc.response.get("Error", {}).get("Code") != "NoSuchUpload":
                raise
            try:
                storage.object_size(key)
            except ClientError as head_exc:
                if head_exc.response.get("Error", {}).get("Code") not in {"404", "NoSuchKey", "NotFound"}:
                    raise
            else:
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail="Film object already exists; complete the upload to reconcile its state.",
                ) from None
    except (BotoCoreError, ClientError, storage.StorageNotConfigured) as exc:
        raise _storage_error(exc) from exc
    try:
        film_upload_requests.tombstone(db, upload)
        db.delete(upload)
        db.commit()
    except SQLAlchemyError as exc:
        db.rollback()
        sentry_sdk.capture_exception(exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Film upload cancellation could not be saved, try again",
        ) from exc
    return None


def _owned_analysis_keys(db: Session, upload: GameUpload) -> list[str]:
    key = storage.key_from_storage_url(upload.storage_url)
    if (
        not key
        or storage.to_storage_url(key) != upload.storage_url
        or not re.fullmatch(rf"teams/{upload.team_id}/film/[0-9a-f]{{32}}\.(mp4|mov)", key)
    ):
        return []
    stem = re.escape(key.rsplit(".", 1)[0])
    keys = []
    for url, suffix in ((upload.tracks_url, r"\.json\.gz"), (upload.events_url, r"\.events\.json")):
        candidate = storage.key_from_storage_url(url)
        if (
            not candidate
            or storage.to_storage_url(candidate) != url
            or not re.fullmatch(stem + r"\.tracks-[^/]+" + suffix, candidate)
        ):
            continue
        shared_upload = db.query(GameUpload.id).filter(
            GameUpload.id != upload.id,
            or_(
                GameUpload.storage_url.in_([upload.storage_url, url]),
                GameUpload.proxy_url == url,
                GameUpload.thumbnail_url == url,
                GameUpload.tracks_url == url,
                GameUpload.events_url == url,
            ),
        ).first()
        shared_clip = db.query(Clip.id).filter(
            or_(Clip.source_upload_id.is_(None), Clip.source_upload_id != upload.id),
            Clip.storage_url == url,
        ).first()
        if not shared_upload and not shared_clip:
            keys.append(candidate)
    return keys


@router.delete("/{upload_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_game_film(
    team_id: int,
    upload_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    film_upload_requests.lock_team(db, team_id, missing_detail="Upload not found")
    upload = _get_upload(db, team_id, upload_id, for_update=True)
    film_upload_requests.tombstone(db, upload)
    service = FilmProcessingService(db)
    job_ids = dict.fromkeys(
        job_id for job_id in (upload.import_job_id, upload.processing_job_id, upload.detection_job_id, upload.events_job_id)
        if job_id
    )
    for job_id in job_ids:
        try:
            service.cancel_job(job_id)
        except Exception as exc:
            sentry_sdk.capture_exception(exc)
    analysis_keys = _owned_analysis_keys(db, upload) if not upload.storage_upload_id else []
    # Remove any clips that were published from this upload so nothing points
    # at a file that is about to be deleted.
    linked_clips = (
        db.query(Clip)
        .filter(Clip.source_upload_id == upload.id)
        .all()
    )
    for clip in linked_clips:
        db.delete(clip)
    key = storage.key_from_storage_url(upload.storage_url)
    derived = [storage.key_from_storage_url(u) for u in (upload.proxy_url, upload.thumbnail_url)]
    try:
        if key and upload.storage_upload_id:
            storage.abort_multipart_upload(key, upload.storage_upload_id)
        for object_key in dict.fromkeys([key, *derived, *analysis_keys]):
            if object_key and not upload.storage_upload_id:
                storage.delete_object(object_key)
    except (BotoCoreError, ClientError) as exc:
        raise _storage_error(exc) from exc
    db.delete(upload)
    db.commit()
    return None


@router.get("/{upload_id}/playback", response_model=PlaybackUrl)
def get_film_playback_url(
    team_id: int,
    upload_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    """A short-lived signed link the <video> element can load directly from R2.
    Plays the 720p proxy once the worker has made it, the original until then."""
    upload = _get_upload(db, team_id, upload_id)
    key = storage.key_from_storage_url(upload.proxy_url) or storage.key_from_storage_url(upload.storage_url)
    if not key or upload.status == "uploading":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Film is not available for playback")
    try:
        url = storage.presign_download(key)
    except (BotoCoreError, ClientError, storage.StorageNotConfigured) as exc:
        raise _storage_error(exc) from exc
    return PlaybackUrl(url=url, expires_in=storage.PLAYBACK_URL_TTL_SECONDS)


@router.get("/{upload_id}/segments", response_model=list[FilmSegmentRead])
def list_segments(
    team_id: int,
    upload_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    _get_upload(db, team_id, upload_id)
    segments = (
        db.query(FilmSegment)
        .filter(FilmSegment.upload_id == upload_id)
        .order_by(FilmSegment.start_second.asc())
        .all()
    )
    return segments


@router.post("/{upload_id}/segments", response_model=FilmSegmentRead, status_code=status.HTTP_201_CREATED)
def create_segment(
    team_id: int,
    upload_id: int,
    payload: FilmSegmentCreate,
    db: Session = Depends(deps.get_db_session),
    current_user=Depends(deps.get_current_user),
    _membership=Depends(deps.require_team_membership),
):
    try:
        record, replay = film_segment_requests.reserve(
            db, current_user.id, team_id, upload_id, "create", payload.client_request_id,
            payload.model_dump(mode="json", exclude={"client_request_id"}),
        )
        if replay is not None:
            upload = _get_upload(db, team_id, upload_id)
            if not valid_film_range(replay.start_second, replay.end_second, upload.duration_seconds):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Segment must be within the film duration")
            return replay
        return _create_segment(db, team_id, upload_id, payload, current_user, record)
    except Exception:
        db.rollback()
        raise


def _create_segment(db, team_id, upload_id, payload, current_user, record):
    upload = _get_upload(db, team_id, upload_id)
    if payload.end_second <= payload.start_second:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="End must be after start")
    if not valid_film_range(payload.start_second, payload.end_second, upload.duration_seconds):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Segment must be within the film duration")
    segment = FilmSegment(
        upload_id=upload_id,
        start_second=payload.start_second,
        end_second=payload.end_second,
        label=payload.label,
        notes=payload.notes,
        created_by_id=current_user.id,
    )
    film_segment_requests.persist(db, record, segment, "create")
    return segment


@router.post("/{upload_id}/segments/{segment_id}/publish", response_model=ClipRead, status_code=status.HTTP_201_CREATED)
def publish_segment_as_clip(
    team_id: int,
    upload_id: int,
    segment_id: int,
    db: Session = Depends(deps.get_db_session),
    current_user=Depends(deps.get_current_user),
    _membership=Depends(deps.require_team_membership),
    payload: FilmSegmentPublish | None = None,
):
    try:
        record, replay = film_segment_requests.reserve(
            db, current_user.id, team_id, upload_id, "publish",
            payload.client_request_id if payload is not None else None, {"segment_id": segment_id},
        )
        if replay is not None:
            upload = _get_upload(db, team_id, upload_id)
            if not valid_film_range(replay.source_start_second, replay.source_end_second, upload.duration_seconds):
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Clip must be within the film duration")
            hydrate_clip_stats(db, replay)
            return replay
        return _publish_segment(db, team_id, upload_id, segment_id, current_user, record)
    except Exception:
        db.rollback()
        raise


def _publish_segment(db, team_id, upload_id, segment_id, current_user, record):
    upload = _get_upload(db, team_id, upload_id)
    segment = (
        db.query(FilmSegment)
        .filter(FilmSegment.id == segment_id, FilmSegment.upload_id == upload_id)
        .first()
    )
    if not segment:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Segment not found")
    if not valid_film_range(segment.start_second, segment.end_second, upload.duration_seconds):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Segment must be within the film duration")
    clip = Clip(
        team_id=team_id,
        title=segment.label or upload.title,
        notes=segment.notes,
        storage_url=upload.storage_url,
        status="published",
        uploaded_by_id=current_user.id,
        source_upload_id=upload.id,
        source_start_second=segment.start_second,
        source_end_second=segment.end_second,
        game_id=upload.game_id,
    )
    film_segment_requests.persist(db, record, clip, "publish")
    link_clip_to_possessions(db, clip)
    hydrate_clip_stats(db, clip)
    return clip


# --- Drafted shot events (the coach review screen) ---------------------------------


def _events_response(db: Session, upload: GameUpload) -> ShotEventsRead:
    events = (
        db.query(ShotEvent)
        .filter(ShotEvent.upload_id == upload.id, ShotEvent.type.in_(shot_events.VISIBLE_TYPES))
        .order_by(ShotEvent.t.asc(), ShotEvent.id.asc())
        .all()
    )
    coverage = shot_events.play_coverage(upload, events)
    status = shot_events.review_status(upload)
    box = shot_events.box_score(events, coverage)
    if status != "ready" and not upload.events_url and not events:
        for line in box.values():
            line.update(pts=None, point_coverage="unavailable", fg_value_coverage="unavailable")
    return ShotEventsRead(
        status=status,
        events=[e for e in events if e.type == shot_events.SHOT],
        plays=[e for e in events if shot_events.is_play(e)],
        has_plays=shot_events.has_plays(upload, events),
        play_coverage=coverage,
        box_score=box,
        teams_guessed=bool((upload.events_info or {}).get("teams_guessed")),
    )


def _get_event(db: Session, upload_id: int, event_id: int) -> ShotEvent:
    """A shot or play on this film. Hidden types (steals, assists) are never reachable."""
    event = (
        db.query(ShotEvent)
        .filter(ShotEvent.id == event_id, ShotEvent.upload_id == upload_id,
                ShotEvent.type.in_(shot_events.VISIBLE_TYPES))
        .first()
    )
    if not event:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Event not found")
    return event


def _event_read(event: ShotEvent) -> ShotEventRead | PlayEventRead:
    return PlayEventRead.model_validate(event) if shot_events.is_play(event) else ShotEventRead.model_validate(event)


def _check_event_time(upload: GameUpload, timestamp: float) -> None:
    try:
        shot_events.validate_event_time(upload, timestamp)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="Event time is beyond the film duration") from None


@router.get("/{upload_id}/events", response_model=ShotEventsRead)
def list_shot_events(
    team_id: int,
    upload_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    """AIM's drafted shots, team rebounds and turnovers for this film and the box score they add up to."""
    upload = _get_upload(db, team_id, upload_id)
    if upload.events_status == "running" and upload.events_job_id:
        FilmProcessingService(db).refresh_events(upload.id)
        db.refresh(upload)
    return _events_response(db, upload)


@router.patch("/{upload_id}/events/{event_id}", response_model=ShotEventRead | PlayEventRead)
def update_shot_event(
    team_id: int,
    upload_id: int,
    event_id: int,
    payload: ShotEventPatch,
    db: Session = Depends(deps.get_db_session),
    current_user=Depends(deps.get_current_user),
    _membership=Depends(deps.require_team_membership),
):
    """Fix a shot, or a rebound or turnover (team, time or status only; switching a rebound's
    team also switches offensive and defensive)."""
    upload = _get_upload(db, team_id, upload_id, for_update=True)
    event = _get_event(db, upload_id, event_id)
    patch = payload.model_dump(exclude_unset=True)
    if "t" in patch:
        _check_event_time(upload, patch["t"])
    if shot_events.is_play(event) and set(patch) - {"team", "t", "status"}:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                            detail="A rebound or turnover can only change its team, time or status")
    shot_events.apply_patch(event, patch, current_user.id)
    db.commit()
    db.refresh(event)
    return _event_read(event)


@router.post("/{upload_id}/events", response_model=ShotEventRead, status_code=status.HTTP_201_CREATED)
def add_shot_event(
    team_id: int,
    upload_id: int,
    payload: ShotEventCreate,
    db: Session = Depends(deps.get_db_session),
    current_user=Depends(deps.get_current_user),
    _membership=Depends(deps.require_team_membership),
):
    """A shot the model missed, added by the coach."""
    upload = _get_upload(db, team_id, upload_id, for_update=True)
    _check_event_time(upload, payload.t)
    record, replay = manual_event_requests.reserve(
        db, current_user.id, team_id, upload_id, "add_film_shot", payload.client_request_id,
        payload.model_dump(mode="json", exclude={"client_request_id"}),
    )
    if replay is not None:
        return replay
    event = ShotEvent(upload_id=upload_id, type="shot", confidence=1.0, status="fixed", original=None, point_value_source="manual",
                      updated_by_id=current_user.id, **payload.model_dump(exclude={"client_request_id"}))
    manual_event_requests.persist(db, record, event)
    return event


@router.post("/{upload_id}/plays", response_model=PlayEventRead, status_code=status.HTTP_201_CREATED)
def add_play_event(
    team_id: int,
    upload_id: int,
    payload: PlayEventCreate,
    db: Session = Depends(deps.get_db_session),
    current_user=Depends(deps.get_current_user),
    _membership=Depends(deps.require_team_membership),
):
    """A team rebound or turnover the model missed, added by the coach."""
    upload = _get_upload(db, team_id, upload_id, for_update=True)
    _check_event_time(upload, payload.t)
    record, replay = manual_event_requests.reserve(
        db, current_user.id, team_id, upload_id, "add_film_play", payload.client_request_id,
        payload.model_dump(mode="json", exclude={"client_request_id"}),
    )
    if replay is not None:
        return replay
    event = ShotEvent(upload_id=upload_id, type=payload.type, t=payload.t, team=payload.team,
                      shot_type=shot_events.PLAY_SHOT_TYPE, made=False, confidence=1.0, status="fixed",
                      original=None, updated_by_id=current_user.id)
    manual_event_requests.persist(db, record, event)
    return event


@router.post("/{upload_id}/events/swap-teams", response_model=ShotEventsRead)
def swap_shot_event_teams(
    team_id: int,
    upload_id: int,
    payload: EventTeamSwap | None = None,
    db: Session = Depends(deps.get_db_session),
    current_user=Depends(deps.get_current_user),
    _membership=Depends(deps.require_team_membership),
):
    """Flip Valley and Opponent on every shot, rebound and turnover, for when the jersey colors were guessed wrong."""
    upload = _get_upload(db, team_id, upload_id, for_update=True)
    record, replay = manual_event_requests.reserve(
        db, current_user.id, team_id, upload_id, "swap_event_teams",
        payload.client_request_id if payload else None, {},
    )
    if replay is not None:
        return _events_response(db, upload)
    shot_events.swap_teams(db, upload, current_user.id)
    db.commit()
    return _events_response(db, upload)


@router.post("/{upload_id}/events/rerun", response_model=ShotEventsRead, status_code=status.HTTP_202_ACCEPTED)
def rerun_shot_events(
    team_id: int,
    upload_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    """Explicitly recover missing/failed detection or redraft events from completed tracks.
    Reviewed event categories are retained by the existing result-loading rules."""
    upload = _get_upload(db, team_id, upload_id, for_update=True)
    service = FilmProcessingService(db)
    if not service.settings.detection_enabled:
        raise HTTPException(409, "Film analysis is not enabled. No analysis was started.")
    if (upload.status != "ready" or upload.storage_upload_id or upload.import_job_id
            or (upload.import_started_at is not None and not upload.size_bytes)
            or upload.processing_job_id):
        raise HTTPException(409, "Film intake and processing must finish before analysis can be retried.")
    if (not storage.key_from_storage_url(upload.storage_url)
            or not upload.storage_url.startswith(f"r2://{service.settings.r2_bucket}/")):
        raise HTTPException(409, "Film has no valid stored source for analysis.")
    if (upload.detection_status == "running" or upload.detection_job_id
            or upload.events_status == "running" or upload.events_job_id):
        raise HTTPException(409, "Film analysis is already in progress or has an unresolved worker.")
    if upload.detection_status == "done" and upload.tracks_url:
        if (not storage.key_from_storage_url(upload.tracks_url)
                or not upload.tracks_url.startswith(f"r2://{service.settings.r2_bucket}/")):
            raise HTTPException(409, "Film has no valid stored tracks for event analysis.")
        started = service.start_events(upload.id)
    elif upload.detection_status in {None, "pending", "error"}:
        started = service.start_detection(upload.id)
    else:
        raise HTTPException(409, "Player detection has no usable tracks. Contact support.")
    if not started:
        raise HTTPException(409, "Film analysis could not be claimed; refresh before retrying.")
    db.refresh(upload)
    return _events_response(db, upload)
