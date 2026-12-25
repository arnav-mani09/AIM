from sqlalchemy import Column, ForeignKey, Integer, String

from app.db.base_class import Base


class GameCreationRequest(Base):
    __tablename__ = "game_creation_request"

    created_by_id = Column(Integer, ForeignKey("user.id", ondelete="RESTRICT"), primary_key=True)
    team_id = Column(Integer, ForeignKey("team.id", ondelete="RESTRICT"), primary_key=True)
    client_request_id = Column(String(36), primary_key=True)
    fingerprint = Column(String(64), nullable=False)
    game_id = Column(Integer, ForeignKey("game.id", ondelete="SET NULL"), nullable=True, unique=True)
