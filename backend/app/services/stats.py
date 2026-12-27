from collections import Counter

from fastapi import Depends, HTTPException
from sqlalchemy import or_
from sqlalchemy.orm import Session

from app.api.deps import get_db_session
from app.models.game import Game
from app.models.player import Player
from app.models.possession import Possession
from app.schemas.stats import GameStats, GameSummary, PlayerInsight
from app.services.possession_scope import team_possession_scope


class StatsService:
    def __init__(self, db: Session):
        self.db = db

    def get_stats(self, *, team_id: int, matchup: str | None = None) -> GameStats:
        query = self.db.query(Game).filter(
            or_(Game.home_team_id == team_id, Game.away_team_id == team_id),
        ).order_by(Game.scheduled_at.desc(), Game.id.desc())
        if matchup:
            query = query.filter(Game.matchup == matchup)
        game = query.first()
        if not game:
            raise HTTPException(status_code=404, detail="Game not found")

        possessions = (
            self.db.query(Possession)
            .outerjoin(Player, Possession.player_id == Player.id)
            .filter(
                Possession.game_id == game.id,
                team_possession_scope(team_id),
                Possession.review_status == "confirmed",
            )
            .all()
        )

        player_counts: Counter[int] = Counter()
        players = {}
        for poss in possessions:
            if poss.player:
                player_counts[poss.player.id] += 1
                players[poss.player.id] = poss.player

        insights = [
            PlayerInsight(
                player=players[player_id].name,
                player_id=player_id,
                jersey_number=players[player_id].jersey_number,
                label="Recorded events",
                detail=f"Involved in {count} recorded confirmed events; not a full-game usage estimate",
            )
            for player_id, count in player_counts.most_common(4)
        ]

        shots = [possession for possession in possessions if possession.shot_made is not None]
        effective_fg = None
        if shots and all(shot.shot_value in (2, 3) for shot in shots):
            makes = sum(shot.shot_made for shot in shots)
            three_point_makes = sum(shot.shot_made and shot.shot_value == 3 for shot in shots)
            effective_fg = round(100 * (makes + 0.5 * three_point_makes) / len(shots), 1)

        return GameStats(
            game_id=game.id,
            team_id=team_id,
            recorded_event_count=len(possessions),
            recorded_shot_attempts=len(shots),
            matchup=game.matchup,
            possession=[],
            insights=insights,
            summary=GameSummary(effective_fg=effective_fg),
        )

    @staticmethod
    def as_dependency(db: Session = Depends(get_db_session)):
        return StatsService(db)
