from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field

from app.services.film_ranges import MAX_FILM_SECOND


class FilmSegmentBase(BaseModel):
    start_second: int
    end_second: int
    label: str | None = None
    confidence: int | None = None
    notes: str | None = None


class FilmSegmentRead(FilmSegmentBase):
    id: int
    upload_id: int
    created_at: datetime

    class Config:
        from_attributes = True


class FilmSegmentCreate(BaseModel):
    client_request_id: UUID | None = None
    start_second: int = Field(strict=True, ge=0, le=MAX_FILM_SECOND)
    end_second: int = Field(strict=True, ge=0, le=MAX_FILM_SECOND)
    label: str | None = None
    notes: str | None = None


class FilmSegmentPublish(BaseModel):
    client_request_id: UUID | None = None
