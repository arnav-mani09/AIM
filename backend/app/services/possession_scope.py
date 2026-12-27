from sqlalchemy import and_, or_

from app.models.player import Player
from app.models.possession import Possession


def team_possession_scope(team_id: int):
    return and_(
        or_(Possession.team_id.is_(None), Possession.team_id == team_id),
        or_(
            Player.team_id == team_id,
            and_(Possession.player_id.is_(None), Possession.team_id == team_id),
        ),
    )
