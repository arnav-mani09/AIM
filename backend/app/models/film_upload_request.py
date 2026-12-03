from sqlalchemy import Column, ForeignKey, Integer, String

from app.db.base_class import Base


class FilmUploadRequest(Base):
    __tablename__ = "film_upload_request"

    team_id = Column(Integer, ForeignKey("team.id", ondelete="RESTRICT"), primary_key=True)
    uploaded_by_id = Column(Integer, ForeignKey("user.id", ondelete="RESTRICT"), primary_key=True)
    client_request_id = Column(String(36), primary_key=True)
    fingerprint = Column(String(64), nullable=False)
    upload_id = Column(Integer, ForeignKey("game_upload.id", ondelete="SET NULL"), nullable=True, unique=True)
