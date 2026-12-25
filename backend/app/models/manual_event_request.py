from sqlalchemy import Column, ForeignKey, Integer, String

from app.db.base_class import Base


class ManualEventRequest(Base):
    __tablename__ = "manual_event_request"

    created_by_id = Column(Integer, ForeignKey("user.id", ondelete="RESTRICT"), primary_key=True)
    team_id = Column(Integer, ForeignKey("team.id", ondelete="RESTRICT"), primary_key=True)
    resource_id = Column(Integer, primary_key=True)
    operation = Column(String(32), primary_key=True)
    client_request_id = Column(String(36), primary_key=True)
    fingerprint = Column(String(64), nullable=False)
    possession_id = Column(Integer, ForeignKey("possession.id", ondelete="SET NULL"), nullable=True, unique=True)
    event_id = Column(Integer, ForeignKey("shot_event.id", ondelete="SET NULL"), nullable=True, unique=True)
