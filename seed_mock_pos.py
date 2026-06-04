import requests
import uuid
import datetime
from typing import List, Dict

def seed_mock_pos_data():
    """
    Seeds mock POS transactions into the API's ingestion endpoint.
    This demonstrates the live update of conversion funnel metrics.
    """
    url = "http://localhost:8000/pos/ingest"
    
    # Generate 5 realistic mock transactions
    current_time = datetime.datetime.now(datetime.timezone.utc)
    
    transactions = []
    for i in range(5):
        # Stagger the timestamps slightly
        tx_time = current_time - datetime.timedelta(minutes=i * 2)
        transactions.append({
            "transaction_id": str(uuid.uuid4()),
            "store_id": "STORE_123",
            "timestamp": tx_time.isoformat(),
            "amount": round(20.0 + (i * 15.5), 2)
        })
        
    print(f"Sending {len(transactions)} mock POS transactions to {url}...")
    
    try:
        response = requests.post(url, json=transactions)
        response.raise_for_status()
        print("Successfully ingested mock POS data!")
        print("Response:", response.json())
        print("\nYou can now check the conversion metrics at: http://localhost:8000/stores/STORE_123/metrics")
    except requests.exceptions.ConnectionError:
        print(f"Error: Could not connect to {url}. Is the API running?")
    except requests.exceptions.RequestException as e:
        print(f"Error occurred: {e}")
        if hasattr(e.response, 'text'):
            print("Response:", e.response.text)

if __name__ == "__main__":
    seed_mock_pos_data()
