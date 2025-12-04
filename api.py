from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional
import uvicorn
import cv2
import numpy as np
import base64
import os
from datetime import datetime
from collections import deque
import threading
from vision_agent import VisionAgent
from audio_module import get_audio_module, translate_class
from config import Config
import shared_store  # Para compartir detecciones con Streamlit
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ============================================================
# HISTORIAL DE DETECCIONES PARA N8N
# ============================================================
class DetectionHistory:
    """
    Almacena las últimas detecciones realizadas por Streamlit.
    n8n puede consultar este historial en lugar de capturar nueva imagen.
    """
    def __init__(self, max_entries=100):
        self.history = deque(maxlen=max_entries)
        self.lock = threading.Lock()
        self.last_with_detections = None  # Última entrada con objetos detectados
    
    def add_entry(self, detections: list, frame: np.ndarray, annotated_frame: np.ndarray = None):
        """Agrega una nueva entrada al historial"""
        with self.lock:
            timestamp = datetime.now()
            
            # Codificar imágenes a base64
            _, orig_buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
            original_base64 = base64.b64encode(orig_buffer).decode('utf-8')
            
            annotated_base64 = None
            if annotated_frame is not None:
                _, annot_buffer = cv2.imencode('.jpg', annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
                annotated_base64 = base64.b64encode(annot_buffer).decode('utf-8')
            
            height, width = frame.shape[:2]
            
            entry = {
                "timestamp": timestamp,
                "timestamp_iso": timestamp.isoformat(),
                "timestamp_file": timestamp.strftime("%Y%m%d_%H%M%S"),
                "detections": detections,
                "detection_count": len(detections),
                "original_image_base64": original_base64,
                "annotated_image_base64": annotated_base64,
                "image_dimensions": {"width": width, "height": height}
            }
            
            self.history.append(entry)
            
            # Guardar referencia a última detección con objetos
            if len(detections) > 0:
                self.last_with_detections = entry
                logger.info(f"📸 Historial: {len(detections)} objetos guardados")
    
    def get_latest(self, only_with_detections: bool = False):
        """Obtiene la entrada más reciente"""
        with self.lock:
            if only_with_detections:
                return self.last_with_detections
            return self.history[-1] if self.history else None
    
    def get_recent(self, seconds: int = 10, only_with_detections: bool = False):
        """Obtiene entradas de los últimos N segundos"""
        with self.lock:
            now = datetime.now()
            recent = []
            for entry in reversed(self.history):
                delta = (now - entry["timestamp"]).total_seconds()
                if delta <= seconds:
                    if not only_with_detections or entry["detection_count"] > 0:
                        recent.append(entry)
                else:
                    break
            return list(reversed(recent))
    
    def get_stats(self):
        """Estadísticas del historial"""
        with self.lock:
            total = len(self.history)
            with_detections = sum(1 for e in self.history if e["detection_count"] > 0)
            return {
                "total_entries": total,
                "entries_with_detections": with_detections,
                "has_last_detection": self.last_with_detections is not None
            }

# Instancia global del historial
detection_history = DetectionHistory()

app = FastAPI(title="Visual Assistant API", version="1.0.0")

# CORS para permitir llamadas desde n8n
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Inicializar agentes
vision_agent = VisionAgent()

# Obtener audio module singleton
audio_module = get_audio_module()

# Por ahora deshabilitamos Ollama y Postgres
USE_OLLAMA = False
USE_DB = False

language_agent = None
db_manager = None

# Modelos Pydantic
class Detection(BaseModel):
    class_name: str
    confidence: float
    bbox: List[int]
    position: str
    distance: str

class DetectionRequest(BaseModel):
    image_base64: str

class DescriptionRequest(BaseModel):
    detections: List[dict]
    mode: str = "basica"

class SpeechRequest(BaseModel):
    text: str

class EventLog(BaseModel):
    user_id: int
    event_type: str
    description: str
    metadata: Optional[dict] = None


class ProcessRequest(BaseModel):
    image_base64: str
    source: Optional[str] = None
    mode: Optional[str] = "basica"
    notify: Optional[bool] = False
    save: Optional[bool] = False

# Endpoints
@app.get("/")
async def root():
    return {
        "message": "Visual Assistant API",
        "version": "1.0.0",
        "status": "running"
    }

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "yolo_loaded": vision_agent.model is not None,
        "ollama_available": language_agent is not None,
        "database_connected": (db_manager.conn is not None) if db_manager else False
    }

@app.post("/api/detect")
async def detect_objects(request: DetectionRequest):
    """
    Detecta objetos en una imagen codificada en base64
    """
    try:
        # Decodificar imagen
        img_data = base64.b64decode(request.image_base64)
        nparr = np.frombuffer(img_data, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if frame is None:
            raise HTTPException(status_code=400, detail="Invalid image data")
        
        # Procesar frame
        detections = vision_agent.process_frame(frame)
        
        return {
            "success": True,
            "detections": detections,
            "count": len(detections)
        }
    
    except Exception as e:
        logger.error(f"Error en detección: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/describe")
async def generate_description(request: DescriptionRequest):
    """
    Genera una descripción en lenguaje natural de las detecciones
    """
    try:
        if language_agent:
            description = language_agent.generate_description(
                request.detections, 
                mode=request.mode
            )
        else:
            # Fallback simple: lista únicas de clases
            unique = list({d.get('class', 'objeto') for d in request.detections})
            description = f"Detecto: {', '.join(unique)}."
        
        return {
            "success": True,
            "description": description
        }
    
    except Exception as e:
        logger.error(f"Error generando descripción: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/speak")
async def text_to_speech(request: SpeechRequest):
    """
    Convierte texto a voz (añade a la cola de reproducción)
    """
    try:
        logger.info(f"/api/speak recibido. Encolando texto TTS (len={len(request.text)})")
        audio_module.speak(request.text)
        
        return {
            "success": True,
            "message": "Audio queued for playback"
        }
    
    except Exception as e:
        logger.error(f"Error en TTS: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/log-event")
async def log_event(event: EventLog):
    """
    Registra un evento en la base de datos
    """
    try:
        if db_manager:
            db_manager.log_event(
                user_id=event.user_id,
                event_type=event.event_type,
                description=event.description,
                metadata=event.metadata
            )
            return {
                "success": True,
                "message": "Event logged successfully"
            }
        else:
            return {
                "success": False,
                "message": "Database disabled in current configuration"
            }
    
    except Exception as e:
        logger.error(f"Error logging event: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.post("/api/analyze-scene")
async def analyze_scene(request: DetectionRequest):
    """
    Endpoint completo: detecta, describe y habla
    """
    try:
        # 1. Detectar objetos
        img_data = base64.b64decode(request.image_base64)
        nparr = np.frombuffer(img_data, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if frame is None:
            raise HTTPException(status_code=400, detail="Invalid image data")
        
        detections = vision_agent.process_frame(frame)
        
        # 2. Generar descripción
        if language_agent:
            description = language_agent.generate_description(detections, mode="basica")
        else:
            unique = list({d.get('class', 'objeto') for d in detections})
            description = f"Detecto: {', '.join(unique)}."

        # 3. Reproducir audio por detección (mensajes posicionales)
        try:
            for d in detections:
                cls = d.get('class', 'objeto')
                pos = d.get('position', 'frente')
                audio_module.speak_detection(cls, pos)
        except Exception as e:
            logger.warning(f"Error TTS en analyze-scene: {e}")
        
        # 4. Identificar objetos peligrosos
        dangerous_objects = [
            d for d in detections 
            if d['class'] in ['car', 'truck', 'bus', 'motorcycle', 'bicycle', 'knife', 'scissors']
        ]
        
        return {
            "success": True,
            "detections": detections,
            "description": description,
            "dangerous_objects": dangerous_objects,
            "alert": len(dangerous_objects) > 0
        }
    
    except Exception as e:
        logger.error(f"Error en análisis de escena: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/api/process")
async def process_webhook(request: ProcessRequest):
    """
    Endpoint pensado para ser consumido por n8n: recibe una imagen en base64,
    ejecuta detección, genera descripción (fallback si no hay LLM) y encola TTS.
    Opciones:
      - mode: 'basica'|'detallada'
      - notify: si True, devuelve campo 'alert' y puede usarse para notificaciones
      - save: si True, intentará guardar log en DB (si DB activa)
    """
    try:
        img_data = base64.b64decode(request.image_base64)
        nparr = np.frombuffer(img_data, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)

        if frame is None:
            raise HTTPException(status_code=400, detail="Invalid image data")

        detections = vision_agent.process_frame(frame)

        # Generar descripción
        if language_agent:
            description = language_agent.generate_description(detections, mode=request.mode)
        else:
            items = [d.get('class') for d in detections]
            unique_items = list(dict.fromkeys(items))
            description = f"Detecto: {', '.join(unique_items)}." if unique_items else "No detecto nada relevante."

        # Reproducir audio por detección (con throttling integrado)
        try:
            for d in detections:
                cls = d.get('class', 'objeto')
                pos = d.get('position', 'frente')
                audio_module.speak_detection(cls, pos)
        except Exception as e:
            logger.warning(f"Error TTS: {e}")

        dangerous_objects = [d for d in detections if d['class'] in ['car','truck','bus','motorcycle','knife','scissors']]

        return {
            "success": True,
            "detections": detections,
            "count": len(detections),
            "description": description,
            "dangerous_objects": dangerous_objects,
            "alert": len(dangerous_objects) > 0
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error procesando webhook: {e}")
        raise HTTPException(status_code=500, detail=str(e))

@app.get("/api/stats")
async def get_statistics():
    """
    Obtiene estadísticas de uso del sistema
    """
    try:
        # Aquí podrías consultar la BD para obtener estadísticas
        return {
            "success": True,
            "stats": {
                "total_detections": 0,  # Implementar query real
                "total_events": 0,
                "active_users": 0
            }
        }
    except Exception as e:
        logger.error(f"Error obteniendo estadísticas: {e}")
        raise HTTPException(status_code=500, detail=str(e))


# ============================================================
# ENDPOINTS PARA N8N - REGISTRO Y ENTRENAMIENTO
# ============================================================

class N8NDatasetRequest(BaseModel):
    """Request para captura de datos de entrenamiento"""
    image_base64: str
    save_image: Optional[bool] = True
    include_annotated: Optional[bool] = True

@app.post("/api/n8n/capture")
async def n8n_capture_for_dataset(request: N8NDatasetRequest):
    """
    Endpoint especializado para n8n que:
    1. Detecta objetos en la imagen
    2. Retorna datos formateados para Excel (CSV)
    3. Retorna imagen original y anotada en base64
    4. Incluye timestamp para registro temporal
    
    Ideal para crear dataset de entrenamiento.
    """
    try:
        timestamp = datetime.now().isoformat()
        timestamp_file = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Decodificar imagen
        img_data = base64.b64decode(request.image_base64)
        nparr = np.frombuffer(img_data, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if frame is None:
            raise HTTPException(status_code=400, detail="Invalid image data")
        
        # Obtener dimensiones
        height, width = frame.shape[:2]
        
        # Procesar detecciones
        detections = vision_agent.process_frame(frame)
        
        # Crear imagen anotada con bounding boxes
        annotated_frame = frame.copy()
        for det in detections:
            bbox = det.get('bbox', [0, 0, 0, 0])
            x1, y1, x2, y2 = bbox
            cls = det.get('class', 'unknown')
            conf = det.get('confidence', 0)
            pos = det.get('position', 'frente')
            
            # Color según posición
            if pos == 'izquierda':
                color = (255, 100, 100)  # Azul
            elif pos == 'derecha':
                color = (100, 100, 255)  # Rojo
            else:
                color = (100, 255, 100)  # Verde
            
            # Dibujar bbox
            cv2.rectangle(annotated_frame, (x1, y1), (x2, y2), color, 2)
            
            # Etiqueta
            label = f"{cls} {conf:.0%} ({pos})"
            cv2.putText(annotated_frame, label, (x1, y1 - 10),
                       cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
        
        # Codificar imágenes a base64
        _, orig_buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
        original_base64 = base64.b64encode(orig_buffer).decode('utf-8')
        
        _, annot_buffer = cv2.imencode('.jpg', annotated_frame, [cv2.IMWRITE_JPEG_QUALITY, 90])
        annotated_base64 = base64.b64encode(annot_buffer).decode('utf-8')
        
        # Formatear detecciones para Excel
        excel_rows = []
        for i, det in enumerate(detections):
            cls_en = det.get('class', 'unknown')
            cls_es = translate_class(cls_en)
            bbox = det.get('bbox', [0, 0, 0, 0])
            
            row = {
                "timestamp": timestamp,
                "detection_id": i + 1,
                "class_en": cls_en,
                "class_es": cls_es,
                "confidence": round(det.get('confidence', 0), 4),
                "position": det.get('position', 'frente'),
                "distance": det.get('distance', 'unknown'),
                "bbox_x1": bbox[0],
                "bbox_y1": bbox[1],
                "bbox_x2": bbox[2],
                "bbox_y2": bbox[3],
                "image_width": width,
                "image_height": height,
                "image_filename": f"capture_{timestamp_file}.jpg"
            }
            excel_rows.append(row)
        
        # Si no hay detecciones, agregar fila vacía para registro
        if not excel_rows:
            excel_rows.append({
                "timestamp": timestamp,
                "detection_id": 0,
                "class_en": "none",
                "class_es": "ninguno",
                "confidence": 0,
                "position": "n/a",
                "distance": "n/a",
                "bbox_x1": 0,
                "bbox_y1": 0,
                "bbox_x2": 0,
                "bbox_y2": 0,
                "image_width": width,
                "image_height": height,
                "image_filename": f"capture_{timestamp_file}.jpg"
            })
        
        return {
            "success": True,
            "timestamp": timestamp,
            "timestamp_file": timestamp_file,
            "detection_count": len(detections),
            "excel_rows": excel_rows,
            "original_image_base64": original_base64,
            "annotated_image_base64": annotated_base64,
            "image_dimensions": {"width": width, "height": height},
            "summary": {
                "objects_detected": list(set(d.get('class', '') for d in detections)),
                "positions": {
                    "izquierda": len([d for d in detections if d.get('position') == 'izquierda']),
                    "frente": len([d for d in detections if d.get('position') == 'frente']),
                    "derecha": len([d for d in detections if d.get('position') == 'derecha'])
                }
            }
        }
    
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error en n8n/capture: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/api/n8n/test-capture")
async def n8n_test_capture():
    """
    Endpoint de prueba que captura desde la webcam local.
    Útil para probar el flujo sin enviar imagen.
    """
    try:
        cap = cv2.VideoCapture(0)
        if not cap.isOpened():
            return {"success": False, "error": "No se pudo abrir la cámara"}
        
        ret, frame = cap.read()
        cap.release()
        
        if not ret:
            return {"success": False, "error": "No se pudo capturar frame"}
        
        # Codificar a base64 y procesar
        _, buffer = cv2.imencode('.jpg', frame)
        img_base64 = base64.b64encode(buffer).decode('utf-8')
        
        # Llamar al endpoint principal
        request = N8NDatasetRequest(image_base64=img_base64)
        return await n8n_capture_for_dataset(request)
    
    except Exception as e:
        logger.error(f"Error en test-capture: {e}")
        return {"success": False, "error": str(e)}


# ============================================================
# ENDPOINTS PARA N8N - HISTORIAL DE DETECCIONES (usando shared_store)
# ============================================================

@app.get("/api/n8n/history/latest")
async def n8n_get_latest_detection(only_with_detections: bool = True):
    """
    🎯 ENDPOINT PRINCIPAL PARA N8N
    
    Obtiene la última detección realizada por Streamlit (desde archivo compartido).
    
    Params:
        only_with_detections: Si es True, solo retorna si hubo objetos detectados
    
    Usar en n8n: http://host.docker.internal:8000/api/n8n/history/latest?only_with_detections=true
    """
    try:
        # Limpiar entradas antiguas primero
        shared_store.clear_old(max_age_seconds=60)
        
        # Obtener del archivo compartido
        entry = shared_store.get_latest(only_with_detections=only_with_detections)
        
        if entry is None:
            return {
                "success": False,
                "has_detections": False,
                "message": "No hay detecciones en el historial compartido",
                "detection_count": 0,
                "excel_rows": []
            }
        
        # Formatear para Excel - UNA FILA POR CADA DETECCIÓN
        excel_rows = _format_detections_for_excel(entry)
        
        return {
            "success": True,
            "has_detections": entry.get("detection_count", 0) > 0,
            "timestamp": entry.get("timestamp_iso", ""),
            "timestamp_file": entry.get("timestamp_file", ""),
            "detection_count": entry.get("detection_count", 0),
            "excel_rows": excel_rows,
            "original_image_base64": entry.get("original_image_base64"),
            "annotated_image_base64": entry.get("annotated_image_base64"),
            "image_dimensions": entry.get("image_dimensions"),
            "summary": {
                "objects_detected": list(set(d.get('class', '') for d in entry.get("detections", []))),
                "positions": {
                    "izquierda": len([d for d in entry.get("detections", []) if d.get('position') == 'izquierda']),
                    "frente": len([d for d in entry.get("detections", []) if d.get('position') == 'frente']),
                    "derecha": len([d for d in entry.get("detections", []) if d.get('position') == 'derecha'])
                }
            }
        }
    
    except Exception as e:
        logger.error(f"Error obteniendo última detección: {e}")
        return {"success": False, "error": str(e)}


@app.get("/api/n8n/history/recent")
async def n8n_get_recent_detections(seconds: int = 10, only_with_detections: bool = True):
    """
    Obtiene todas las detecciones de los últimos N segundos.
    
    Params:
        seconds: Ventana de tiempo (default 10 segundos)
        only_with_detections: Solo incluir frames con objetos detectados
    """
    try:
        entries = shared_store.get_recent(seconds=seconds, only_with_detections=only_with_detections)
        
        if not entries:
            return {
                "success": False,
                "message": f"No hay detecciones en los últimos {seconds} segundos",
                "entries": [],
                "total_detections": 0
            }
        
        # Consolidar todas las detecciones
        all_detections = []
        all_excel_rows = []
        
        for entry in entries:
            for det in entry.get("detections", []):
                det_copy = det.copy()
                det_copy["capture_timestamp"] = entry.get("timestamp_iso", "")
                all_detections.append(det_copy)
            
            excel_rows = _format_detections_for_excel(entry)
            all_excel_rows.extend(excel_rows)
        
        # Usar la imagen más reciente con detecciones
        latest_with_objects = None
        for entry in reversed(entries):
            if entry.get("detection_count", 0) > 0:
                latest_with_objects = entry
                break
        
        return {
            "success": True,
            "time_window_seconds": seconds,
            "entries_count": len(entries),
            "total_detections": len(all_detections),
            "excel_rows": all_excel_rows,
            "original_image_base64": latest_with_objects.get("original_image_base64") if latest_with_objects else None,
            "annotated_image_base64": latest_with_objects.get("annotated_image_base64") if latest_with_objects else None,
            "image_dimensions": latest_with_objects.get("image_dimensions") if latest_with_objects else None,
            "summary": {
                "unique_objects": list(set(d.get('class', '') for d in all_detections)),
                "total_by_class": _count_by_class(all_detections)
            }
        }
    
    except Exception as e:
        logger.error(f"Error obteniendo detecciones recientes: {e}")
        return {"success": False, "error": str(e)}


@app.get("/api/n8n/history/stats")
async def n8n_get_history_stats():
    """Obtiene estadísticas del historial de detecciones"""
    return {
        "success": True,
        "stats": shared_store.get_stats()
    }


@app.post("/api/n8n/history/add")
async def n8n_add_to_history(request: N8NDatasetRequest):
    """
    Agrega manualmente una detección al historial compartido.
    """
    try:
        img_data = base64.b64decode(request.image_base64)
        nparr = np.frombuffer(img_data, np.uint8)
        frame = cv2.imdecode(nparr, cv2.IMREAD_COLOR)
        
        if frame is None:
            raise HTTPException(status_code=400, detail="Invalid image data")
        
        # Procesar detecciones
        detections = vision_agent.process_frame(frame)
        
        # Crear imagen anotada
        annotated = _create_annotated_frame(frame, detections)
        
        # Codificar imágenes
        _, orig_buffer = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 85])
        original_b64 = base64.b64encode(orig_buffer).decode('utf-8')
        
        _, annot_buffer = cv2.imencode('.jpg', annotated, [cv2.IMWRITE_JPEG_QUALITY, 85])
        annotated_b64 = base64.b64encode(annot_buffer).decode('utf-8')
        
        height, width = frame.shape[:2]
        
        # Agregar al historial compartido
        data = {
            "detections": detections,
            "original_image_base64": original_b64,
            "annotated_image_base64": annotated_b64,
            "image_dimensions": {"width": width, "height": height},
            "detection_count": len(detections)
        }
        shared_store.add_detection(data)
        
        return {
            "success": True,
            "message": "Detección agregada al historial compartido",
            "detection_count": len(detections)
        }
    
    except Exception as e:
        logger.error(f"Error agregando al historial: {e}")
        return {"success": False, "error": str(e)}


def _format_detections_for_excel(entry: dict) -> list:
    """Formatea las detecciones de una entrada para Excel - SOLO detecciones reales"""
    excel_rows = []
    dims = entry.get("image_dimensions", {"width": 640, "height": 480})
    
    # Solo procesar si hay detecciones reales
    detections = entry.get("detections", [])
    if not detections:
        return []  # Retornar lista vacía, NO filas con "none"
    
    for i, det in enumerate(detections):
        cls_en = det.get('class', 'unknown')
        cls_es = translate_class(cls_en)
        bbox = det.get('bbox', [0, 0, 0, 0])
        
        row = {
            "timestamp": entry.get("timestamp_iso", entry.get("timestamp", "")),
            "detection_id": i + 1,
            "class_en": cls_en,
            "class_es": cls_es,
            "confidence": round(det.get('confidence', 0), 4),
            "position": det.get('position', 'frente'),
            "distance": det.get('distance', 'unknown'),
            "bbox_x1": bbox[0],
            "bbox_y1": bbox[1],
            "bbox_x2": bbox[2],
            "bbox_y2": bbox[3],
            "image_width": dims.get("width", 640),
            "image_height": dims.get("height", 480),
            "image_filename": f"capture_{entry.get('timestamp_file', 'unknown')}.jpg"
        }
        excel_rows.append(row)
    
    return excel_rows


def _count_by_class(detections: list) -> dict:
    """Cuenta detecciones por clase"""
    counts = {}
    for det in detections:
        cls = det.get('class', 'unknown')
        counts[cls] = counts.get(cls, 0) + 1
    return counts


def _create_annotated_frame(frame: np.ndarray, detections: list) -> np.ndarray:
    """Crea una copia del frame con bounding boxes dibujados"""
    annotated = frame.copy()
    for det in detections:
        bbox = det.get('bbox', [0, 0, 0, 0])
        x1, y1, x2, y2 = bbox
        cls = det.get('class', 'unknown')
        conf = det.get('confidence', 0)
        pos = det.get('position', 'frente')
        
        # Color según posición
        if pos == 'izquierda':
            color = (255, 100, 100)
        elif pos == 'derecha':
            color = (100, 100, 255)
        else:
            color = (100, 255, 100)
        
        cv2.rectangle(annotated, (x1, y1), (x2, y2), color, 2)
        label = f"{cls} {conf:.0%} ({pos})"
        cv2.putText(annotated, label, (x1, y1 - 10),
                   cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
    
    return annotated

if __name__ == "__main__":
    uvicorn.run(
        "api:app", 
        host="0.0.0.0", 
        port=8000, 
        reload=True,
        log_level="info"
    )
