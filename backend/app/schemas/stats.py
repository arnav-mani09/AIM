from typing import Literal

from pydantic import BaseModel


class PossessionSplit(BaseModel):
    team: str
    percentage: int


class PlayerInsight(BaseModel):
    player: str
    player_id: int | None = None
    jersey_number: str | None = None
    label: str
    detail: str


class GameSummary(BaseModel):
    offensive_rating: float | None = None
    effective_fg: float | None = None
    turnover_rate: float | None = None


class GameStats(BaseModel):
    game_id: int
    team_id: int
    scope: Literal["recorded_confirmed_events"] = "recorded_confirmed_events"
    recorded_event_count: int
    recorded_shot_attempts: int
    matchup: str
    possession: list[PossessionSplit]
    insights: list[PlayerInsight]
    summary: GameSummary

    class Config:
        from_attributes = True
