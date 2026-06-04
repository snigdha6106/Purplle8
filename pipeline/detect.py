import argparse
import cv2
import uuid
import datetime
import requests
import json
import os
import numpy as np
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any

from zones import ZoneManager

try:
    import torch
    # Fix for PyTorch 2.6 weights_only error when loading YOLO models.
    # YOLO requires a massive list of modules, so we temporarily override torch.load.
    _original_load = torch.load
    def _patched_load(*args, **kwargs):
        if 'weights_only' not in kwargs:
            kwargs['weights_only'] = False
        return _original_load(*args, **kwargs)
    torch.load = _patched_load

    from ultralytics import YOLO
    import supervision as sv
except ImportError as e:
    print(f"WARNING: ultralytics, supervision or torch not installed. Running in mock mode. Error: {e}")

# --- Schema Definitions ---
class EventSchema(BaseModel):
    event_id: str = Field(default_factory=lambda: str(uuid.uuid4()))
    store_id: str
    camera_id: str
    visitor_id: str
    event_type: str
    timestamp: str
    confidence: float
    zone_id: Optional[str] = None
    is_staff: bool = False
    dwell_ms: int = 0
    metadata: Optional[Dict[str, Any]] = None

import pickle

# --- Re-ID and State Management ---
class ReIDManager:
    def __init__(self, similarity_threshold=0.75, state_file="reid_state.pkl"):
        self.state_file = state_file
        self.similarity_threshold = similarity_threshold
        if os.path.exists(self.state_file):
            try:
                with open(self.state_file, "rb") as f:
                    state = pickle.load(f)
                    self.gallery = state.get("gallery", {})
                    self.exited_visitors = state.get("exited", set())
                print(f"Loaded persistent ReID gallery. Known visitors: {len(self.gallery)}")
            except Exception as e:
                print(f"Failed to load ReID state: {e}")
                self.gallery = {}
                self.exited_visitors = set()
        else:
            self.gallery = {}
            self.exited_visitors = set()
            
        self.model = None
        try:
            from torchreid.utils import FeatureExtractor
            self.extractor = FeatureExtractor(
                model_name='osnet_x0_25',
                device='cuda' if torch.cuda.is_available() else 'cpu'
            )
            print("Successfully initialized OSNet for deep Re-ID.")
        except Exception as e:
            print(f"Error initializing OSNet ReID model: {e}. Falling back to basic histogram.")
            self.extractor = None

    def save_state(self):
        with open(self.state_file, "wb") as f:
            pickle.dump({"gallery": self.gallery, "exited": self.exited_visitors}, f)

    def extract_features(self, frame: np.ndarray, bbox: List[int]) -> np.ndarray:
        x1, y1, x2, y2 = map(int, bbox)
        x1, y1 = max(0, x1), max(0, y1)
        x2, y2 = min(frame.shape[1], x2), min(frame.shape[0], y2)
        
        crop = frame[y1:y2, x1:x2]
        if crop.size == 0:
            return np.zeros((512,))
            
        if getattr(self, 'extractor', None) is not None:
            try:
                rgb_crop = cv2.cvtColor(crop, cv2.COLOR_BGR2RGB)
                features = self.extractor([rgb_crop]).squeeze().cpu().numpy()
                return features / (np.linalg.norm(features) + 1e-6)
            except Exception as e:
                pass
                
        # Fallback HSV
        hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
        hist = cv2.calcHist([hsv], [0, 1], None, [16, 32], [0, 180, 0, 256])
        cv2.normalize(hist, hist)
        return hist.flatten()

    def identify(self, features: np.ndarray) -> tuple[str, bool]:
        if not self.gallery:
            new_id = f"VIS_{uuid.uuid4().hex[:8]}"
            self.gallery[new_id] = features
            return new_id, False

        max_sim = -1
        best_match = None
        for vid, gal_feat in self.gallery.items():
            sim = np.dot(features, gal_feat)
            if sim > max_sim:
                max_sim = sim
                best_match = vid

        if max_sim > self.similarity_threshold and best_match is not None:
            self.gallery[best_match] = 0.9 * self.gallery[best_match] + 0.1 * features
            is_reentry = best_match in self.exited_visitors
            if is_reentry:
                self.exited_visitors.remove(best_match)
            return best_match, is_reentry
        else:
            new_id = f"VIS_{uuid.uuid4().hex[:8]}"
            self.gallery[new_id] = features
            return new_id, False
            
    def mark_exit(self, visitor_id: str):
        self.exited_visitors.add(visitor_id)

def is_staff_member(frame: np.ndarray, bbox: List[int]) -> bool:
    x1, y1, x2, y2 = map(int, bbox)
    x1, y1 = max(0, x1), max(0, y1)
    x2, y2 = min(frame.shape[1], x2), min(frame.shape[0], y2)
    
    crop = frame[y1:y2, x1:x2]
    if crop.size == 0:
        return False
        
    hsv = cv2.cvtColor(crop, cv2.COLOR_BGR2HSV)
    lower_purple = np.array([130, 50, 50])
    upper_purple = np.array([165, 255, 255])
    
    mask = cv2.inRange(hsv, lower_purple, upper_purple)
    purple_ratio = np.sum(mask > 0) / (crop.shape[0] * crop.shape[1] + 1e-6)
    return purple_ratio > 0.15

# --- Group Detection Logic ---
class GroupManager:
    def __init__(self, spatial_threshold=150.0, time_threshold_frames=30):
        self.active_groups: Dict[str, List[Any]] = {} 
        self.track_entry_history: List[Dict[str, Any]] = []
        self.spatial_threshold = spatial_threshold
        self.time_threshold_frames = time_threshold_frames
        
    def assign_group(self, track_id: int, center: np.ndarray, frame_idx: int) -> str:
        for hist in reversed(self.track_entry_history):
            if frame_idx - hist['frame'] > self.time_threshold_frames:
                break
            dist = np.linalg.norm(center - hist['center'])
            if dist < self.spatial_threshold:
                group_id = hist['group_id']
                self.track_entry_history.append({
                    'track_id': track_id, 'center': center, 'frame': frame_idx, 'group_id': group_id
                })
                return group_id
                
        new_group_id = f"GRP_{uuid.uuid4().hex[:6]}"
        self.track_entry_history.append({
            'track_id': track_id, 'center': center, 'frame': frame_idx, 'group_id': new_group_id
        })
        return new_group_id

# --- Main Pipeline ---
API_URL = os.getenv("API_URL", "http://localhost:8000/events/ingest")

def process_video(video_path: str, store_id: str, camera_id: str):
    print(f"Initializing pipeline for {video_path}...")
    
    try:
        model = YOLO('yolov8n.pt')
        tracker = sv.ByteTrack()
        box_annotator = sv.BoundingBoxAnnotator()
        label_annotator = sv.LabelAnnotator()
    except Exception as e:
        print(f"Error initializing models (check weights/dependencies): {e}")
        return

    cap = cv2.VideoCapture(video_path)
    if not cap.isOpened():
        print(f"Failed to open video: {video_path}")
        return

    reid_manager = ReIDManager()
    group_manager = GroupManager()
    zone_manager = ZoneManager()
    
    fps = cap.get(cv2.CAP_PROP_FPS)
    if fps <= 0:
        fps = 30.0
    
    # State tracking
    active_tracks = {} # track_id -> visitor_id
    staff_tracks = set() # track_id -> is staff
    track_group = {} # track_id -> group_id
    visitor_session_seq = {} # visitor_id -> current sequence int
    track_last_seen = {} # track_id -> frame_idx
    
    # Timing and Zone State tracking
    track_zone = {} # track_id -> zone_id
    track_total_entry_time = {} # track_id -> elapsed_seconds when track started
    track_zone_entry_time = {} # track_id -> elapsed_seconds when zone started
    last_dwell_emit = {} # track_id -> elapsed_seconds when last DWELL emitted
    
    events_batch = []
    
    frame_idx = 0
    base_timestamp = datetime.datetime.now(datetime.timezone.utc)
    current_time = base_timestamp.isoformat()
    
    def get_metadata(t_id, v_id):
        seq = visitor_session_seq.get(v_id, 0) + 1
        visitor_session_seq[v_id] = seq
        grp_id = track_group.get(t_id)
        meta = {"session_seq": seq}
        if grp_id:
            meta["group_id"] = grp_id
        return meta

    while cap.isOpened():
        ret, frame = cap.read()
        if not ret:
            break
            
        frame_idx += 1
        elapsed_seconds = frame_idx / fps
        current_time = (base_timestamp + datetime.timedelta(seconds=elapsed_seconds)).isoformat()
        
        results = model(frame, classes=[0], verbose=False)[0]
        detections = sv.Detections.from_ultralytics(results)
        detections = tracker.update_with_detections(detections)
        
        current_frame_tracks = set()
        
        for bbox, _, _, class_id, track_id, _ in detections:
            if track_id is None:
                continue
                
            current_frame_tracks.add(track_id)
            track_last_seen[track_id] = frame_idx
            center = np.array([(bbox[0] + bbox[2])/2, (bbox[1] + bbox[3])/2])
            
            if track_id not in active_tracks:
                is_staff_flag = is_staff_member(frame, bbox)
                if is_staff_flag:
                    staff_tracks.add(track_id)
                
                features = reid_manager.extract_features(frame, bbox)
                visitor_id, is_reentry = reid_manager.identify(features)
                active_tracks[track_id] = visitor_id
                
                grp_id = group_manager.assign_group(track_id, center, frame_idx)
                track_group[track_id] = grp_id
                track_total_entry_time[track_id] = elapsed_seconds
                
                ev = EventSchema(
                    store_id=store_id,
                    camera_id=camera_id,
                    visitor_id=visitor_id,
                    event_type="REENTRY" if is_reentry else "ENTRY",
                    timestamp=current_time,
                    confidence=1.0,
                    is_staff=is_staff_flag,
                    metadata=get_metadata(track_id, visitor_id)
                )
                events_batch.append(ev.model_dump())
            
            visitor_id = active_tracks[track_id]
            is_staff_flag = track_id in staff_tracks
            
            current_zone = zone_manager.get_current_zone(bbox)
            prev_zone = track_zone.get(track_id)
            
            if current_zone != prev_zone:
                if prev_zone is not None:
                    # Exited previous zone
                    z_dwell = int((elapsed_seconds - track_zone_entry_time.get(track_id, elapsed_seconds)) * 1000)
                    ev_exit = EventSchema(
                        store_id=store_id, camera_id=camera_id, visitor_id=visitor_id,
                        event_type="ZONE_EXIT", timestamp=current_time, confidence=1.0,
                        zone_id=prev_zone, is_staff=is_staff_flag, dwell_ms=z_dwell,
                        metadata=get_metadata(track_id, visitor_id)
                    )
                    events_batch.append(ev_exit.model_dump())
                    
                    if prev_zone == "BILLING":
                        ev_abandon = EventSchema(
                            store_id=store_id, camera_id=camera_id, visitor_id=visitor_id,
                            event_type="BILLING_QUEUE_ABANDON", timestamp=current_time, confidence=1.0,
                            zone_id=prev_zone, is_staff=is_staff_flag, dwell_ms=z_dwell,
                            metadata=get_metadata(track_id, visitor_id)
                        )
                        events_batch.append(ev_abandon.model_dump())
                    
                if current_zone is not None:
                    # Entered new zone
                    track_zone[track_id] = current_zone
                    track_zone_entry_time[track_id] = elapsed_seconds
                    last_dwell_emit[track_id] = elapsed_seconds
                    
                    ev_enter = EventSchema(
                        store_id=store_id, camera_id=camera_id, visitor_id=visitor_id,
                        event_type="ZONE_ENTER", timestamp=current_time, confidence=1.0,
                        zone_id=current_zone, is_staff=is_staff_flag,
                        metadata=get_metadata(track_id, visitor_id)
                    )
                    events_batch.append(ev_enter.model_dump())
                    
                    if current_zone == "BILLING":
                        ev_join = EventSchema(
                            store_id=store_id, camera_id=camera_id, visitor_id=visitor_id,
                            event_type="BILLING_QUEUE_JOIN", timestamp=current_time, confidence=1.0,
                            zone_id=current_zone, is_staff=is_staff_flag,
                            metadata=get_metadata(track_id, visitor_id)
                        )
                        events_batch.append(ev_join.model_dump())
                else:
                    track_zone.pop(track_id, None)
                    track_zone_entry_time.pop(track_id, None)
                    last_dwell_emit.pop(track_id, None)
                        
            elif current_zone is not None:
                if elapsed_seconds - last_dwell_emit.get(track_id, elapsed_seconds) >= 30.0:
                    z_dwell = int((elapsed_seconds - track_zone_entry_time.get(track_id, elapsed_seconds)) * 1000)
                    ev_dwell = EventSchema(
                        store_id=store_id, camera_id=camera_id, visitor_id=visitor_id,
                        event_type="ZONE_DWELL", timestamp=current_time, confidence=1.0,
                        zone_id=current_zone, is_staff=is_staff_flag, dwell_ms=z_dwell,
                        metadata=get_metadata(track_id, visitor_id)
                    )
                    events_batch.append(ev_dwell.model_dump())
                    last_dwell_emit[track_id] += 30.0

        # Process Mid-Clip Dropouts
        dropped_tracks = []
        for t_id, last_seen in track_last_seen.items():
            if t_id in active_tracks and (frame_idx - last_seen > 30):
                dropped_tracks.append(t_id)
                
        for t_id in dropped_tracks:
            v_id = active_tracks[t_id]
            is_staff_flag = t_id in staff_tracks
            
            # Emit ZONE_EXIT if in zone
            if t_id in track_zone:
                z_dwell = int((elapsed_seconds - track_zone_entry_time.get(t_id, elapsed_seconds)) * 1000)
                ev_z_exit = EventSchema(
                    store_id=store_id, camera_id=camera_id, visitor_id=v_id,
                    event_type="ZONE_EXIT", timestamp=current_time, confidence=1.0,
                    zone_id=track_zone[t_id], is_staff=is_staff_flag, dwell_ms=z_dwell,
                    metadata=get_metadata(t_id, v_id)
                )
                events_batch.append(ev_z_exit.model_dump())
                
                if track_zone[t_id] == "BILLING":
                    ev_abandon = EventSchema(
                        store_id=store_id, camera_id=camera_id, visitor_id=v_id,
                        event_type="BILLING_QUEUE_ABANDON", timestamp=current_time, confidence=1.0,
                        zone_id=track_zone[t_id], is_staff=is_staff_flag, dwell_ms=z_dwell,
                        metadata=get_metadata(t_id, v_id)
                    )
                    events_batch.append(ev_abandon.model_dump())
                    
                track_zone.pop(t_id, None)
                track_zone_entry_time.pop(t_id, None)
                last_dwell_emit.pop(t_id, None)

            tot_dwell = int((elapsed_seconds - track_total_entry_time.get(t_id, elapsed_seconds)) * 1000)
            ev = EventSchema(
                store_id=store_id, camera_id=camera_id, visitor_id=v_id,
                event_type="EXIT", timestamp=current_time, confidence=1.0,
                is_staff=is_staff_flag, dwell_ms=tot_dwell,
                metadata=get_metadata(t_id, v_id)
            )
            events_batch.append(ev.model_dump())
            reid_manager.mark_exit(v_id)
            
            active_tracks.pop(t_id)
            track_total_entry_time.pop(t_id, None)
            track_last_seen.pop(t_id, None)

        if events_batch:
            try:
                r = requests.post(API_URL, json=events_batch, timeout=2)
                events_batch.clear()
            except Exception as e:
                print(f"API Error: {e}")

    cap.release()
    cv2.destroyAllWindows()
    
    # Emit EXIT for remaining active tracks
    for t_id, v_id in list(active_tracks.items()):
        is_staff_flag = t_id in staff_tracks
        elapsed_seconds = frame_idx / fps
        
        if t_id in track_zone:
            z_dwell = int((elapsed_seconds - track_zone_entry_time.get(t_id, elapsed_seconds)) * 1000)
            ev_zone_exit = EventSchema(
                store_id=store_id, camera_id=camera_id, visitor_id=v_id,
                event_type="ZONE_EXIT", timestamp=current_time, confidence=1.0,
                zone_id=track_zone[t_id], is_staff=is_staff_flag, dwell_ms=z_dwell,
                metadata=get_metadata(t_id, v_id)
            )
            events_batch.append(ev_zone_exit.model_dump())
            
            if track_zone[t_id] == "BILLING":
                ev_abandon = EventSchema(
                    store_id=store_id, camera_id=camera_id, visitor_id=v_id,
                    event_type="BILLING_QUEUE_ABANDON", timestamp=current_time, confidence=1.0,
                    zone_id=track_zone[t_id], is_staff=is_staff_flag, dwell_ms=z_dwell,
                    metadata=get_metadata(t_id, v_id)
                )
                events_batch.append(ev_abandon.model_dump())

        tot_dwell = int((elapsed_seconds - track_total_entry_time.get(t_id, elapsed_seconds)) * 1000)
        ev = EventSchema(
            store_id=store_id, camera_id=camera_id, visitor_id=v_id,
            event_type="EXIT", timestamp=current_time, confidence=1.0,
            is_staff=is_staff_flag, dwell_ms=tot_dwell,
            metadata=get_metadata(t_id, v_id)
        )
        events_batch.append(ev.model_dump())
        reid_manager.mark_exit(v_id)
        
    if events_batch:
        try:
            requests.post(API_URL, json=events_batch, timeout=2)
        except Exception:
            pass
            
    reid_manager.save_state()
    print("Video processing complete.")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--video", required=True, help="Path to CCTV video file")
    parser.add_argument("--store", required=True, help="Store ID")
    parser.add_argument("--camera", required=True, help="Camera ID")
    args = parser.parse_args()
    process_video(args.video, args.store, args.camera)
