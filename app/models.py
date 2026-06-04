from sqlalchemy import Column, String, Integer, Float, Boolean, DateTime
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.types import JSON
from app.database import Base
import os

DATABASE_URL = os.getenv("DATABASE_URL", "")
# Use standard JSON if sqlite, JSONB if postgres
JsonType = JSONB if "postgresql" in DATABASE_URL else JSON

class Event(Base):
    __tablename__ = "events"
    event_id = Column(String, primary_key=True)
    store_id = Column(String, index=True)
    camera_id = Column(String)
    visitor_id = Column(String, index=True)
    event_type = Column(String, index=True)
    timestamp = Column(DateTime, index=True)
    zone_id = Column(String, nullable=True)
    dwell_ms = Column(Integer)
    is_staff = Column(Boolean, default=False)
    confidence = Column(Float)
    metadata_field = Column(JsonType)

class PosTransaction(Base):
    __tablename__ = "pos_transactions"
    transaction_id = Column(String, primary_key=True)
    store_id = Column(String, index=True)
    timestamp = Column(DateTime, index=True)
    amount = Column(Float)
    # Could include associated visitor_id if linked directly, but we will correlate by time/store
