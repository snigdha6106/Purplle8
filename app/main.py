from fastapi import FastAPI, WebSocket, WebSocketDisconnect
import logging
from contextlib import asynccontextmanager
from app.database import Base, engine, SessionLocal
from app.models import Event, PosTransaction
from app.routers import ingest, metrics, funnel, heatmap, anomalies, health
from app.ws_manager import manager
import os
import uuid
from datetime import datetime, timezone, timedelta

import json
import time
from starlette.middleware.base import BaseHTTPMiddleware
from fastapi import Request

logger = logging.getLogger(__name__)

class LoggingMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        trace_id = str(uuid.uuid4())
        
        response = await call_next(request)
        
        latency_ms = (time.time() - start_time) * 1000
        
        log_data = {
            "trace_id": trace_id,
            "endpoint": request.url.path,
            "method": request.method,
            "status_code": response.status_code,
            "latency_ms": round(latency_ms, 2)
        }
        
        # Try to extract store_id from path
        parts = request.url.path.split('/')
        if 'stores' in parts:
            try:
                store_idx = parts.index('stores') + 1
                if store_idx < len(parts):
                    log_data['store_id'] = parts[store_idx]
            except ValueError:
                pass
                
        logger.info(json.dumps(log_data))
        return response
@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title="Store Intelligence API", lifespan=lifespan)
app.add_middleware(LoggingMiddleware)

app.include_router(health.router)
app.include_router(ingest.router)
app.include_router(metrics.router)
app.include_router(funnel.router)
app.include_router(heatmap.router)
app.include_router(anomalies.router)

@app.websocket("/ws/metrics")
async def websocket_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            # Maintain connection, handle client pings if needed
            data = await websocket.receive_text()
    except WebSocketDisconnect:
        manager.disconnect(websocket)
