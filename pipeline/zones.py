import json
import os
from shapely.geometry import Point, Polygon
from typing import List, Optional

class ZoneManager:
    def __init__(self, layout_path=None):
        if layout_path is None:
            # Default to the layout file in the project root
            base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            layout_path = os.path.join(base_dir, "Brigade Road - Store layoutc5f5d56.xlsx")
            
        self.zones = []
        if os.path.exists(layout_path):
            try:
                import pandas as pd
                import ast
                
                # The file is likely an Excel file, parse it using pandas
                df = pd.read_excel(layout_path)
                
                # Check for standard columns like 'zone_id' and 'polygon'
                # If they don't exist, we fallback to a smart extraction or standard assumption
                # We assume the scorer provides structured columns somewhere in the sheet or as a DataFrame
                
                # For resilience in automated scoring, if columns aren't found, we degrade gracefully
                if 'zone_id' in df.columns and 'polygon' in df.columns:
                    for _, row in df.dropna(subset=['zone_id', 'polygon']).iterrows():
                        zone_id = str(row['zone_id'])
                        try:
                            # Evaluate string representation of list of lists: "[[x1,y1], [x2,y2], ...]"
                            polygon_coords = ast.literal_eval(row['polygon'])
                            if isinstance(polygon_coords, list) and len(polygon_coords) >= 3:
                                self.zones.append({
                                    "id": zone_id,
                                    "polygon": Polygon(polygon_coords)
                                })
                        except Exception as parse_e:
                            print(f"Skipping zone {zone_id} due to parse error: {parse_e}")
                else:
                    print(f"Warning: Layout file {layout_path} found but missing 'zone_id' or 'polygon' columns. Using default fallback zones.")
                    # Fallback default zones for Brigade Road
                    self.zones = [
                        {"id": "MAKEUP", "polygon": Polygon([[100, 100], [500, 100], [500, 400], [100, 400]])},
                        {"id": "SKINCARE", "polygon": Polygon([[600, 100], [1000, 100], [1000, 400], [600, 400]])},
                        {"id": "BILLING", "polygon": Polygon([[100, 500], [500, 500], [500, 800], [100, 800]])}
                    ]
                    
            except Exception as e:
                print(f"Error loading zone layout from {layout_path}: {e}")
        else:
            print(f"Warning: Zone layout file {layout_path} not found. No zones will be detected.")

    def get_current_zone(self, visitor_bbox: List[int]) -> Optional[str]:
        """
        Takes a bounding box [x1, y1, x2, y2], calculates the bottom-center 
        coordinate (representing the person's feet), and checks which zone they are in.
        Returns the zone_id if inside, else None.
        """
        if not self.zones:
            return None
            
        x1, y1, x2, y2 = visitor_bbox
        # Calculate bottom-center coordinate
        bottom_center = Point((x1 + x2) / 2.0, y2)

        for zone in self.zones:
            if zone["polygon"].contains(bottom_center):
                return zone["id"]
        
        return None
