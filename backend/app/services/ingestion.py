import csv
from datetime import datetime
from decimal import Decimal, InvalidOperation
from io import StringIO

from fastapi import HTTPException
from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models.game import Game
from app.models.player import Player
from app.models.possession import Possession
from app.models.team import Team
from app.schemas.player import PlayerCreate
from app.services.game_matching import link_uploads_to_game
from app.services.team_locks import lock_team

MAX_CSV_ROWS = 10_000
CSV_FIELDS = {"player", "jersey", "team", "label", "outcome", "start_second", "end_second"}


class StatsIngestionService:
    def __init__(self, db: Session):
        self.db = db

    def ingest_possession_csv(
        self, text: str, matchup: str, scheduled_at: datetime, *, team_id: int, user_id: int,
    ) -> Game:
        team = self.db.get(Team, team_id)
        if team is None:
            raise HTTPException(status_code=404, detail="Team not found")
        rows = self._read_rows(text, team.name)
        try:
            lock_team(self.db, team_id)
            game = Game(matchup=matchup, scheduled_at=scheduled_at, home_team_id=team_id)
            self.db.add(game)
            self.db.flush()
            for row in rows:
                player = self._get_or_create_player(row.pop("name"), row.pop("jersey_number"), team_id)
                self.db.add(Possession(
                    game_id=game.id, team_id=team_id, player_id=player.id, source="csv", review_status="confirmed",
                    created_by_id=user_id, **row,
                ))
            self.db.flush()
            link_uploads_to_game(self.db, game)
            self.db.commit()
            self.db.refresh(game)
            return game
        except Exception:
            self.db.rollback()
            raise

    def _get_or_create_player(self, name: str, jersey: str, team_id: int) -> Player:
        players = self.db.query(Player).filter(
            Player.team_id == team_id, Player.jersey_number == jersey,
        ).populate_existing().all()
        if any(player.name != name for player in players) or len(players) > 1:
            raise HTTPException(status_code=409, detail="CSV jersey conflicts with the team roster")
        if players:
            return players[0]
        player = Player(name=name, jersey_number=jersey, team_id=team_id)
        self.db.add(player)
        self.db.flush()
        return player

    @classmethod
    def _read_rows(cls, text: str, team_name: str) -> list[dict]:
        try:
            reader = csv.DictReader(StringIO(text, newline=""), strict=True)
            fields = reader.fieldnames or []
            if (
                not {"player", "jersey", "label"}.issubset(fields)
                or len(fields) != len(set(fields))
                or not set(fields).issubset(CSV_FIELDS)
            ):
                raise ValueError("CSV headers are missing, duplicated, or unsupported")
            rows = []
            for row_number, row in enumerate(reader, start=2):
                if len(rows) >= MAX_CSV_ROWS:
                    raise ValueError("CSV exceeds the row limit")
                try:
                    if None in row or any(value is None for value in row.values()):
                        raise ValueError("Column count does not match headers")
                    row_team = row.get("team", "").strip()
                    if row_team and row_team.casefold() != team_name.strip().casefold():
                        raise ValueError("Row belongs to a different team")
                    player = PlayerCreate(name=row["player"], jersey_number=row["jersey"])
                    label = row["label"].strip()
                    outcome = row.get("outcome", "").strip() or None
                    if not label or len(label) > 2000 or (outcome and len(outcome) > 2000):
                        raise ValueError("Invalid event label or outcome")
                    start = cls._parse_second(row.get("start_second"))
                    end = cls._parse_second(row.get("end_second"))
                    if (start is None) != (end is None) or (start is not None and end <= start):
                        raise ValueError("Timestamp range is incomplete or reversed")
                except (ValueError, ValidationError) as exc:
                    raise ValueError(f"Invalid CSV data on row {row_number}") from exc
                rows.append(dict(name=player.name, jersey_number=player.jersey_number, label=label,
                                 outcome=outcome, video_start_second=start, video_end_second=end))
            if not rows:
                raise ValueError("CSV must contain at least one event")
            return rows
        except (csv.Error, ValueError) as exc:
            detail = str(exc) if isinstance(exc, ValueError) else "CSV syntax is invalid"
            raise HTTPException(status_code=422, detail=detail) from exc

    @staticmethod
    def _parse_second(value: str | None) -> int | None:
        if value is None or not value.strip():
            return None
        try:
            second = Decimal(value.strip())
            if not second.is_finite() or not 0 <= second <= 2_147_483_647 or second != second.to_integral_value():
                raise ValueError("Timestamp must be a nonnegative whole second")
            return int(second)
        except InvalidOperation as exc:
            raise ValueError("Invalid timestamp") from exc
