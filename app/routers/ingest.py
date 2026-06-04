from fastapi import APIRouter, Depends, HTTPException, status, BackgroundTasks
from sqlalchemy.orm import Session
from sqlalchemy import text
from typing import List
import logging
from app.database import get_db, SessionLocal
from app.models import Event, PosTransaction
from app.schemas import EventSchema, PosSchema
from app.ws_manager import manager
from app.routers.metrics import get_metrics
from app.routers.funnel import get_funnel
from app.routers.heatmap import get_heatmap
from app.routers.anomalies import get_anomalies
import asyncio

router = APIRouter(tags=["Ingestion"])
logger = logging.getLogger(__name__)

async def broadcast_updates(store_id: str):
    db = SessionLocal()
    try:
        metrics_data = get_metrics(store_id, db)
        funnel_data = get_funnel(store_id, db)
        heatmap_data = get_heatmap(store_id, db)
        anomalies_data = get_anomalies(store_id, db)
        
        await manager.broadcast({
            "type": "UPDATE",
            "store_id": store_id,
            "metrics": metrics_data,
            "funnel": funnel_data,
            "heatmap": heatmap_data,
            "anomalies": anomalies_data
        })
    finally:
        db.close()

@router.post("/events/ingest", status_code=status.HTTP_202_ACCEPTED)
def ingest_events(events: List[EventSchema], background_tasks: BackgroundTasks, db: Session = Depends(get_db)):
    try:
        # Verify DB availability
        db.execute(text("SELECT 1"))
    except Exception as e:
        logger.error(f"Database unavailable: {e}")
        raise HTTPException(status_code=503, detail="Service Unavailable")

    if len(events) > 500:
        raise HTTPException(status_code=400, detail="Batch size limit 500")
    
    incoming_ids = [ev.event_id for ev in events]
    
    try:
        existing_ids = {row[0] for row in db.query(Event.event_id).filter(Event.event_id.in_(incoming_ids)).all()}
    except Exception as e:
        logger.error(f"Database query failed: {e}")
        raise HTTPException(status_code=503, detail="Service Unavailable")

    new_events = [ev for ev in events if ev.event_id not in existing_ids]

    inserted = 0
    failed = 0
    errors = []

    for ev in new_events:
        try:
            with db.begin_nested():
                db_ev = Event(
                    event_id=ev.event_id, store_id=ev.store_id, camera_id=ev.camera_id,
                    visitor_id=ev.visitor_id, event_type=ev.event_type, timestamp=ev.timestamp,
                    zone_id=ev.zone_id, dwell_ms=ev.dwell_ms, is_staff=ev.is_staff,
                    confidence=ev.confidence, metadata_field=ev.metadata.model_dump() if ev.metadata else None
                )
                db.add(db_ev)
            inserted += 1
        except Exception as e:
            failed += 1
            errors.append({"event_id": ev.event_id, "reason": str(e)})

    try:
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail="Final commit failed")
    
    logger.info(f"Ingested {inserted} events, ignored {len(existing_ids)} duplicates, failed {failed}.")
    if inserted > 0:
        background_tasks.add_task(broadcast_updates, events[0].store_id)
        
    return {
        "received": len(events), 
        "inserted": inserted, 
        "failed": failed,
        "duplicates_ignored": len(existing_ids),
        "errors": errors
    }

@router.post("/pos/ingest", status_code=status.HTTP_202_ACCEPTED)
def ingest_pos(transactions: List[PosSchema], db: Session = Depends(get_db)):
    try:
        db.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(status_code=503, detail="Service Unavailable")

    incoming_ids = [t.transaction_id for t in transactions]
    existing_ids = {row[0] for row in db.query(PosTransaction.transaction_id).filter(PosTransaction.transaction_id.in_(incoming_ids)).all()}
    
    new_tx = [t for t in transactions if t.transaction_id not in existing_ids]
    
    inserted = 0
    failed = 0
    errors = []
    
    for t in new_tx:
        try:
            with db.begin_nested():
                db_tx = PosTransaction(
                    transaction_id=t.transaction_id, store_id=t.store_id,
                    timestamp=t.timestamp, amount=t.amount
                )
                db.add(db_tx)
            inserted += 1
        except Exception as e:
            failed += 1
            errors.append({"transaction_id": t.transaction_id, "reason": str(e)})

    try:
        db.commit()
    except Exception as e:
        db.rollback()
        raise HTTPException(status_code=500, detail="Final commit failed")
            
    return {
        "received": len(transactions), 
        "inserted": inserted, 
        "failed": failed,
        "errors": errors
    }
