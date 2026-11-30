from typing import Literal

from pydantic import BaseModel, Field, model_validator


class WorkerEventDetail(BaseModel):
    court_x: float | None = Field(default=None, strict=True, allow_inf_nan=False)
    court_y: float | None = Field(default=None, strict=True, allow_inf_nan=False)
    zone: str | None = None


class WorkerEvent(BaseModel):
    type: Literal["shot", "oreb", "dreb", "to", "ast", "stl"] = "shot"
    t: float = Field(strict=True, ge=0, allow_inf_nan=False)
    team: Literal["valley", "opponent"]
    shot_type: Literal["fg2", "fg3", "ft", "none"] | None = None
    made: bool | None = Field(default=None, strict=True)
    confidence: float = Field(strict=True, ge=0, le=1, allow_inf_nan=False)
    player_number: int | None = Field(default=None, strict=True)
    detail: WorkerEventDetail | None = None

    @model_validator(mode="after")
    def consistent_call(self):
        if self.type == "shot":
            if self.shot_type not in ("fg2", "fg3", "ft") or self.made is None:
                raise ValueError("Shots require an explicit kind and outcome")
        elif self.shot_type not in (None, "none") or self.made not in (None, False):
            raise ValueError("Non-shot events cannot carry a shooting call")
        return self


class WorkerEventsPayload(BaseModel):
    events: list[WorkerEvent] = Field(strict=True)


class WorkerEventsResult(WorkerEventsPayload):
    events_key: str = Field(strict=True, min_length=1)
