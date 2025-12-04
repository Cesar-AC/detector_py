"""
Almacén compartido de detecciones usando archivo JSON.
Permite que Streamlit guarde y la API lea las detecciones.
"""
import json
import os
import threading
from datetime import datetime
from pathlib import Path

# Archivo de almacenamiento
STORE_FILE = Path(__file__).parent / "detection_store.json"
LOCK = threading.Lock()

def _read_store():
    """Lee el almacén desde archivo"""
    try:
        if STORE_FILE.exists():
            with open(STORE_FILE, 'r', encoding='utf-8') as f:
                return json.load(f)
    except:
        pass
    return {"detections": [], "last_with_objects": None}

def _write_store(data):
    """Escribe al almacén"""
    try:
        with open(STORE_FILE, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False)
    except Exception as e:
        print(f"Error escribiendo store: {e}")

def add_detection(detection_data: dict):
    """Agrega una detección al almacén"""
    with LOCK:
        store = _read_store()
        
        # Agregar timestamp si no tiene
        if "timestamp_iso" not in detection_data:
            detection_data["timestamp_iso"] = datetime.now().isoformat()
        if "timestamp_file" not in detection_data:
            detection_data["timestamp_file"] = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        # Mantener solo últimas 30 detecciones para no crecer demasiado
        store["detections"].append(detection_data)
        if len(store["detections"]) > 30:
            store["detections"] = store["detections"][-30:]
        
        # Si tiene objetos, guardar como última
        if detection_data.get("detection_count", 0) > 0:
            store["last_with_objects"] = detection_data
            print(f"✅ Detección guardada: {detection_data['detection_count']} objetos")
        
        _write_store(store)

def get_latest(only_with_detections: bool = True):
    """Obtiene la última detección"""
    with LOCK:
        store = _read_store()
        if only_with_detections:
            return store.get("last_with_objects")
        detections = store.get("detections", [])
        return detections[-1] if detections else None

def get_recent(seconds: int = 10, only_with_detections: bool = True):
    """Obtiene detecciones de los últimos N segundos"""
    with LOCK:
        store = _read_store()
        detections = store.get("detections", [])
        
        now = datetime.now()
        recent = []
        
        for det in detections:
            try:
                ts_str = det.get("timestamp_iso") or det.get("timestamp", "")
                if ts_str:
                    ts = datetime.fromisoformat(ts_str.replace('Z', '+00:00').split('+')[0])
                    delta = (now - ts).total_seconds()
                    if delta <= seconds:
                        if not only_with_detections or det.get("detection_count", 0) > 0:
                            recent.append(det)
            except:
                pass
        
        return recent

def get_stats():
    """Estadísticas del almacén"""
    with LOCK:
        store = _read_store()
        dets = store.get("detections", [])
        with_objects = sum(1 for d in dets if d.get("detection_count", 0) > 0)
        return {
            "total_entries": len(dets),
            "entries_with_detections": with_objects,
            "has_last_detection": store.get("last_with_objects") is not None
        }

def clear_old(max_age_seconds: int = 60):
    """Limpia entradas más antiguas que max_age_seconds"""
    with LOCK:
        store = _read_store()
        detections = store.get("detections", [])
        
        now = datetime.now()
        recent = []
        
        for det in detections:
            try:
                ts_str = det.get("timestamp_iso") or det.get("timestamp", "")
                if ts_str:
                    ts = datetime.fromisoformat(ts_str.replace('Z', '+00:00').split('+')[0])
                    delta = (now - ts).total_seconds()
                    if delta <= max_age_seconds:
                        recent.append(det)
            except:
                recent.append(det)  # Mantener si no podemos parsear
        
        store["detections"] = recent
        _write_store(store)

def clear_store():
    """Limpia el almacén completamente"""
    with LOCK:
        _write_store({"detections": [], "last_with_objects": None})
