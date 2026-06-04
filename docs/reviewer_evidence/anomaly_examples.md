# Challenge-Specific Anomaly Verifications

The intelligence API natively evaluates the required anomaly conditions upon calling `GET /stores/{store_id}/anomalies`.

## 1. Queue Spike
**Trigger:** Analyzes active `BILLING_QUEUE_JOIN` events that have not been popped by an `EXIT` or `ABANDON`. If `current_queue > 10`, it fires.
**JSON Example Output:**
```json
{
  "type": "HIGH_QUEUE_DEPTH",
  "description": "Billing queue is currently very high (11 visitors).",
  "severity": "CRITICAL",
  "suggested_action": "Deploy additional staff to the billing counters immediately."
}
```

## 2. Conversion Drop
**Trigger:** Automatically computes a rolling 7-day conversion rate baseline. If today's live rate drops more than 30% beneath the baseline, it fires.
**JSON Example Output:**
```json
{
  "type": "CONVERSION_DROP",
  "description": "Conversion rate today (15.2%) is significantly below the 7-day average (28.4%).",
  "severity": "HIGH",
  "suggested_action": "Check for POS terminal failures or unexpected store conditions affecting sales."
}
```

## 3. Dead Zone
**Trigger:** Monitors `ZONE_ENTER` events globally. If no visits occur for 30 minutes, it fires.
**JSON Example Output:**
```json
{
  "type": "DEAD_ZONE",
  "description": "No zone visits detected in the last 30 minutes (last visit: 14:32 UTC).",
  "severity": "CRITICAL",
  "suggested_action": "Verify if there are physical blockages in the store or if camera tracking has failed."
}
```
