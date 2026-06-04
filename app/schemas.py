from pydantic import BaseModel
from typing import Optional
import datetime

class EventMetadata(BaseModel):
    queue_depth: Optional[int] = None
    sku_zone: Optional[str] = None
    session_seq: Optional[int] = None
    group_id: Optional[str] = None

class EventSchema(BaseModel):
    event_id: str
    store_id: str
    camera_id: str
    visitor_id: str
    event_type: str
    timestamp: datetime.datetime
    zone_id: Optional[str] = None
    dwell_ms: int = 0
    is_staff: bool = False
    confidence: float
    metadata: Optional[EventMetadata] = None

class PosSchema(BaseModel):
    transaction_id: str
    store_id: str
    timestamp: datetime.datetime
    amount: float
