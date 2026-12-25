from sqlalchemy import Column, ForeignKey, Integer, String

from app.db.base_class import Base


class FilmSegmentRequest(Base):
    __tablename__ = "film_segment_request"

    created_by_id = Column(Integer, ForeignKey("user.id", ondelete="RESTRICT"), primary_key=True)
    team_id = Column(Integer, ForeignKey("team.id", ondelete="RESTRICT"), primary_key=True)
    upload_id = Column(Integer, primary_key=True)
    operation = Column(String(16), primary_key=True)
    client_request_id = Column(String(36), primary_key=True)
    fingerprint = Column(String(64), nullable=False)
    segment_id = Column(Integer, ForeignKey("film_segment.id", ondelete="SET NULL"), nullable=True, unique=True)
    clip_id = Column(Integer, ForeignKey("clip.id", ondelete="SET NULL"), nullable=True, unique=True)
