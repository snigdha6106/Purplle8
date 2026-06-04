import pandas as pd
import requests
import json
import argparse
from datetime import datetime, timezone
import os

API_URL = os.getenv("API_URL", "http://localhost:8000/pos/ingest")

def load_and_ingest_pos(csv_path: str):
    print(f"Loading POS data from {csv_path}...")
    df = pd.read_csv(csv_path)
    
    # Map required fields
    # Unique Identifiers: map order_id as transaction_id
    # Temporal Precision: Combine order_date and order_time to ISO-8601 UTC
    # Financial Metrics: Map total_amount or NMV
    
    payloads = []
    
    # Pre-process unique transactions since multiple rows can have same order_id
    # We will take the first row per order_id for the transaction level mapping,
    # assuming total_amount or NMV represents the whole basket.
    unique_orders = df.drop_duplicates(subset=['order_id'])
    
    for _, row in unique_orders.iterrows():
        try:
            # Combine date and time
            # order_date format example: 10-04-2026 (DD-MM-YYYY)
            date_str = str(row['order_date']).strip()
            time_str = str(row['order_time']).strip()
            
            # Parse datetime strictly
            dt_obj = datetime.strptime(f"{date_str} {time_str}", "%d-%m-%Y %H:%M:%S")
            dt_utc = dt_obj.replace(tzinfo=timezone.utc)
            
            transaction_id = str(row['order_id'])
            store_id = str(row['store_id'])
            amount = float(row['total_amount']) if 'total_amount' in row and pd.notnull(row['total_amount']) else float(row.get('NMV', 0.0))
            
            payloads.append({
                "transaction_id": transaction_id,
                "store_id": store_id,
                "timestamp": dt_utc.isoformat(),
                "amount": amount
            })
        except Exception as e:
            print(f"Failed to parse row {row.get('order_id')}: {e}")
            
    print(f"Prepared {len(payloads)} unique transactions. Sending to API...")
    
    batch_size = 500
    for i in range(0, len(payloads), batch_size):
        batch = payloads[i:i+batch_size]
        try:
            resp = requests.post(API_URL, json=batch, timeout=10)
            if resp.status_code in (200, 201, 202):
                print(f"Batch {i//batch_size + 1}: Success")
            else:
                print(f"Batch {i//batch_size + 1}: Failed with status {resp.status_code} - {resp.text}")
        except requests.exceptions.RequestException as e:
            print(f"Batch {i//batch_size + 1}: API Request failed - {e}")
            
    print("Ingestion complete.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--csv", required=True, help="Path to POS dataset CSV")
    args = parser.parse_args()
    load_and_ingest_pos(args.csv)
