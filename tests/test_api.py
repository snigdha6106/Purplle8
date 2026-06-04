# PROMPT: Generate tests for tests/test_api.py that test the FastAPI endpoints, including batching limits, idempotency, empty store periods, all-staff clips, zero purchases, and re-entry scenarios.
# CHANGES MADE: Added explicit tests for zero purchases to ensure no divide-by-zero crashes, and added re-entry tests to verify unique visitors and funnel entries are deduplicated.

import pytest
from fastapi.testclient import TestClient
from app.main import app
from app.database import get_db, Base, engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from sqlalchemy import create_engine
import uuid
import datetime
from app.routers import ingest as ingest_router

# Setup in-memory sqlite for testing
SQLALCHEMY_DATABASE_URL = "sqlite:///:memory:"
engine_test = create_engine(
    SQLALCHEMY_DATABASE_URL,
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine_test)

Base.metadata.create_all(bind=engine_test)

def override_get_db():
    try:
        db = TestingSessionLocal()
        yield db
    finally:
        db.close()

app.dependency_overrides[get_db] = override_get_db

# Mock SessionLocal used in background tasks
ingest_router.SessionLocal = TestingSessionLocal

client = TestClient(app)

def test_health_check():
    response = client.get("/health")
    assert response.status_code == 200

def test_ingest_batch_limit():
    events = [
        {
            "event_id": str(uuid.uuid4()),
            "store_id": "STORE1",
            "camera_id": "CAM1",
            "visitor_id": "VIS1",
            "event_type": "ENTRY",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "confidence": 0.99
        } for _ in range(501)
    ]
    response = client.post("/events/ingest", json=events)
    assert response.status_code == 400
    assert response.json()["detail"] == "Batch size limit 500"

def test_ingest_idempotency():
    ev_id = str(uuid.uuid4())
    event = {
        "event_id": ev_id,
        "store_id": "STORE1",
        "camera_id": "CAM1",
        "visitor_id": "VIS1",
        "event_type": "ENTRY",
        "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "confidence": 0.99
    }
    
    # First insert
    res1 = client.post("/events/ingest", json=[event])
    assert res1.status_code == 202
    assert res1.json()["inserted"] == 1
    
    # Second insert with same event_id
    res2 = client.post("/events/ingest", json=[event])
    assert res2.status_code == 202
    assert res2.json()["inserted"] == 0
    assert res2.json()["duplicates_ignored"] == 1

def test_metrics_endpoint():
    response = client.get("/stores/STORE1/metrics")
    assert response.status_code == 200
    data = response.json()
    assert "conversion_rate" in data
    assert "unique_visitors" in data

def test_funnel_endpoint():
    response = client.get("/stores/STORE1/funnel")
    assert response.status_code == 200
    data = response.json()
    assert "entry" in data
    assert "zone_visit" in data
    assert "billing_queue" in data
    assert "purchase" in data

def test_heatmap_endpoint():
    response = client.get("/stores/STORE1/heatmap")
    assert response.status_code == 200
    assert "heatmap" in response.json()

def test_anomalies_endpoint():
    response = client.get("/stores/STORE1/anomalies")
    assert response.status_code == 200
    assert "anomalies" in response.json()

def test_empty_store_batch():
    # Store with no events
    res_metrics = client.get("/stores/EMPTY_STORE/metrics")
    assert res_metrics.status_code == 200
    data = res_metrics.json()
    assert data["unique_visitors"] == 0
    assert data["conversion_rate"] == 0.0
    
    res_funnel = client.get("/stores/EMPTY_STORE/funnel")
    assert res_funnel.status_code == 200
    funnel_data = res_funnel.json()
    assert funnel_data["entry"]["count"] == 0
    assert funnel_data["purchase"]["count"] == 0

def test_all_staff_batch():
    staff_events = [
        {
            "event_id": str(uuid.uuid4()),
            "store_id": "STAFF_STORE",
            "camera_id": "CAM1",
            "visitor_id": "STAFF1",
            "event_type": "ENTRY",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "confidence": 0.99,
            "is_staff": True
        } for _ in range(10)
    ]
    res_ingest = client.post("/events/ingest", json=staff_events)
    assert res_ingest.status_code == 202
    
    res_metrics = client.get("/stores/STAFF_STORE/metrics")
    assert res_metrics.status_code == 200
    assert res_metrics.json()["unique_visitors"] == 0
    
    res_funnel = client.get("/stores/STAFF_STORE/funnel")
    assert res_funnel.status_code == 200
    assert res_funnel.json()["entry"]["count"] == 0

def test_zero_purchases_funnel():
    # Store with traffic but absolutely zero purchases
    events = [
        {
            "event_id": str(uuid.uuid4()),
            "store_id": "ZERO_PURCHASE_STORE",
            "camera_id": "CAM1",
            "visitor_id": "VIS_ZP_1",
            "event_type": "ENTRY",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "confidence": 0.99,
            "is_staff": False
        },
        {
            "event_id": str(uuid.uuid4()),
            "store_id": "ZERO_PURCHASE_STORE",
            "camera_id": "CAM1",
            "visitor_id": "VIS_ZP_1",
            "event_type": "ZONE_ENTER",
            "zone_id": "BILLING",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "confidence": 0.99,
            "is_staff": False
        }
    ]
    res_ingest = client.post("/events/ingest", json=events)
    assert res_ingest.status_code == 202
    
    res_metrics = client.get("/stores/ZERO_PURCHASE_STORE/metrics")
    assert res_metrics.status_code == 200
    assert res_metrics.json()["conversion_rate"] == 0.0
    
    res_funnel = client.get("/stores/ZERO_PURCHASE_STORE/funnel")
    assert res_funnel.status_code == 200
    funnel_data = res_funnel.json()
    assert funnel_data["entry"]["count"] == 1
    assert funnel_data["purchase"]["count"] == 0
    assert funnel_data["purchase"]["drop_off_pct"] == 100.0

def test_reentry_deduplication():
    # A single visitor re-entering the store multiple times
    events = [
        {
            "event_id": str(uuid.uuid4()),
            "store_id": "REENTRY_STORE",
            "camera_id": "CAM1",
            "visitor_id": "VIS_REENTRY",
            "event_type": "ENTRY",
            "timestamp": (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=2)).isoformat(),
            "confidence": 0.99,
            "is_staff": False
        },
        {
            "event_id": str(uuid.uuid4()),
            "store_id": "REENTRY_STORE",
            "camera_id": "CAM1",
            "visitor_id": "VIS_REENTRY",
            "event_type": "EXIT",
            "timestamp": (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=1)).isoformat(),
            "confidence": 0.99,
            "is_staff": False
        },
        {
            "event_id": str(uuid.uuid4()),
            "store_id": "REENTRY_STORE",
            "camera_id": "CAM1",
            "visitor_id": "VIS_REENTRY",
            "event_type": "REENTRY",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "confidence": 0.99,
            "is_staff": False
        }
    ]
    res_ingest = client.post("/events/ingest", json=events)
    assert res_ingest.status_code == 202
    
    res_metrics = client.get("/stores/REENTRY_STORE/metrics")
    assert res_metrics.status_code == 200
    assert res_metrics.json()["unique_visitors"] == 1 # Deduplicated properly
    
    res_funnel = client.get("/stores/REENTRY_STORE/funnel")
    assert res_funnel.status_code == 200
    assert res_funnel.json()["entry"]["count"] == 1 # Funnel sessions deduplicated by visitor_id

def test_group_entry():
    # Multiple visitors entering together (same group_id metadata)
    events = [
        {
            "event_id": str(uuid.uuid4()),
            "store_id": "GROUP_STORE",
            "camera_id": "CAM1",
            "visitor_id": "VIS_GRP_1",
            "event_type": "ENTRY",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "confidence": 0.99,
            "metadata": {"group_id": "GRP_X"}
        },
        {
            "event_id": str(uuid.uuid4()),
            "store_id": "GROUP_STORE",
            "camera_id": "CAM1",
            "visitor_id": "VIS_GRP_2",
            "event_type": "ENTRY",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "confidence": 0.99,
            "metadata": {"group_id": "GRP_X"}
        }
    ]
    res_ingest = client.post("/events/ingest", json=events)
    assert res_ingest.status_code == 202
    
    res_metrics = client.get("/stores/GROUP_STORE/metrics")
    assert res_metrics.status_code == 200
    # Group logic in metrics isn't explicitly modifying unique counts (they are unique people), 
    # but we verify they are processed without crashes.
    assert res_metrics.json()["unique_visitors"] == 2

def test_dead_zone_anomaly():
    res_anomalies = client.get("/stores/DEAD_ZONE_STORE/anomalies")
    assert res_anomalies.status_code == 200
    # DEAD_ZONE requires a past zone event. Let's create one 40 mins ago.
    events = [
        {
            "event_id": str(uuid.uuid4()),
            "store_id": "DEAD_ZONE_STORE",
            "camera_id": "CAM1",
            "visitor_id": "VIS_DZ_1",
            "event_type": "ZONE_ENTER",
            "zone_id": "MAKEUP",
            "timestamp": (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(minutes=40)).isoformat(),
            "confidence": 0.99
        }
    ]
    client.post("/events/ingest", json=events)
    
    res = client.get("/stores/DEAD_ZONE_STORE/anomalies")
    anomalies = res.json()["anomalies"]
    has_dz = any(a["type"] == "DEAD_ZONE" for a in anomalies)
    assert has_dz

def test_queue_spike_anomaly():
    # 11 visitors join the billing queue to trigger HIGH_QUEUE_DEPTH
    events = []
    for i in range(11):
        events.append({
            "event_id": str(uuid.uuid4()),
            "store_id": "QUEUE_SPIKE_STORE",
            "camera_id": "CAM1",
            "visitor_id": f"VIS_QS_{i}",
            "event_type": "BILLING_QUEUE_JOIN",
            "zone_id": "BILLING",
            "timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(),
            "confidence": 0.99
        })
    client.post("/events/ingest", json=events)
    
    res = client.get("/stores/QUEUE_SPIKE_STORE/anomalies")
    anomalies = res.json()["anomalies"]
    has_spike = any(a["type"] == "HIGH_QUEUE_DEPTH" for a in anomalies)
    assert has_spike
