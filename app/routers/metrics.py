from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timezone, timedelta
from app.database import get_db
from app.models import Event, PosTransaction

router = APIRouter(tags=["Metrics"])

@router.get("/stores/{store_id}/metrics")
def get_metrics(store_id: str, db: Session = Depends(get_db)):
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    
    # 1. Unique Visitors (Entries)
    uv = db.query(func.count(func.distinct(Event.visitor_id)))\
        .filter(Event.store_id == store_id, Event.timestamp >= today, Event.event_type == "ENTRY", Event.is_staff == False)\
        .scalar() or 0
        
    # 2. Average Dwell Time
    dwell = db.query(func.avg(Event.dwell_ms))\
        .filter(Event.store_id == store_id, Event.timestamp >= today, Event.dwell_ms > 0, Event.is_staff == False)\
        .scalar() or 0.0
        
    # 3. Conversion Rate with Strict Time Window Correlation
    # Challenge requirement: Correlate POS transactions with visitor sessions in the correct time windows.
    # We find how many POS transactions occurred within 30 minutes of any visitor being in the store.
    # For SQLite compatibility and simplicity, we'll fetch today's transactions and today's sessions and correlate in memory.
    transactions = db.query(PosTransaction.transaction_id, PosTransaction.timestamp)\
        .filter(PosTransaction.store_id == store_id, PosTransaction.timestamp >= today).all()
        
    visitor_sessions = db.query(Event.visitor_id, func.min(Event.timestamp), func.max(Event.timestamp))\
        .filter(Event.store_id == store_id, Event.timestamp >= today, Event.is_staff == False)\
        .group_by(Event.visitor_id).all()
        
    correlated_transactions = 0
    # A transaction is correlated if it falls between visitor entry - 5 mins and exit + 30 minutes buffer
    for tx_id, tx_time in transactions:
        matched = False
        for v_id, enter_time, exit_time in visitor_sessions:
            if (enter_time - timedelta(minutes=5)) <= tx_time <= (exit_time + timedelta(minutes=30)):
                matched = True
                break
        if matched:
            correlated_transactions += 1
            
    conversion_rate = (correlated_transactions / uv * 100) if uv > 0 else 0.0
    
    # 4. Queue Depth & Abandonment
    events_today = db.query(Event).filter(Event.store_id == store_id, Event.timestamp >= today, Event.is_staff == False).order_by(Event.timestamp.asc()).all()
    
    active_in_billing = set()
    billing_visitors = set()
    abandonments = 0
    tx_times = [tx[1] for tx in transactions]
    
    for ev in events_today:
        if ev.event_type == "ZONE_ENTER" and ev.zone_id == "BILLING":
            active_in_billing.add(ev.visitor_id)
            billing_visitors.add(ev.visitor_id)
        elif (ev.event_type == "ZONE_EXIT" and ev.zone_id == "BILLING") or ev.event_type == "EXIT":
            active_in_billing.discard(ev.visitor_id)
            
        if ev.event_type == "EXIT" and ev.visitor_id in billing_visitors:
            matched = False
            for tx_time in tx_times:
                if ev.timestamp - timedelta(minutes=5) <= tx_time <= ev.timestamp:
                    matched = True
                    break
            if not matched:
                abandonments += 1
            billing_visitors.discard(ev.visitor_id)
            
    queue_depth = len(active_in_billing)
    
    total_billing_unique = db.query(func.count(func.distinct(Event.visitor_id)))\
        .filter(Event.store_id == store_id, Event.timestamp >= today, Event.event_type == "ZONE_ENTER", Event.zone_id == "BILLING", Event.is_staff == False)\
        .scalar() or 0
        
    abandonment_rate = (abandonments / total_billing_unique * 100) if total_billing_unique > 0 else 0.0
    
    data_confidence = "LOW" if uv < 20 else "HIGH"
    
    return {
        "store_id": store_id,
        "unique_visitors": uv,
        "conversion_rate": round(conversion_rate, 2),
        "avg_dwell_ms": float(dwell),
        "queue_depth": queue_depth,
        "transactions": len(transactions),
        "abandonment_rate": round(abandonment_rate, 2),
        "data_confidence": data_confidence
    }
