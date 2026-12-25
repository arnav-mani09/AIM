from pydantic import BaseModel, ConfigDict, Field


class FilmGamePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    game_id: int | None = Field(..., strict=True)
