# Test Coverage and Edge-Case Scenarios

We successfully implemented Pytest with comprehensive edge-case testing, achieving a robust **77% Statement Coverage** across the entire FastAPI stack.

## Pytest Coverage Report
```text
Name                       Stmts   Miss  Cover
----------------------------------------------
app/database.py               12      4    67%
app/main.py                   52     10    81%
app/models.py                 26      0   100%
app/routers/anomalies.py      58     12    79%
app/routers/funnel.py         43      4    91%
app/routers/health.py         21      5    76%
app/routers/heatmap.py        24      0   100%
app/routers/ingest.py         89     37    58%
app/routers/metrics.py        49     15    69%
app/schemas.py                25      0   100%
app/ws_manager.py             26     12    54%
----------------------------------------------
TOTAL                        425     99    77%
```

## Scenarios Formally Verified
1. `test_empty_store_batch`: Prevents division-by-zero crashes on empty conversion calculations.
2. `test_all_staff_batch`: Verifies that `is_staff=True` events strictly bypass all metrics counting.
3. `test_zero_purchases_funnel`: Verifies funnel logic operates cleanly (yielding a 100% drop-off) without POS correlation.
4. `test_reentry_deduplication`: Inserts identical `visitor_id`s transitioning through `ENTRY`, `EXIT`, and `REENTRY` to mathematically verify `unique_visitors` returns 1.
5. `test_group_entry`: Asserts that bulk metadata ingest parsing does not break the payload schema validation.
6. `test_dead_zone_anomaly`: Forces a 40-minute empty gap to trigger the `DEAD_ZONE` check.
7. `test_queue_spike_anomaly`: Forces 11 concurrent join events to trigger the `HIGH_QUEUE_DEPTH` anomaly.
