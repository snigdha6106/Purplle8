from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timezone
from app.database import get_db
from app.models import Event

router = APIRouter(tags=["Heatmap"])

@router.get("/stores/{store_id}/heatmap")
def get_heatmap(store_id: str, db: Session = Depends(get_db)):
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    q = db.query(Event).filter(Event.store_id == store_id, Event.timestamp >= today, Event.is_staff == False)
    
    # Get total visits per zone
    zones_visits = q.filter(Event.event_type == "ZONE_ENTER")\
        .with_entities(Event.zone_id, func.count(Event.event_id))\
        .group_by(Event.zone_id).all()
        
    # Get average dwell per zone
    zones_dwells = q.filter(Event.event_type == "ZONE_EXIT", Event.dwell_ms != None)\
        .with_entities(Event.zone_id, func.avg(Event.dwell_ms))\
        .group_by(Event.zone_id).all()
        
    dwell_map = {z[0]: float(z[1]) for z in zones_dwells if z[0]}
    
    max_visits = max([z[1] for z in zones_visits]) if zones_visits else 1
    max_dwell = max(dwell_map.values()) if dwell_map else 1
    
    heatmap = []
    for z in zones_visits:
        zone_id = z[0]
        if not zone_id: continue
        freq = z[1]
        dwell = dwell_map.get(zone_id, 0.0)
        
        heatmap.append({
            "zone_id": zone_id,
            "frequency_normalized": round((freq / max_visits) * 100, 2),
            "dwell_normalized": round((dwell / max_dwell) * 100, 2)
        })
    
    return {"store_id": store_id, "data_confidence": "HIGH" if heatmap else "LOW", "heatmap": heatmap}
