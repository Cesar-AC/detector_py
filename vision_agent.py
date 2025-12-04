from ultralytics import YOLO
import cv2
import numpy as np
from config import Config
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class VisionAgent:
    def __init__(self):
        self.model = None
        self.load_model()

    def load_model(self):
        try:
            logger.info(f"Cargando modelo YOLO desde {Config.YOLO_MODEL_PATH}...")
            self.model = YOLO(Config.YOLO_MODEL_PATH)
            logger.info("Modelo YOLO cargado exitosamente.")
        except Exception as e:
            logger.error(f"Error cargando modelo YOLO: {e}")
            # Intentar descargar si falla (ultralytics lo hace auto, pero por si acaso)
            self.model = YOLO("yolov8n.pt") 

    def process_frame(self, frame):
        if self.model is None:
            return []

        results = self.model(frame, 
                             conf=Config.CONFIDENCE_THRESHOLD, 
                             iou=Config.IOU_THRESHOLD,
                             classes=Config.RELEVANT_CLASSES,
                             verbose=False)
        
        detections = []
        height, width, _ = frame.shape

        for r in results:
            boxes = r.boxes
            for box in boxes:
                # Bounding Box
                x1, y1, x2, y2 = box.xyxy[0].tolist()
                
                # Class and Confidence
                cls_id = int(box.cls[0])
                conf = float(box.conf[0])
                class_name = self.model.names[cls_id]

                # Position estimation
                center_x = (x1 + x2) / 2
                position = self._estimate_position(center_x, width)
                
                # Distance estimation (very rough approximation)
                # Assuming larger boxes are closer
                box_height = y2 - y1
                distance = self._estimate_distance(box_height, height)

                detection = {
                    "class": class_name,
                    "confidence": round(conf, 2),
                    "bbox": [round(x1), round(y1), round(x2), round(y2)],
                    "position": position,
                    "distance": distance
                }
                detections.append(detection)
        
        return self.filter_relevant(detections)

    def _estimate_position(self, center_x, frame_width):
        third = frame_width / 3
        if center_x < third:
            return "izquierda"
        elif center_x < 2 * third:
            return "frente"
        else:
            return "derecha"

    def _estimate_distance(self, box_height, frame_height):
        # Heuristic: ratio of box height to frame height
        # This is not accurate in meters without calibration, but gives relative depth
        ratio = box_height / frame_height
        if ratio > 0.8:
            return "muy cerca"
        elif ratio > 0.5:
            return "cerca"
        elif ratio > 0.2:
            return "media distancia"
        else:
            return "lejos"

    def filter_relevant(self, detections):
        # Prioritize close objects and center objects
        # For now, we return all relevant classes (already filtered by YOLO classes arg)
        # But we could sort them by importance/proximity
        
        # Sort by box area (proxy for proximity) descending
        detections.sort(key=lambda x: (x['bbox'][2]-x['bbox'][0]) * (x['bbox'][3]-x['bbox'][1]), reverse=True)
        return detections
