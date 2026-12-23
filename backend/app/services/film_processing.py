import math
import subprocess
from datetime import datetime, timedelta
from typing import Callable, Iterable, List

import httpx
import modal
import sentry_sdk
from botocore.exceptions import BotoCoreError, ClientError
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.core.config import deployment_environment, get_settings
from app.models.film_segment import FilmSegment
from app.models.game_upload import GameUpload
from app.schemas.worker_events import WorkerEventsResult
from app.schemas.worker_processing import DetectionWorkerResult, ProxyWorkerResult
from app.services import storage
from app.services.film_ranges import valid_film_range
from app.services.shot_events import load_events, validate_event_time


# A full game takes ~5 min on the worker. A job that hasn't finished well past
# that is stuck (Modal once left a job pending with no container running it);
# cancel it and retry, then give up with a clear error.
STUCK_AFTER = timedelta(minutes=45)
ORPHANED_PROCESSING_ERROR = (
    "Film processing stopped reporting progress and its worker cannot be identified. "
    "Contact support to confirm the worker has stopped before retrying. Your film and results are retained."
)
MAX_ATTEMPTS = 2
# Detection on a 60-minute game should take well under 30 min; the worker's own limit is 90.
DETECTION_STUCK_AFTER = timedelta(minutes=100)
# The event step takes a few minutes (it reads the film for rebounds and turnovers); the worker's limit is 25 min.
EVENTS_STUCK_AFTER = timedelta(minutes=30)


def _report_failure(operation: str, exc: Exception, upload_id: int | None = None) -> None:
    message = f"[FILM] {operation} failed ({type(exc).__name__})"
    if upload_id is not None:
        message += f" for upload {upload_id}"
    print(message)
    sentry_sdk.capture_message(message, level="error")


def _run_pending_jobs(db: Session, upload_ids: Iterable[tuple[int]], callback: Callable[[int], None],
                      operation: str) -> None:
    for (upload_id,) in upload_ids:
        try:
            callback(upload_id)
        except Exception as exc:
            db.rollback()
            _report_failure(operation, exc, upload_id)


class FilmProcessingService:
    """Turns a finished upload into playable, segmented film.

    The Modal worker (worker/film_worker.py) makes the 720p proxy, thumbnail
    and exact duration. `start` launches it; `refresh` collects the result and
    runs from both page polls and the background poller in app.main, so a
    finished job is picked up even when nobody has the page open.
    """

    def __init__(self, db: Session):
        self.db = db
        self.settings = get_settings()

    def start(self, upload_id: int) -> None:
        claimed = (
            self.db.query(GameUpload)
            .filter(
                GameUpload.id == upload_id,
                GameUpload.status == "processing",
                GameUpload.storage_upload_id.is_(None),
                GameUpload.processing_job_id.is_(None),
                GameUpload.processing_started_at.is_(None),
            )
            .update({
                GameUpload.processing_started_at: datetime.utcnow(),
                GameUpload.processing_attempts: GameUpload.processing_attempts + 1,
            }, synchronize_session=False)
        )
        if not claimed:
            self.db.rollback()
            return
        upload = self.db.query(GameUpload).populate_existing().filter(GameUpload.id == upload_id).one()
        key = storage.key_from_storage_url(upload.storage_url)
        if not key:
            self.db.rollback()
            return
        try:
            make_proxy = modal.Function.from_name(self.settings.modal_film_app, "make_proxy")
            call = make_proxy.spawn(key, environment=deployment_environment())
        except Exception as exc:  # Modal down or not configured: keep film usable without a proxy.
            _report_failure("Proxy dispatch", exc, upload.id)
            self.process_without_worker(upload.id)
            return
        upload.status = "processing"
        upload.processing_job_id = call.object_id
        upload.processing_error = None
        self.db.commit()

    def refresh(self, upload_id: int) -> None:
        """Collect a finished worker job, if there is one. Cheap when nothing is pending."""
        # skip_locked: a page poll and the background poller may race; one wins.
        upload = (
            self.db.query(GameUpload)
            .populate_existing()
            .filter(GameUpload.id == upload_id, GameUpload.status == "processing")
            .with_for_update(skip_locked=True)
            .first()
        )
        if not upload:
            self.db.rollback()
            return
        if not upload.processing_job_id:
            if (upload.processing_started_at is not None
                    and datetime.utcnow() - upload.processing_started_at > STUCK_AFTER):
                upload.status = "error"
                upload.processing_error = ORPHANED_PROCESSING_ERROR
                self.db.commit()
            else:
                self.db.rollback()
            return
        try:
            result = modal.FunctionCall.from_id(upload.processing_job_id).get(timeout=0)
        except TimeoutError:
            started = upload.processing_started_at
            if started and datetime.utcnow() - started > STUCK_AFTER:
                self._give_up_or_retry(upload)
            else:
                self.db.rollback()
            return
        except Exception as exc:
            _report_failure("Proxy collection", exc, upload.id)
            upload.status = "error"
            upload.processing_error = "Film processing failed. Please retry processing."
            upload.processing_job_id = None
            self.db.commit()
            return

        try:
            ProxyWorkerResult.model_validate(
                result, context={"source_key": storage.key_from_storage_url(upload.storage_url)},
            )
        except ValueError:
            upload.status = "error"
            upload.processing_error = "The film worker returned invalid data. Please retry processing."
            upload.processing_job_id = None
            self.db.commit()
            return
        upload.proxy_url = storage.to_storage_url(result["proxy_key"])
        upload.thumbnail_url = storage.to_storage_url(result["thumbnail_key"])
        upload.processing_job_id = None
        if upload.detection_status is None and self.settings.detection_enabled:
            upload.detection_status = "pending"
        self._finish(upload, result["duration_seconds"])
        print(f"[FILM] Upload {upload.id} processed: {result.get('timings_seconds')}")
        self.start_detection(upload.id)

    def start_detection(self, upload_id: int) -> bool:
        """Start player detection on the GPU. The film stays playable whatever happens here."""
        if not self.settings.detection_enabled:
            return False
        claimed = (
            self.db.query(GameUpload)
            .filter(
                GameUpload.id == upload_id,
                GameUpload.status == "ready",
                GameUpload.storage_upload_id.is_(None),
                GameUpload.import_job_id.is_(None),
                or_(GameUpload.import_started_at.is_(None), GameUpload.size_bytes > 0),
                GameUpload.processing_job_id.is_(None),
                GameUpload.events_job_id.is_(None),
                or_(GameUpload.events_status.is_(None), GameUpload.events_status != "running"),
                GameUpload.detection_job_id.is_(None),
                or_(GameUpload.detection_status.is_(None), GameUpload.detection_status.in_(("pending", "error"))),
            )
            .update({
                GameUpload.detection_status: "running",
                GameUpload.detection_started_at: datetime.utcnow(),
                GameUpload.detection_attempts: GameUpload.detection_attempts + 1,
            }, synchronize_session=False)
        )
        if not claimed:
            self.db.rollback()
            return False
        upload = self.db.query(GameUpload).populate_existing().filter(GameUpload.id == upload_id).one()
        key = storage.key_from_storage_url(upload.storage_url)
        if not key:
            self.db.rollback()
            return False
        try:
            detect = modal.Function.from_name(self.settings.modal_film_app, "detect_players")
            call = detect.spawn(key, environment=deployment_environment())
        except Exception as exc:
            _report_failure("Detection dispatch", exc, upload.id)
            upload.detection_status = "error"
            upload.detection_error = "Could not start player detection. Please retry processing."
            self.db.commit()
            return True
        upload.detection_status = "running"
        upload.detection_job_id = call.object_id
        upload.detection_error = None
        self.db.commit()
        return True

    def refresh_detection(self, upload_id: int) -> None:
        """Collect a finished detection job, if there is one."""
        upload = (
            self.db.query(GameUpload)
            .populate_existing()
            .filter(GameUpload.id == upload_id, GameUpload.detection_status == "running",
                    GameUpload.detection_job_id.isnot(None))
            .with_for_update(skip_locked=True)
            .first()
        )
        if not upload:
            self.db.rollback()
            return
        try:
            result = modal.FunctionCall.from_id(upload.detection_job_id).get(timeout=0)
        except TimeoutError:
            started = upload.detection_started_at
            if started and datetime.utcnow() - started > DETECTION_STUCK_AFTER:
                print(f"[DETECT] Job {upload.detection_job_id} for upload {upload.id} is stuck; cancelling")
                sentry_sdk.capture_message(f"Detection stuck for upload {upload.id}", level="warning")
                self.cancel_job(upload.detection_job_id)
                upload.detection_job_id = None
                if (upload.detection_attempts or 0) >= MAX_ATTEMPTS:
                    upload.detection_status = "error"
                    upload.detection_error = f"Detection did not finish after {MAX_ATTEMPTS} attempts."
                    self.db.commit()
                    return
                upload.detection_status = "pending"
                self.db.commit()
                self.start_detection(upload.id)
            else:
                self.db.rollback()
            return
        except Exception as exc:
            _report_failure("Detection collection", exc, upload.id)
            upload.detection_status = "error"
            upload.detection_error = "Player detection failed. Please retry processing."
            upload.detection_job_id = None
            self.db.commit()
            return
        try:
            DetectionWorkerResult.model_validate(
                result, context={"source_key": storage.key_from_storage_url(upload.storage_url)},
            )
        except ValueError:
            upload.detection_status = "error"
            upload.detection_error = "Player detection returned invalid data. Please retry processing."
            upload.detection_job_id = None
            self.db.commit()
            return
        upload.tracks_url = storage.to_storage_url(result["tracks_key"])
        upload.detection_model = result["model"]
        upload.detection_status = "done"
        upload.detection_job_id = None
        if upload.events_status != "running":
            upload.events_status = "pending"
        self.db.commit()
        print(f"[DETECT] Upload {upload.id}: {result['tracks']} tracks, {result.get('timings_seconds')}")
        self.start_events(upload.id)

    def start_events(self, upload_id: int) -> bool:
        """Draft shots, team rebounds and turnovers from the tracks (CPU, a few minutes). Also used to rerun on old uploads."""
        claimed = (
            self.db.query(GameUpload)
            .filter(
                GameUpload.id == upload_id,
                GameUpload.status == "ready",
                GameUpload.storage_upload_id.is_(None),
                GameUpload.import_job_id.is_(None),
                or_(GameUpload.import_started_at.is_(None), GameUpload.size_bytes > 0),
                GameUpload.processing_job_id.is_(None),
                GameUpload.detection_status == "done",
                GameUpload.detection_job_id.is_(None),
                GameUpload.events_job_id.is_(None),
                GameUpload.tracks_url.isnot(None),
                or_(GameUpload.events_status.is_(None), GameUpload.events_status != "running"),
            )
            .update({GameUpload.events_status: "running"}, synchronize_session=False)
        )
        if not claimed:
            self.db.rollback()
            return False
        upload = self.db.query(GameUpload).populate_existing().filter(GameUpload.id == upload_id).one()
        key = storage.key_from_storage_url(upload.tracks_url)
        if not key:
            self.db.rollback()
            return False
        try:
            make_events = modal.Function.from_name(self.settings.modal_film_app, "make_events")
            call = make_events.spawn(key, upload.valley_jersey, upload.opponent_jersey,
                                     film_key=storage.key_from_storage_url(upload.storage_url),
                                     environment=deployment_environment())
        except Exception as exc:
            _report_failure("Event dispatch", exc, upload.id)
            upload.events_status = "error"
            upload.events_error = "Could not start the event step. Please retry processing."
            self.db.commit()
            return True
        upload.events_status = "running"
        upload.events_job_id = call.object_id
        upload.events_error = None
        upload.events_started_at = datetime.utcnow()
        self.db.commit()
        return True

    def refresh_events(self, upload_id: int) -> None:
        """Collect a finished event job and store its shots."""
        upload = (
            self.db.query(GameUpload)
            .populate_existing()
            .filter(GameUpload.id == upload_id, GameUpload.events_status == "running",
                    GameUpload.events_job_id.isnot(None))
            .with_for_update(skip_locked=True)
            .first()
        )
        if not upload:
            self.db.rollback()
            return
        try:
            result = modal.FunctionCall.from_id(upload.events_job_id).get(timeout=0)
        except TimeoutError:
            started = upload.events_started_at
            if started and datetime.utcnow() - started > EVENTS_STUCK_AFTER:
                self.cancel_job(upload.events_job_id)
                upload.events_status = "error"
                upload.events_error = "The event step did not finish."
                upload.events_job_id = None
                self.db.commit()
            else:
                self.db.rollback()
            return
        except Exception as exc:
            _report_failure("Event collection", exc, upload.id)
            upload.events_status = "error"
            upload.events_error = "The event step failed. Please retry processing."
            upload.events_job_id = None
            self.db.commit()
            return
        try:
            validated = WorkerEventsResult.model_validate(
                result, context={
                    "tracks_key": storage.key_from_storage_url(upload.tracks_url),
                    "film_keys": {
                        key for reference in (upload.storage_url, upload.proxy_url)
                        if (key := storage.key_from_storage_url(reference)) is not None
                    },
                },
            )
            for event in validated.events:
                validate_event_time(upload, event.t)
        except ValueError:
            upload.events_status = "error"
            upload.events_error = "The event step returned invalid data. Please retry processing."
            upload.events_job_id = None
            self.db.commit()
            return
        count = load_events(self.db, upload, result)
        upload.events_url = storage.to_storage_url(result["events_key"])
        upload.events_status = "done"
        upload.events_job_id = None
        self.db.commit()
        print(f"[EVENTS] Upload {upload.id}: {count} shots stored, {result.get('timings_seconds')}")

    def cancel_job(self, job_id: str) -> None:
        try:
            modal.FunctionCall.from_id(job_id).cancel(terminate_containers=True)
        except Exception as exc:
            _report_failure("Worker cancellation", exc)

    def _give_up_or_retry(self, upload: GameUpload) -> None:
        print(f"[FILM] Job {upload.processing_job_id} for upload {upload.id} is stuck; cancelling")
        sentry_sdk.capture_message(f"Film job stuck for upload {upload.id} (attempt {upload.processing_attempts})", level="warning")
        self.cancel_job(upload.processing_job_id)
        upload.processing_job_id = None
        upload.processing_started_at = None
        if (upload.processing_attempts or 0) >= MAX_ATTEMPTS:
            upload.status = "error"
            upload.processing_error = f"Processing did not finish after {MAX_ATTEMPTS} attempts. Delete and re-upload, or contact support."
            self.db.commit()
            return
        self.db.commit()
        self.start(upload.id)

    def refresh_pending(self) -> None:
        from app.services.film_import import refresh_pending_imports

        undispatched = (
            self.db.query(GameUpload.id)
            .filter(
                GameUpload.status == "processing",
                GameUpload.storage_upload_id.is_(None),
                GameUpload.processing_job_id.is_(None),
                GameUpload.processing_started_at.is_(None),
            )
            .all()
        )
        _run_pending_jobs(self.db, undispatched, self.start, "Proxy dispatch poll")
        refresh_pending_imports(self.db)
        pending = (
            self.db.query(GameUpload.id)
            .filter(GameUpload.status == "processing")
            .all()
        )
        _run_pending_jobs(self.db, pending, self.refresh, "Proxy collection poll")
        waiting_detection = (
            self.db.query(GameUpload.id)
            .filter(GameUpload.status == "ready", GameUpload.detection_status == "pending",
                    GameUpload.detection_job_id.is_(None), GameUpload.storage_upload_id.is_(None))
            .all()
        )
        _run_pending_jobs(self.db, waiting_detection, self.start_detection, "Detection dispatch poll")
        detecting = (
            self.db.query(GameUpload.id)
            .filter(GameUpload.detection_status == "running", GameUpload.detection_job_id.isnot(None))
            .all()
        )
        _run_pending_jobs(self.db, detecting, self.refresh_detection, "Detection collection poll")
        waiting_events = (
            self.db.query(GameUpload.id)
            .filter(GameUpload.status == "ready", GameUpload.detection_status == "done",
                    GameUpload.tracks_url.isnot(None), GameUpload.events_status == "pending",
                    GameUpload.events_job_id.is_(None))
            .all()
        )
        _run_pending_jobs(self.db, waiting_events, self.start_events, "Event dispatch poll")
        drafting = (
            self.db.query(GameUpload.id)
            .filter(GameUpload.events_status == "running", GameUpload.events_job_id.isnot(None))
            .all()
        )
        _run_pending_jobs(self.db, drafting, self.refresh_events, "Event collection poll")

    def process_without_worker(self, upload_id: int) -> None:
        """Fallback when the worker can't run: duration via ffprobe, no proxy."""
        upload = self.db.query(GameUpload).filter(GameUpload.id == upload_id).first()
        if not upload or not upload.storage_url:
            return
        upload.status = "processing"
        self.db.commit()
        self._finish(upload, self._probe_duration(upload.storage_url))

    def _finish(self, upload: GameUpload, duration: float | None) -> None:
        try:
            if duration is not None:
                upload.duration_seconds = int(duration)
            existing_segments = (
                self.db.query(FilmSegment)
                .filter(FilmSegment.upload_id == upload.id)
                .count()
            )
            if existing_segments == 0 and duration and duration > 0:
                segments = self._fetch_model_segments(upload) or self._suggest_segments(duration)
                for segment in segments:
                    self.db.add(
                        FilmSegment(
                            upload_id=upload.id,
                            start_second=segment["start"],
                            end_second=segment["end"],
                            label=segment.get("label"),
                            notes=segment.get("notes"),
                        )
                    )
            upload.status = "ready"
        except Exception:
            upload.status = "error"
            upload.processing_error = "Could not finalize film processing. Please retry processing."
            raise
        finally:
            self.db.commit()

    def _fetch_model_segments(self, upload: GameUpload) -> List[dict]:
        """Try to fetch model-generated segments from a gateway. Returns [] on failure."""
        if not self.settings.model_gateway_url:
            return []
        payload = {
            "upload_id": upload.id,
            "storage_url": upload.storage_url,
            "duration_seconds": upload.duration_seconds,
            "game_id": upload.game_id,
            "title": upload.title,
        }
        headers = {}
        if self.settings.model_gateway_token:
            headers["Authorization"] = f"Bearer {self.settings.model_gateway_token}"
        try:
            response = httpx.post(
                self.settings.model_gateway_url,
                json=payload,
                headers=headers,
                timeout=20,
            )
            response.raise_for_status()
            data = response.json()
            if not isinstance(data, dict) or not isinstance(data.get("segments", []), list):
                raise ValueError("Model segment response must contain a segment list")
            normalized = []
            for segment in data.get("segments", []):
                if not isinstance(segment, dict):
                    raise ValueError("Model segments must be objects")
                raw_start = segment.get("start_second", segment.get("start"))
                raw_end = segment.get("end_second", segment.get("end"))
                if any(isinstance(value, bool) or not isinstance(value, (int, float, str))
                       for value in (raw_start, raw_end)):
                    raise ValueError("Model segment bounds must be numeric")
                if any(isinstance(value, (int, float)) and value < 0 for value in (raw_start, raw_end)):
                    raise ValueError("Model segment bounds cannot be negative")
                start, end = int(raw_start), int(raw_end)
                if not valid_film_range(start, end, upload.duration_seconds):
                    raise ValueError("Model segment bounds are outside the film")
                if any(segment.get(field) is not None and not isinstance(segment[field], str)
                       for field in ("label", "notes")):
                    raise ValueError("Model segment metadata must be text")
                normalized.append({"start": start, "end": end, "label": segment.get("label"),
                                   "notes": segment.get("notes")})
        except (httpx.HTTPError, ValueError, TypeError, OverflowError) as exc:
            _report_failure("Model gateway", exc, upload.id)
            return []
        return normalized

    def _probe_duration(self, storage_url: str) -> float | None:
        """Read the video duration with ffprobe, straight from R2 via a signed link.

        Only used when the Modal worker can't run. Returns None when ffprobe
        is missing (as on Render) or the file can't be read.
        """
        key = storage.key_from_storage_url(storage_url)
        if not key:
            return None
        try:
            source = storage.presign_download(key, ttl_seconds=15 * 60)
            result = subprocess.run(
                [
                    "ffprobe",
                    "-v",
                    "error",
                    "-show_entries",
                    "format=duration",
                    "-of",
                    "default=noprint_wrappers=1:nokey=1",
                    source,
                ],
                capture_output=True,
                text=True,
                check=True,
                timeout=120,
            )
            return float(result.stdout.strip())
        except FileNotFoundError:
            print("[FILM] ffprobe is not installed; duration unknown")
            return None
        except (subprocess.SubprocessError, ValueError, BotoCoreError, ClientError, storage.StorageNotConfigured) as exc:
            _report_failure("Duration probe", exc)
            return None

    def _suggest_segments(self, duration: float) -> List[dict]:
        """Create evenly spaced placeholder segments."""
        if duration <= 0:
            return []
        if duration < 8:
            total_segments = 1
        elif duration < 24:
            total_segments = 2
        elif duration < 60:
            total_segments = 3
        else:
            total_segments = min(6, math.ceil(duration / 25))
        segment_length = duration / total_segments
        segment_length = max(5, min(segment_length, 25))

        suggestions = []
        current = 0.0
        index = 1
        while current < duration and index <= total_segments:
            end = min(duration, current + segment_length)
            if end - current < 2:
                break
            suggestions.append(
                {
                    "start": int(current),
                    "end": int(end),
                    "label": f"Suggested segment {index}",
                    "notes": "Auto-generated by AIM.",
                }
            )
            current = end
            index += 1
        return suggestions
