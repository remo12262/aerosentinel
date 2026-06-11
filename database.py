"""AEROSENTINEL - Database layer (SQLAlchemy, sync)."""
import os
from datetime import datetime, timezone

from sqlalchemy import (Column, DateTime, Integer, String, Text,
                        create_engine, desc)
from sqlalchemy.orm import declarative_base, sessionmaker

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./aerosentinel.db")
# Render/Neon style URLs may use the deprecated postgres:// scheme
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()

MAX_ITEMS = 500


class IntelItem(Base):
    __tablename__ = "intel_items"

    id = Column(Integer, primary_key=True)
    source_id = Column(String(64), nullable=False)
    source_name = Column(String(128), nullable=False)
    category = Column(String(32), nullable=False, index=True)
    title = Column(Text, nullable=False)
    summary = Column(Text, default="")
    link = Column(Text, nullable=False, unique=True)
    published_at = Column(DateTime, nullable=True)
    fetched_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))

    def to_dict(self):
        return {
            "id": self.id,
            "source_id": self.source_id,
            "source_name": self.source_name,
            "category": self.category,
            "title": self.title,
            "summary": self.summary,
            "link": self.link,
            "published_at": self.published_at.isoformat() if self.published_at else None,
            "fetched_at": self.fetched_at.isoformat() if self.fetched_at else None,
        }


class Briefing(Base):
    __tablename__ = "briefings"

    id = Column(Integer, primary_key=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))
    briefing_type = Column(String(32), nullable=False)  # 'daily' | 'event_assessment'
    input_context = Column(Text, default="")
    content = Column(Text, nullable=False)
    model_used = Column(String(64), default="")

    def to_dict(self):
        return {
            "id": self.id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "briefing_type": self.briefing_type,
            "input_context": self.input_context,
            "content": self.content,
            "model_used": self.model_used,
        }


def init_db():
    Base.metadata.create_all(bind=engine)


def prune_old_items(session):
    """Keep only the newest MAX_ITEMS rows."""
    ids = [row[0] for row in session.query(IntelItem.id)
           .order_by(desc(IntelItem.fetched_at)).offset(MAX_ITEMS).all()]
    if ids:
        session.query(IntelItem).filter(IntelItem.id.in_(ids)).delete(synchronize_session=False)
        session.commit()
