# Store Intelligence API

End-to-end computer vision detection pipeline and intelligence API for physical retail analytics. This system processes raw CCTV footage, tracks shoppers using YOLOv8 and ByteTrack, maps their movements against polygonal store zones, and surfaces live actionable insights.

## Architecture

- **Computer Vision Pipeline**: Processes raw `.mp4` video clips, extracts bounding boxes, tracks individuals, and emits real-time events (`ENTRY`, `ZONE_ENTER`, `ZONE_EXIT`, `ZONE_DWELL`, `EXIT`).
- **REST API**: FastAPI application that ingests event streams and calculates metrics (conversion funnels, average dwell times, queue depth anomalies).

## Setup & Running the Services

1. **Start the API & Database**
   You can spin up the backend API, which listens for the detection pipeline's events, using Docker Compose:
   ```bash
   docker-compose up -d --build
   ```
   The API will be accessible at `http://localhost:8000`. You can view the interactive Swagger documentation at `http://localhost:8000/docs`.
   
   To view the Real-Time React Live Dashboard, navigate to `http://localhost:5173`.

2. **Run the Detection Pipeline**
   The detection pipeline operates on raw CCTV video clips. Ensure your Python environment has the necessary requirements installed (`pip install -r requirements.txt`).
   
   To process a video, use the `detect.py` script and pass the explicit video path, store ID, and camera ID:
   ```bash
   python pipeline/detect.py \
       --video "CCTV Footage/camera1.mp4" \
       --store "STORE_123" \
       --camera "CAM_01"
   ```
   
   The script calculates frame-derived precise timestamps and triggers zone transition events (using base-point intersection logic mapped from the `Brigade Road - Store layoutc5f5d56.xlsx` file). Data will be automatically posted to the running ingest API endpoint.

3. **Ingesting POS Data**
   Run the dedicated POS loader to stream the transaction history CSV into the backend:
   ```bash
   python pipeline/load_pos.py --csv "Brigade_Bangalore_10_April_26 (1)bc6219c.csv"
   ```

## ⚠️ Data Integration Strategy

The computer vision pipeline is built with robustness in mind. The zone logic dynamically parses the provided Excel `.xlsx` layout schemas via pandas to map complex polygon zones. Similarly, `load_pos.py` ingests the real Brigade Bangalore transactional dataset.

**What you will see:** When running the dashboard with the provided clips and the POS data ingested, you will see accurate **Unique Visitor** counts, the complete sequential **Entry** funnel metrics (Entry -> Zone Visit -> Billing Queue -> Purchase), **Conversion Rates**, and a live **Zone Traffic Heatmap**.

## Key Analytics Endpoints

- `GET /stores/{store_id}/metrics`: Top-level KPIs including unique visitors, conversion rate, abandonment rate, and data confidence flagging.
- `GET /stores/{store_id}/funnel`: Sequential session-level conversion stages (Entry -> Zone Visit -> Billing Queue -> Purchase).
- `GET /stores/{store_id}/anomalies`: Detection of anomalies such as excessive dwell times and billing queue abandonments.
