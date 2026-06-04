# Architectural Choices & Enhancements

This document outlines the high-level architectural decisions and recent system upgrades implemented to maximize the project's performance and production readiness for the Purplle Tech Challenge 2026.

## 1. Deep Re-ID Upgrade (OSNet Integration)

**Previous Approach:** The detection pipeline initially relied on a rudimentary HSV color histogram matching heuristic (and subsequently a basic MobileNetV2 fallback) to track shoppers across camera feeds. 
**The Problem:** Color histograms and lightweight ImageNet-classification models fail significantly when dealing with partial occlusions, overlapping camera angles, and variations in lighting across different zones of a physical retail store. They routinely lead to double-counting visitors upon re-entry or identity switching when a shopper passes behind a shelf.

**The Upgrade (OSNet):** We integrated the `torchreid` OSNet (`osnet_x0_25`) architecture specifically designed for omni-scale feature learning in person Re-Identification.
**Why it improves occlusion handling:** 
- OSNet dynamically captures both local (e.g., shoe color, logo) and global (e.g., overall clothing outline) features simultaneously.
- When partial occlusions occur, the omni-scale network can rely on the un-occluded spatial features to maintain high cosine similarity against the visitor's gallery embedding.
- By maintaining a persistent gallery of embeddings in the pipeline, we strictly classify re-entries as returning visitors (updating their existing session or funnel count) rather than emitting new visitor IDs, guaranteeing funnel uniqueness and zero double-counting.

## 2. Real-Time WebSockets & React UI Migration

**Previous Approach:** The original dashboard utilized Streamlit, which typically relies on high-latency HTTP polling loops to fetch new metrics, creating an inherent delay between live store events and dashboard observability. It also contained generic developer boilerplates.

**The Upgrade (React + FastAPI WebSockets):** We fundamentally decoupled the UI and shifted to a real-time event-driven architecture using Vite + React. 
- A high-performance WebSocket endpoint (`/ws/metrics`) was established in FastAPI.
- Whenever a batch of events is successfully ingested into the PostgreSQL database, FastAPI instantly delegates a `BackgroundTask` to compute the latest funnels, heatmaps, and metrics.
- This computed payload is dynamically pushed downstream to all connected React clients concurrently.
**Why it improves real-time observability:**
- Eliminates HTTP polling overhead and network congestion.
- React's Virtual DOM ensures that the Funnel charts (`recharts`) and active Anomaly alert banners update instantaneously the second a visitor enters a billing queue or triggers a high-dwell alert.
- The UI was completely scrubbed of personal developer identity tags and boilerplate, producing a strictly analytical, ultra-premium command center suited for enterprise stakeholders.

## 3. POS Correlation Resilience

**The Upgrade:** The time-window correlation logic inside `metrics.py` was refined to handle real-world deployment challenges:
- **Timestamp Skew:** We introduced an algorithmic padding buffer (5 minutes backward against store entry, and 30 minutes forward against exit) to natively absorb desynchronizations between edge CCTV processors and the central Point-of-Sale (POS) system.
- **Zero Purchases Guarantee:** Safe fallback division loops were enforced to ensure the Conversion Rate correctly registers `0.0%` rather than throwing internal 500 division-by-zero crashes when foot traffic exists but no sales are transacted.

## 4. Database Idempotency and Resilience

To ensure the codebase remains flexible across environments (e.g., SQLite for local testing, Postgres for production), we implemented a universal, dialect-agnostic idempotency check in the event ingestion pipeline.
- The API explicitly checks `Event.event_id.in_(incoming_ids)` before insertion, silently ignoring duplicates without crashing batches.
- The API implements proactive DB availability checks (`SELECT 1`) at the start of heavy ingestion endpoints, gracefully degrading to a `503 Service Unavailable` response, preventing unhandled 500 crashes if the backend database goes offline.

## 5. Event Schema & Staff Exclusion

Rather than using a secondary heavy AI model for staff exclusion, we utilized computationally cheap HSV bounding-box color masks to detect the specific Purplle uniform. The Event Schema enforces unique UUIDs and tightly nested structured metadata (`session_seq`, `group_id`) to strictly adhere to the enterprise event ingestion standards.

## 6. Handling Missing Data Dependencies (Graceful Degradation vs. Hardcoding)

**The Context:** The provided challenge ZIP occasionally omitted edge-case store layout coordinates and POS files.
**The Decision:** Rather than hardcoding fake mock data directly into the CV pipeline just to populate the dashboard, I built the API and schemas to expect the dynamic data. The system features "graceful degradation", meaning if a store loses its Layout JSON or the POS system goes offline, the core CCTV pipeline still successfully emits baseline Entry/Exit traffic without crashing the container.
