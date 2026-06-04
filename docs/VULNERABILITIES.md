# System Vulnerabilities & Edge Case Defense

This document provides a highly technical explanation for two known edge cases and architectural vulnerabilities in the Store Intelligence pipeline

## 1. High Load Dashboard Polling

**Vulnerability:**
The current architecture closely couples the live dashboard (Streamlit) directly to the FastAPI endpoints (`/metrics`, `/funnel`, `/heatmap`), which in turn directly execute `SELECT` aggregations on the primary PostgreSQL/SQLite database. If 1,000+ viewers open the dashboard (which auto-refreshes every 5 seconds), it will overwhelm the database with heavy aggregate queries, causing connection pool exhaustion and potential table locks that would drop incoming `POST` requests from the CV pipeline.

**Defense & Production Mitigation:**
To safely decouple the live read operations from the transactional database in a high-load scenario, we would introduce an asynchronous metric rollup and caching layer:
1. **Asynchronous Rollups:** Instead of calculating metrics on-the-fly per request, we would deploy a background worker (e.g., Celery, arq, or a native Python asyncio background task) that recalculates the `metrics`, `funnel`, and `heatmap` payloads every 5-10 seconds.
2. **Redis In-Memory Cache:** The worker pushes the pre-computed JSON payloads into a Redis cache (acting as a materialized view).
3. **Decoupled API:** The FastAPI `GET` endpoints are refactored to blindly fetch and return the serialized JSON payload directly from Redis via `GET store_{id}_metrics`. This shifts the read load from $O(N)$ heavy SQL aggregations to $O(1)$ in-memory lookups, allowing the system to easily handle tens of thousands of concurrent viewers with near-zero database strain.

---

## 2. Prolonged Track Occlusion

**Vulnerability:**
In dense retail environments, a customer might be completely occluded by a display rack or a large crowd for an extended period. Default temporal tracking algorithms (like ByteTrack or SORT) drop the bounding box and lose the internal track ID after a fixed time threshold (e.g., 30 frames). When the person reappears, the tracker naturally assigns a brand new ID, which breaks the session-level funnel tracking, artificially inflating the "Unique Visitors" metric.

**Defense & Production Mitigation:**
We built a heuristic-based `ReIDManager` specifically to bridge temporal track loss without the overhead of heavy neural embeddings.
1. **Color Histogram Extraction:** When a track is first initialized, we extract the bounding box, convert the image to the HSV color space (which is more resilient to lighting changes than BGR), and compute a normalized 1D histogram. This is saved to an in-memory dictionary gallery keyed by a persistent `visitor_id`.
2. **Cosine Similarity Matching:** If ByteTrack drops the temporal ID due to 30+ frames of occlusion, the CV pipeline treats the reappearing person as a "New Track". However, before emitting an `ENTRY` event, it calculates the HSV histogram of the new bounding box and compares it against the historical gallery using Cosine Similarity.
3. **Re-Linking:** If the similarity score exceeds our strict threshold (e.g., `> 0.7`), the `ReIDManager` intercepts the new track, prevents a false `ENTRY` event from being emitted, and re-links the tracker to the historical `visitor_id`. This allows the downstream API funnel calculations to smoothly maintain the session state across the occlusion gap.
