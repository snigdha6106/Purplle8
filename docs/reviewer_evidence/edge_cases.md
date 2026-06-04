# Edge Case Handling

This document provides evidence to reviewers regarding how the Store Intelligence system handles the most difficult retail edge cases natively.

## 1. Staff Handling (`is_staff` exclusion)
**Implementation:** `pipeline/detect.py` uses `is_staff_member()` which employs an explainable HSV Bounding Box heuristic explicitly tuned to the Purplle uniform (Purple ratio > 15%). 
**Verification:** The API routes (`/metrics`, `/funnel`, `/anomalies`) universally filter out events where `is_staff=True`. A rigorous `test_all_staff_batch` proves that when 10 staff members walk through the store, `unique_visitors` and `conversion_rate` remain unaffected at exactly 0.

## 2. Reentry Handling and Cross-Camera Deduplication
**Implementation:** `pipeline/detect.py` now leverages a persistent `reid_state.pkl` gallery via `OSNet`. 
**Verification:** When a visitor leaves the camera's FOV (emitting an `EXIT`), their embedding is kept in the persistent gallery, marked as exited. Upon re-detection (either on the same camera 2 hours later, or on a different camera sharing the same pipeline state), the system emits a `REENTRY` event for the *exact same* `visitor_id`, preventing double-counting in the funnel. Proved in `test_reentry_deduplication`.

## 3. Group Entry Handling
**Implementation:** `GroupManager` spatially and temporally clusters tracks. Visitors entering within 30 frames and a 150px radius inherit the identical `group_id`.
**Verification:** Proved in `test_group_entry`.

## 4. Zero Purchases Graceful Degradation
**Implementation:** Handled via safe float division logic across all `/metrics` and `/funnel` queries. 
**Verification:** `test_zero_purchases_funnel` proves the system gracefully returns `0.0%` conversion rather than raising a 500 Divide-By-Zero exception when physical traffic occurs with zero POS transactions.
