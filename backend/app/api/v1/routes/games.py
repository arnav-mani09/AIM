from datetime import datetime
import hashlib
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api import deps
from app.models.game import Game
from app.models.game_creation_request import GameCreationRequest
from app.models.player import Player
from app.models.possession import Possession
from app.schemas.game import GameCreate, GameRead
from app.schemas.possession import PossessionCreate, PossessionRead, PossessionUpdate
from app.schemas.shot_chart import ShotChart
from app.services.game_matching import link_uploads_to_game
from app.services.film_ranges import valid_optional_film_range
from app.services.shot_chart import ShotChartService
from app.services.possession_scope import team_possession_scope
from app.services import manual_event_requests

router = APIRouter(prefix="/teams/{team_id}/games", tags=["games"])


def _get_team_game(db: Session, team_id: int, game_id: int) -> Game:
    game = (
        db.query(Game)
        .filter(
            Game.id == game_id,
            or_(Game.home_team_id == team_id, Game.away_team_id == team_id),
        )
        .first()
    )
    if not game:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Game not found")
    return game


def _default_label(payload: PossessionCreate) -> str:
    if payload.label:
        return payload.label
    if payload.shot_made is not None:
        result = "Made" if payload.shot_made else "Missed"
        return f"{result} {payload.shot_value}pt ({payload.shot_zone})"
    return "Possession"


def _game_read(game: Game, team_id: int) -> GameRead:
    uploads = [upload.id for upload in game.uploads if upload.team_id == team_id]
    return GameRead(
        id=game.id, matchup=game.matchup, scheduled_at=game.scheduled_at,
        location=game.location, home_team_id=game.home_team_id,
        away_team_id=game.away_team_id,
        primary_upload_id=min(uploads) if uploads else None,
    )


@router.post("", response_model=GameRead, status_code=status.HTTP_201_CREATED)
def create_game(
    team_id: int,
    payload: GameCreate,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
    current_user=Depends(deps.get_current_user),
):
    record = None
    if payload.client_request_id is not None:
        request_id = str(payload.client_request_id)
        fingerprint = hashlib.sha256(json.dumps(
            payload.model_dump(mode="json", exclude={"client_request_id"}),
            sort_keys=True, separators=(",", ":"), ensure_ascii=True,
        ).encode("utf-8")).hexdigest()
        record = GameCreationRequest(
            created_by_id=current_user.id, team_id=team_id,
            client_request_id=request_id, fingerprint=fingerprint,
        )
        db.add(record)
        try:
            db.flush()
        except IntegrityError:
            db.rollback()
            existing = db.get(GameCreationRequest, (current_user.id, team_id, request_id))
            if existing is None:
                raise
            if existing.fingerprint != fingerprint:
                raise HTTPException(409, "client_request_id was already used for a different game")
            game = db.get(Game, existing.game_id) if existing.game_id is not None else None
            if game is None:
                raise HTTPException(409, "This game creation request no longer has a game. Use a new client_request_id.")
            return _game_read(game, team_id)
    game = Game(
        matchup=payload.matchup,
        scheduled_at=payload.scheduled_at,
        location=payload.location,
        home_team_id=team_id,
    )
    db.add(game)
    try:
        if record is not None:
            db.flush()
            record.game_id = game.id
        db.commit()
    except Exception:
        db.rollback()
        raise
    db.refresh(game)
    link_uploads_to_game(db, game)
    return _game_read(game, team_id)


@router.get("", response_model=list[GameRead])
def list_games(
    team_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    games = (
        db.query(Game)
        .filter(or_(Game.home_team_id == team_id, Game.away_team_id == team_id))
        .order_by(Game.scheduled_at.desc())
        .all()
    )
    return [_game_read(game, team_id) for game in games]


@router.get("/{game_id}", response_model=GameRead)
def get_game(
    team_id: int,
    game_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    return _game_read(_get_team_game(db, team_id, game_id), team_id)


@router.get("/{game_id}/possessions", response_model=list[PossessionRead])
def list_possessions(
    team_id: int,
    game_id: int,
    review_status: str | None = Query(default=None),
    shot_only: bool = Query(default=False),
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    game = _get_team_game(db, team_id, game_id)
    query = (
        db.query(Possession)
        .outerjoin(Player, Possession.player_id == Player.id)
        .filter(Possession.game_id == game.id, team_possession_scope(team_id))
    )
    if review_status:
        query = query.filter(Possession.review_status == review_status)
    if shot_only:
        query = query.filter(Possession.shot_made.is_not(None))
    return query.order_by(Possession.created_at.desc()).all()


@router.post("/{game_id}/possessions", response_model=PossessionRead, status_code=status.HTTP_201_CREATED)
def create_possession(
    team_id: int,
    game_id: int,
    payload: PossessionCreate,
    db: Session = Depends(deps.get_db_session),
    current_user=Depends(deps.get_current_user),
    _membership=Depends(deps.require_team_membership),
):
    game = _get_team_game(db, team_id, game_id)
    if payload.player_id is not None:
        player = (
            db.query(Player)
            .filter(Player.id == payload.player_id, Player.team_id == team_id)
            .first()
        )
        if not player:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Player is not on this team")

    record, replay = manual_event_requests.reserve(
        db, current_user.id, team_id, game_id, "create_possession", payload.client_request_id,
        payload.model_dump(mode="json", exclude={"client_request_id"}),
    )
    if replay is not None:
        return replay
    possession = Possession(
        game_id=game.id,
        team_id=team_id,
        player_id=payload.player_id,
        label=_default_label(payload),
        outcome=payload.outcome,
        shot_made=payload.shot_made,
        shot_zone=payload.shot_zone,
        shot_x=payload.shot_x,
        shot_y=payload.shot_y,
        shot_value=payload.shot_value,
        video_start_second=payload.video_start_second,
        video_end_second=payload.video_end_second,
        source="manual",
        review_status="confirmed",
        created_by_id=current_user.id,
    )
    manual_event_requests.persist(db, record, possession)
    return possession


@router.patch("/{game_id}/possessions/{possession_id}", response_model=PossessionRead)
def update_possession(
    team_id: int,
    game_id: int,
    possession_id: int,
    payload: PossessionUpdate,
    db: Session = Depends(deps.get_db_session),
    current_user=Depends(deps.get_current_user),
    membership=Depends(deps.require_team_membership),
):
    game = _get_team_game(db, team_id, game_id)
    possession = (
        db.query(Possession)
        .outerjoin(Player, Possession.player_id == Player.id)
        .filter(
            Possession.id == possession_id,
            Possession.game_id == game.id,
            team_possession_scope(team_id),
        )
        .first()
    )
    if not possession:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Possession not found")

    data = payload.model_dump(exclude_unset=True)
    if {"video_start_second", "video_end_second"}.intersection(data) and not valid_optional_film_range(
        data.get("video_start_second", possession.video_start_second),
        data.get("video_end_second", possession.video_end_second),
    ):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Video timestamps must be nonnegative whole seconds within range, with end after start",
        )
    if data.get("shot_made", possession.shot_made) is not None:
        if data.get("shot_zone", possession.shot_zone) is None and (
            "shot_zone" in data or "shot_made" in data
        ):
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail="shot_zone is required when logging a shot attempt",
            )
    if "player_id" in data and data["player_id"] is not None:
        player = db.query(Player).filter(Player.id == data["player_id"], Player.team_id == team_id).first()
        if not player:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Player is not on this team")
    if data.get("shot_made", possession.shot_made) is not None and data.get("player_id", possession.player_id) is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="player_id is required when logging a shot attempt",
        )
    review_status = data.pop("review_status", None)
    if review_status is not None and membership.role not in {"coach", "admin"}:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only coaches can confirm/reject shots")

    if "player_id" in data and data["player_id"] is None and possession.team_id is None:
        possession.team_id = team_id
    for field, value in data.items():
        setattr(possession, field, value)

    if review_status is not None:
        possession.review_status = review_status
        possession.reviewed_by_id = current_user.id
        possession.reviewed_at = datetime.utcnow()

    db.commit()
    db.refresh(possession)
    return possession


@router.delete("/{game_id}/possessions/{possession_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_possession(
    team_id: int,
    game_id: int,
    possession_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    game = _get_team_game(db, team_id, game_id)
    possession = (
        db.query(Possession)
        .outerjoin(Player, Possession.player_id == Player.id)
        .filter(Possession.id == possession_id, Possession.game_id == game.id, team_possession_scope(team_id))
        .first()
    )
    if not possession:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Possession not found")
    db.delete(possession)
    db.commit()
    return None


@router.get("/{game_id}/shot-chart", response_model=ShotChart)
def get_shot_chart(
    team_id: int,
    game_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    _get_team_game(db, team_id, game_id)
    return ShotChartService(db).get_team_shot_chart(team_id, game_id)
