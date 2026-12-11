"""Season view: every film whose shots are ready, with each game's box score, the season
totals and all the shots for a season shot chart, in one call instead of one per film.

Team rebounds and turnovers add up independently over films with category coverage.
Coverage describes extraction or observations, not accuracy."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api import deps
from app.models.game_upload import GameUpload
from app.models.shot_event import ShotEvent
from app.schemas.season import SeasonGame, SeasonShot, SeasonSummary
from app.schemas.shot_event import ShotEventRead
from app.services import shot_events
from app.services.point_values import summary_from_counts

router = APIRouter(prefix="/teams/{team_id}/season", tags=["season"])

LINE_KEYS = ("fgm", "fga", "fg2m", "fg2a", "fg3m", "fg3a", "ftm", "fta", "fg_unknown_a", "fg_unknown_m")
PLAY_KEYS = ("oreb", "dreb", "reb", "to")


@router.get("", response_model=SeasonSummary)
def read_season(
    team_id: int,
    db: Session = Depends(deps.get_db_session),
    _membership=Depends(deps.require_team_membership),
):
    uploads = (
        db.query(GameUpload)
        .filter(GameUpload.team_id == team_id)
        .order_by(GameUpload.uploaded_at.desc(), GameUpload.id.desc())
        .all()
    )
    ready = [u for u in uploads if shot_events.review_status(u) == "ready"]
    pending = sum(1 for u in uploads if shot_events.review_status(u) == "pending")

    events_by_upload: dict[int, list[ShotEvent]] = {u.id: [] for u in ready}
    if ready:
        rows = (
            db.query(ShotEvent)
            .filter(ShotEvent.upload_id.in_(list(events_by_upload)),
                    ShotEvent.type.in_(shot_events.VISIBLE_TYPES))
            .order_by(ShotEvent.t.asc(), ShotEvent.id.asc())
            .all()
        )
        for e in rows:
            events_by_upload[e.upload_id].append(e)

    totals = {team: {**dict.fromkeys(LINE_KEYS, 0), **dict.fromkeys(PLAY_KEYS)} for team in ("valley", "opponent")}
    for line in totals.values():
        for key in ("point_coverage_games", "fg_value_coverage_games"):
            line[key] = dict.fromkeys(("complete", "partial", "unavailable"), 0)
    games, shots = [], []
    plays_games = 0
    category_counts = {
        category: dict.fromkeys(("complete", "partial", "unavailable"), 0)
        for category in ("rebounds", "turnovers")
    }
    for u in ready:
        events = events_by_upload[u.id]
        coverage = shot_events.play_coverage(u, events)
        plays_known = shot_events.has_plays(u, events)
        plays_games += plays_known
        for category, state in coverage.items():
            category_counts[category][state] += 1
        box = shot_events.box_score(events, coverage)
        for team, line in box.items():
            for key in ("point_coverage", "fg_value_coverage"):
                totals[team][f"{key}_games"][line[key]] += 1
            for k in LINE_KEYS:
                totals[team][k] += line[k]
            for k in PLAY_KEYS:
                if line[k] is not None:
                    totals[team][k] = (totals[team][k] or 0) + line[k]
        counted = [e for e in events if e.status != "deleted" and e.type == shot_events.SHOT]
        games.append(SeasonGame(
            upload_id=u.id,
            title=u.title,
            uploaded_at=u.uploaded_at,
            game_id=u.game_id,
            game_matchup=u.game.matchup if u.game else None,
            game_scheduled_at=u.game.scheduled_at if u.game else None,
            shots=len(counted),
            reviewed=sum(1 for e in events if e.status != "draft" and e.type == shot_events.SHOT),
            has_plays=plays_known,
            play_coverage=coverage,
            box_score=box,
        ))
        shots.extend(
            SeasonShot(**ShotEventRead.model_validate(e).model_dump(), upload_id=u.id) for e in counted
        )
    for line in totals.values():
        line.update(summary_from_counts(line))
        if not ready:
            line.update(pts=None, point_coverage="unavailable", fg_value_coverage="unavailable")
    return SeasonSummary(
        games=games, totals=totals, pending=pending, shots=shots,
        plays_games=plays_games, play_coverage=category_counts,
    )
