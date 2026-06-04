from fastapi import APIRouter, Depends
from datetime import datetime, timezone, timedelta
from sqlalchemy.orm import Session
from sqlalchemy import func
from app.database import get_db
from app.models import Event

router = APIRouter(tags=["Health"])

@router.get("/health")
def health_check(db: Session = Depends(get_db)):
    now = datetime.now(timezone.utc)
    
    # Get latest event timestamp per store
    latest_events = db.query(Event.store_id, func.max(Event.timestamp))\
                      .group_by(Event.store_id).all()
                      
    stores_status = {}
    stale_stores = []
    
    for store_id, max_ts in latest_events:
        # max_ts is datetime
        lag = now - max_ts
        is_stale = lag > timedelta(minutes=10)
        stores_status[store_id] = {
            "last_event_timestamp": max_ts.isoformat(),
            "lag_seconds": lag.total_seconds(),
            "status": "STALE_FEED" if is_stale else "OK"
        }
        if is_stale:
            stale_stores.append(store_id)
            
    response = {
        "status": "warning: STALE_FEED" if stale_stores else "ok",
        "timestamp": now.isoformat(),
        "stores": stores_status
    }
    
    return response
