from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timezone, timedelta
from app.database import get_db
from app.models import Event, PosTransaction

router = APIRouter(tags=["Funnel"])

@router.get("/stores/{store_id}/funnel")
def get_funnel(store_id: str, db: Session = Depends(get_db)):
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    
    events_today = db.query(Event).filter(Event.store_id == store_id, Event.timestamp >= today, Event.is_staff == False).order_by(Event.timestamp.asc()).all()
    
    sessions = {}
    for ev in events_today:
        if ev.visitor_id not in sessions:
            sessions[ev.visitor_id] = {
                "start": ev.timestamp,
                "end": ev.timestamp,
                "entered_zone": False,
                "entered_billing": False
            }
            
        if ev.timestamp > sessions[ev.visitor_id]["end"]:
            sessions[ev.visitor_id]["end"] = ev.timestamp
            
        if ev.event_type == "ZONE_ENTER":
            sessions[ev.visitor_id]["entered_zone"] = True
            if ev.zone_id == "BILLING":
                sessions[ev.visitor_id]["entered_billing"] = True

    transactions = db.query(PosTransaction.timestamp).filter(PosTransaction.store_id == store_id, PosTransaction.timestamp >= today).all()
    tx_times = [tx[0] for tx in transactions]
    
    entries = 0
    zone_visits = 0
    billing_queue = 0
    purchases = 0
    
    for v_id, session in sessions.items():
        entries += 1
        if session["entered_zone"]:
            zone_visits += 1
            if session["entered_billing"]:
                billing_queue += 1
                matched = False
                for tx_time in tx_times:
                    if session["start"] <= tx_time <= (session["end"] + timedelta(minutes=15)):
                        matched = True
                        break
                if matched:
                    purchases += 1
    
    def calc_drop(current, previous):
        return round((1 - current / previous) * 100, 2) if previous > 0 else 0.0

    return {
        "entry": {"count": entries, "drop_off_pct": 0.0},
        "zone_visit": {"count": zone_visits, "drop_off_pct": calc_drop(zone_visits, entries)},
        "billing_queue": {"count": billing_queue, "drop_off_pct": calc_drop(billing_queue, zone_visits)},
        "purchase": {"count": purchases, "drop_off_pct": calc_drop(purchases, billing_queue)}
    }
