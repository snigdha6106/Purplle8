from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timezone, timedelta
from app.database import get_db
from app.models import Event, PosTransaction

router = APIRouter(tags=["Anomalies"])

@router.get("/stores/{store_id}/anomalies")
def get_anomalies(store_id: str, db: Session = Depends(get_db)):
    today = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
    now = datetime.now(timezone.utc)
    
    q_events = db.query(Event).filter(Event.store_id == store_id, Event.timestamp >= today, Event.is_staff == False)
    
    anomalies = []
    
    events_today = q_events.order_by(Event.timestamp.asc()).all()
    
    # 1. High Queue Depth
    active_in_billing = set()
    for ev in events_today:
        if ev.event_type == "BILLING_QUEUE_JOIN" or (ev.event_type == "ZONE_ENTER" and ev.zone_id == "BILLING"):
            active_in_billing.add(ev.visitor_id)
        elif ev.event_type == "BILLING_QUEUE_ABANDON" or (ev.event_type == "ZONE_EXIT" and ev.zone_id == "BILLING") or ev.event_type == "EXIT":
            active_in_billing.discard(ev.visitor_id)
            
    current_queue = len(active_in_billing)
    if current_queue > 10:  # Threshold of 10 people
        anomalies.append({
            "type": "HIGH_QUEUE_DEPTH",
            "description": f"Billing queue is currently very high ({current_queue} visitors).",
            "severity": "CRITICAL",
            "suggested_action": "Deploy additional staff to the billing counters immediately."
        })
        
    # Queue Abandonment
    transactions = db.query(PosTransaction.timestamp)\
        .filter(PosTransaction.store_id == store_id, PosTransaction.timestamp >= today).all()
    transactions = [t[0] for t in transactions]
    
    abandonments = 0
    billing_visitors = set()
    for ev in events_today:
        if ev.event_type == "BILLING_QUEUE_JOIN" or (ev.event_type == "ZONE_ENTER" and ev.zone_id == "BILLING"):
            billing_visitors.add(ev.visitor_id)
        elif ev.event_type == "EXIT" and ev.visitor_id in billing_visitors:
            # Check for transaction within 5 mins before exit
            matched = False
            for tx_time in transactions:
                if ev.timestamp - timedelta(minutes=5) <= tx_time <= ev.timestamp:
                    matched = True
                    break
            if not matched:
                abandonments += 1
            billing_visitors.discard(ev.visitor_id)
            
    if abandonments > 5: # Arbitrary threshold
        anomalies.append({
            "type": "BILLING_QUEUE_ABANDON",
            "description": f"{abandonments} visitors abandoned the billing queue today.",
            "severity": "CRITICAL",
            "suggested_action": "Investigate queue bottleneck and consider opening express checkout lanes."
        })
        
    # 2. Unusual dwell time (e.g. over 15 minutes in a single zone)
    long_dwells = q_events.filter(Event.event_type == "ZONE_EXIT", Event.dwell_ms > 900000).count()
    if long_dwells > 0:
        anomalies.append({
            "type": "EXCESSIVE_DWELL",
            "description": f"{long_dwells} visitors dwelled for over 15 minutes in a specific zone.",
            "severity": "WARN",
            "suggested_action": "Dispatch staff to high-dwell zones to assist browsing customers."
        })
        
    # 3. Conversion Drop (vs 7-day avg)
    seven_days_ago = today - timedelta(days=7)
    
    hist_entries = db.query(func.count(func.distinct(Event.visitor_id)))\
                     .filter(Event.store_id == store_id, Event.timestamp >= seven_days_ago, Event.timestamp < today, Event.event_type == "ENTRY", Event.is_staff == False).scalar() or 0
    hist_tx = db.query(func.count(PosTransaction.transaction_id))\
                .filter(PosTransaction.store_id == store_id, PosTransaction.timestamp >= seven_days_ago, PosTransaction.timestamp < today).scalar() or 0
    
    hist_conv_rate = (hist_tx / hist_entries * 100) if hist_entries > 0 else 0.0
    
    today_entries = db.query(func.count(func.distinct(Event.visitor_id)))\
                      .filter(Event.store_id == store_id, Event.timestamp >= today, Event.event_type == "ENTRY", Event.is_staff == False).scalar() or 0
    today_tx = len(transactions)
                 
    today_conv_rate = (today_tx / today_entries * 100) if today_entries > 0 else 0.0
    
    if hist_conv_rate > 0 and today_conv_rate < (hist_conv_rate * 0.7):
        anomalies.append({
            "type": "CONVERSION_DROP",
            "description": f"Conversion rate today ({today_conv_rate:.1f}%) is significantly below the 7-day average ({hist_conv_rate:.1f}%).",
            "severity": "HIGH",
            "suggested_action": "Check for POS terminal failures or unexpected store conditions affecting sales."
        })
        
    # 4. Dead Zone (No visits in last 30 min)
    last_zone_enter = db.query(func.max(Event.timestamp))\
                        .filter(Event.store_id == store_id, Event.event_type == "ZONE_ENTER", Event.is_staff == False).scalar()
                        
    if last_zone_enter:
        if last_zone_enter.tzinfo is None:
            last_zone_enter = last_zone_enter.replace(tzinfo=timezone.utc)
        if now - last_zone_enter > timedelta(minutes=30):
            anomalies.append({
                "type": "DEAD_ZONE",
                "description": f"No zone visits detected in the last 30 minutes (last visit: {last_zone_enter.strftime('%H:%M')} UTC).",
                "severity": "CRITICAL",
                "suggested_action": "Verify if there are physical blockages in the store or if camera tracking has failed."
            })
        
    return {"store_id": store_id, "anomalies": anomalies}
