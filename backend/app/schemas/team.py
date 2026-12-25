from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, Field, StringConstraints


class TeamBase(BaseModel):
    name: str
    level: str | None = None
    season_label: str | None = None


class TeamCreate(TeamBase):
    client_request_id: UUID | None = None


class TeamRead(TeamBase):
    id: int
    created_at: datetime

    class Config:
        from_attributes = True


class TeamMembershipRead(BaseModel):
    id: int
    role: str
    can_manage_roster: bool = False
    joined_at: datetime
    team: TeamRead

    class Config:
        from_attributes = True


class TeamInviteCreate(BaseModel):
    role: Literal["member", "coach", "admin"] | None = None
    expires_in_hours: Annotated[int, Field(strict=True, gt=0)] | None = None
    max_uses: Annotated[int, Field(strict=True, gt=0, le=2147483647)] | None = None


class TeamInviteRead(BaseModel):
    id: int
    code: str
    role: str
    expires_at: datetime | None = None
    max_uses: int | None = None
    uses: int

    class Config:
        from_attributes = True


class TeamJoinRequest(BaseModel):
    code: Annotated[str, StringConstraints(
        strip_whitespace=True, to_upper=True, min_length=1, max_length=128,
        pattern=r"^[A-Za-z0-9_-]+$",
    )]
