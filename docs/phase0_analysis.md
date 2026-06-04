# PHASE 0 — ANALYSIS

## 1. Challenge Requirements
- Build an end-to-end Store Intelligence API from raw CCTV footage.
- No pre-processed dataset or skeleton code provided. 
- Fully open-book (AI allowed and expected).
- Pipeline must output structured events, track movement, assign per-session visitor tokens.
- Must handle 5 stores, 3 angles per store.
- Must run via docker compose up.
- Code must be tested with >70% coverage.
- Must include a Live Dashboard (Streamlit as requested).
- Submission requires Git repo link + DESIGN.md + CHOICES.md.

## 2. Scoring Criteria
- Total 100 points + 10 bonus.
- Detection (30 pts): Entry/exit accuracy, staff exclusion, group handling, confidence calibration, schema compliance.
- API (35 pts): Endpoint correctness, funnel accuracy, deduplication, anomaly correctness.
- Production (20 pts): Containerisation, structured logs, test coverage > 70%, README.
- AI Engineering (15 pts): Prompts in test files, DESIGN.md, CHOICES.md depth.
- Live Dashboard (10 bonus pts): Real-time updates.

## 3. Acceptance Gate Conditions
1. Runs: `docker compose up` starts API.
2. Produces events: README explains how to run detection.
3. Ingests: POST /events/ingest accepts events without 5xx.
4. Responds: GET /stores/STORE_BLR_002/metrics returns valid JSON.
5. Documents: DESIGN.md and CHOICES.md >250 words each.

## 4. Required Endpoints
- `POST /events/ingest`
- `GET /stores/{id}/metrics`
- `GET /stores/{id}/funnel`
- `GET /stores/{id}/heatmap`
- `GET /stores/{id}/anomalies`
- `GET /health`

## 5. Required Event Types
- `ENTRY`, `EXIT`, `ZONE_ENTER`, `ZONE_EXIT`, `ZONE_DWELL`, `BILLING_QUEUE_JOIN`, `BILLING_QUEUE_ABANDON`, `REENTRY`.

## 6. Required Schema Fields
`event_id`, `store_id`, `camera_id`, `visitor_id`, `event_type`, `timestamp`, `zone_id`, `dwell_ms`, `is_staff`, `confidence`, `metadata` (queue_depth, sku_zone, session_seq).

## 7. Analysis of `store_layout.json`
*Note: The file `store_layout.json` is missing from the provided workspace.* Based on the PDF, it contains zone definitions, camera coverage, and open hours. We will architect the system to dynamically load this JSON if provided.

## 8. Analysis of `sample_events.jsonl`
*Note: The file `sample_events.jsonl` is missing.* It contains 200 example events that conform to the schema listed in requirement #6.

## 9. Analysis of `pos_transactions.csv`
*Note: The file `pos_transactions.csv` is missing.* Schema is `store_id, transaction_id, timestamp, basket_value_inr`. Used for conversion and abandonment correlation.

## 10. Analysis of CCTV videos & camera naming
Found: `CAM 1.mp4`, `CAM 2.mp4`, `CAM 3.mp4`, `CAM 4.mp4`, `CAM 5.mp4` in `CCTV Footage` directory. 
The PDF states 5 stores with 3 angles each, meaning 15 clips total. We only have 5 clips. The naming convention here does not explicitly distinguish Entry/Main/Billing, so we will assume generic configurations or map them dynamically in our pipeline config.

## 11. Identified Edge Cases (from PDF & Dataset assumptions)
1. Group entry (2-4 people entering at once).
2. Staff movement (identifiable by uniform, must be excluded).
3. Re-entry (same person returning).
4. Partial occlusion.
5. Billing queue buildup (must track depth).
6. Empty store periods.
7. Camera angle overlap (requires cross-camera deduplication).

## 12. Requirement Traceability Matrix
- Detection Accuracy -> YOLOv8 + ByteTrack pipeline
- Schema Compliance -> Pydantic Models for Event Emission
- Ingestion Idempotency -> SQLAlchemy unique constraint & upsert logic
- Metrics & Funnel -> FastAPI endpoints querying SQLAlchemy
- Production Readiness -> Docker Compose, Python standard logging
- Dashboard -> Streamlit UI querying FastAPI
