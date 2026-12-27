from collections import Counter
from typing import List

from sqlalchemy import and_, case, or_
from sqlalchemy.orm import Session

from app.models.clip import Clip
from app.models.clip_possession_link import ClipPossessionLink
from app.models.game import Game
from app.models.game_upload import GameUpload
from app.models.player import Player
from app.models.possession import Possession
from app.models.team import Team
from app.services.film_ranges import valid_film_range


def get_clip_game(db: Session, clip: Clip) -> Game | None:
    """Resolve only an explicit game in which the clip's team participates."""
    if clip.team_id is None or clip.game_id is None:
        return None
    return (
        db.query(Game)
        .filter(Game.id == clip.game_id)
        .filter((Game.home_team_id == clip.team_id) | (Game.away_team_id == clip.team_id))
        .first()
    )


def get_clip_source(db: Session, clip: Clip) -> GameUpload | None:
    """Resolve an owned source without contradicting an explicit clip game."""
    if clip.team_id is None or clip.source_upload_id is None:
        return None
    source = (
        db.query(GameUpload)
        .filter(
            GameUpload.id == clip.source_upload_id,
            GameUpload.team_id == clip.team_id,
        )
        .first()
    )
    if source is None or (clip.game_id is not None and source.game_id != clip.game_id):
        return None
    if source.game_id is not None:
        game = db.query(Game).filter(
            Game.id == source.game_id,
            (Game.home_team_id == clip.team_id) | (Game.away_team_id == clip.team_id),
        ).first()
        if game is None:
            return None
    return source


def _stats_game_id(db: Session, clip: Clip) -> int | None:
    if clip.source_upload_id is not None:
        source = get_clip_source(db, clip)
        if source is None or not valid_film_range(
            clip.source_start_second, clip.source_end_second, source.duration_seconds,
        ):
            return None
        return source.game_id
    if not valid_film_range(clip.source_start_second, clip.source_end_second):
        return None
    game = get_clip_game(db, clip)
    if game is None:
        return None
    return game.id


def link_clip_to_possessions(db: Session, clip: Clip) -> None:
    """Replace links with overlaps in the clip's authorized, source-consistent game."""
    game_id = _stats_game_id(db, clip)
    matches: List[Possession] = []
    if (
        game_id is not None
        and clip.source_start_second is not None
        and clip.source_end_second is not None
        and 0 <= clip.source_start_second < clip.source_end_second
    ):
        matches = (
            db.query(Possession)
            .filter(Possession.game_id == game_id)
            .filter(Possession.review_status != "rejected")
            .filter(Possession.video_start_second.isnot(None))
            .filter(Possession.video_end_second.isnot(None))
            .filter(Possession.video_start_second >= 0)
            .filter(Possession.video_end_second > Possession.video_start_second)
            .filter(Possession.video_end_second > clip.source_start_second)
            .filter(Possession.video_start_second < clip.source_end_second)
            .all()
        )

    db.query(ClipPossessionLink).filter(ClipPossessionLink.clip_id == clip.id).delete()
    for possession in matches:
        db.add(ClipPossessionLink(clip_id=clip.id, possession_id=possession.id))
    db.commit()


def hydrate_clip_stats(db: Session, clip: Clip) -> Clip:
    """Read current authorized overlaps, independent of publication-time links."""
    clip.possession_context = []
    clip.stats_summary = None
    game_id = _stats_game_id(db, clip)
    if game_id is None:
        return clip
    rows = (
        db.query(
            Possession.id.label("possession_id"),
            Possession.label,
            Possession.outcome,
            Possession.review_status,
            Possession.video_start_second,
            Possession.video_end_second,
            Player.id.label("player_id"),
            Player.team_id.label("player_team_id"),
            Player.name.label("player_name"),
            Player.jersey_number,
            Team.name.label("team_name"),
        )
        .select_from(Possession)
        .join(Game, Possession.game_id == Game.id)
        .outerjoin(Player, and_(
            Possession.player_id == Player.id,
            or_(Player.team_id == Game.home_team_id, Player.team_id == Game.away_team_id),
            or_(Possession.team_id.is_(None), Possession.team_id == Player.team_id),
        ))
        .outerjoin(Team, and_(
            Team.id == case((Possession.player_id.is_(None), Possession.team_id), else_=Player.team_id),
            or_(Team.id == Game.home_team_id, Team.id == Game.away_team_id),
        ))
        .filter(Possession.game_id == game_id)
        .filter(Possession.review_status != "rejected")
        .filter(Possession.video_start_second >= 0)
        .filter(Possession.video_end_second > Possession.video_start_second)
        .filter(Possession.video_end_second > clip.source_start_second)
        .filter(Possession.video_start_second < clip.source_end_second)
        .all()
    )

    contexts = []
    player_counts: Counter[int] = Counter()
    player_details = {}
    for row in rows:
        player_name = row.player_name
        contexts.append(
            {
                "possession_id": row.possession_id,
                "label": row.label,
                "outcome": row.outcome,
                "review_status": row.review_status,
                "player": player_name,
                "team": row.team_name,
                "start_second": row.video_start_second,
                "end_second": row.video_end_second,
            }
        )
        if row.player_id is not None and player_name:
            player_counts[row.player_id] += 1
            player_details[row.player_id] = {
                "player_id": row.player_id,
                "team_id": row.player_team_id,
                "player": player_name,
                "team": row.team_name,
                "jersey_number": row.jersey_number,
            }

    clip.possession_context = contexts
    if contexts:
        clip.stats_summary = {
            "total_possessions": len(contexts),
            "players": [
                dict(player_details[player_id], touches=count)
                for player_id, count in player_counts.most_common(4)
            ],
        }
    else:
        clip.stats_summary = None

    return clip
