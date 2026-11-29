from fastapi import APIRouter, Depends, Query

from app.api import deps
from app.schemas.stats import GameStats
from app.services.stats import StatsService

router = APIRouter(prefix="/stats", tags=["stats"])


@router.get("/game", response_model=GameStats)
def read_game_stats(
    team_id: int,
    matchup: str | None = Query(default=None),
    stats_service: StatsService = Depends(StatsService.as_dependency),
    _membership=Depends(deps.require_team_membership),
):
    return stats_service.get_stats(team_id=team_id, matchup=matchup)
