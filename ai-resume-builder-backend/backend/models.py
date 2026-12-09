from datetime import datetime, timezone
from sqlalchemy import Column, DateTime, Integer, String, Text
from .database import Base


class ResumeSession(Base):
    __tablename__ = "resume_sessions"

    id = Column(Integer, primary_key=True, index=True)
    candidate_name = Column(String(200), default="New Chat Session", nullable=False, index=True)
    status = Column(String(50), default="chatting", nullable=False)
    chat_history = Column(Text, default="[]", nullable=False)
    missing_items = Column(Text, default="[]", nullable=False)
    ready_to_generate = Column(Integer, default=0, nullable=False)
    resume_json = Column(Text, nullable=True)
    feedback_history = Column(Text, default="[]", nullable=False)
    revision_count = Column(Integer, default=0, nullable=False)
    docx_path = Column(String(500), nullable=True)
    pdf_path = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
