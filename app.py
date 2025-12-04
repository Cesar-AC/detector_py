import streamlit as st
import cv2
import numpy as np
import av
import base64
import time
from datetime import datetime
from streamlit_webrtc import webrtc_streamer, VideoTransformerBase, RTCConfiguration, WebRtcMode
from config import Config
from vision_agent import VisionAgent
from audio_module import get_audio_module, translate_class
import shared_store  # Almacén compartido con la API

# Configuración de página
st.set_page_config(
    page_title="Asistente Visual",
    layout="centered",
    initial_sidebar_state="collapsed"
)

# CSS minimalista
st.markdown("""
<style>
    .stApp { background: #1a1a2e; color: #fff; }
    #MainMenu, footer, header { visibility: hidden; }
    h1 { color: #00ff88 !important; text-align: center; font-size: 1.5rem !important; }
    .block-container { padding: 0.5rem; }
</style>
""", unsafe_allow_html=True)

# Agentes
@st.cache_resource
def get_vision_agent():
    return VisionAgent()

vision_agent = get_vision_agent()
audio = get_audio_module()


class VideoProcessor(VideoTransformerBase):
    """Procesador OPTIMIZADO - Rápido y estable"""
    
    def __init__(self):
        self.frame_count = 0
        self.process_every = 4  # Procesar 1 de cada 4 frames
        self.last_save = 0
        self.save_cooldown = 3.0  # Guardar cada 3 segundos máximo
        self.last_detections = []
    
    def recv(self, frame):
        try:
            img = frame.to_ndarray(format="bgr24")
            img = cv2.flip(img, 1)
            self.frame_count += 1
            
            # Skip frames para rendimiento
            if self.frame_count % self.process_every != 0:
                # Dibujar últimas detecciones conocidas
                for d in self.last_detections:
                    self._draw_detection(img, d)
                return av.VideoFrame.from_ndarray(img, format="bgr24")
            
            # Detección YOLO
            try:
                detections = vision_agent.process_frame(img)
                self.last_detections = detections
            except:
                detections = self.last_detections
            
            # Dibujar
            for d in detections:
                self._draw_detection(img, d)
                # TTS
                try:
                    audio.speak_detection(d.get('class', ''), d.get('position', 'frente'))
                except:
                    pass
            
            # Guardar si hay detecciones y pasó el cooldown
            now = time.time()
            if detections and (now - self.last_save) >= self.save_cooldown:
                self.last_save = now
                self._save(detections, img)
            
            return av.VideoFrame.from_ndarray(img, format="bgr24")
        except:
            return frame
    
    def _draw_detection(self, img, d):
        x1, y1, x2, y2 = d.get('bbox', [0,0,0,0])
        cls = d.get('class', '?')
        conf = d.get('confidence', 0)
        pos = d.get('position', 'frente')
        
        colors = {'izquierda': (255,100,100), 'frente': (100,255,100), 'derecha': (100,100,255)}
        color = colors.get(pos, (100,255,100))
        
        cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
        cv2.putText(img, f"{cls} {conf:.0%}", (x1, y1-8), 
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, color, 2)
    
    def _save(self, detections, img):
        """Guarda detección en el store global - SOLO si hay detecciones reales"""
        try:
            # Filtrar solo detecciones válidas (con clase real, no vacía)
            valid_detections = [d for d in detections if d.get('class') and d.get('class') != 'none']
            
            if not valid_detections:
                return  # No guardar si no hay detecciones válidas
            
            ts = datetime.now()
            h, w = img.shape[:2]
            
            # Imagen a base64
            _, buf = cv2.imencode('.jpg', img, [cv2.IMWRITE_JPEG_QUALITY, 75])
            img_b64 = base64.b64encode(buf).decode()
            
            # Filas para Excel - solo detecciones válidas
            rows = []
            for i, d in enumerate(valid_detections):
                cls = d.get('class', 'unknown')
                bbox = d.get('bbox', [0,0,0,0])
                rows.append({
                    "timestamp": ts.isoformat(),
                    "detection_id": i + 1,
                    "class_en": cls,
                    "class_es": translate_class(cls),
                    "confidence": round(d.get('confidence', 0), 3),
                    "position": d.get('position', 'frente'),
                    "distance": d.get('distance', 'unknown'),
                    "bbox_x1": bbox[0], "bbox_y1": bbox[1],
                    "bbox_x2": bbox[2], "bbox_y2": bbox[3],
                    "image_width": w, "image_height": h,
                    "image_filename": f"det_{ts.strftime('%Y%m%d_%H%M%S')}.jpg"
                })
            
            data = {
                "success": True,
                "has_detections": True,
                "timestamp": ts.isoformat(),
                "timestamp_iso": ts.isoformat(),
                "timestamp_file": ts.strftime("%Y%m%d_%H%M%S"),
                "detection_count": len(valid_detections),
                "detections": valid_detections,
                "excel_rows": rows,
                "annotated_image_base64": img_b64,
                "original_image_base64": img_b64,
                "image_dimensions": {"width": w, "height": h},
                "summary": {
                    "objects_detected": list(set(d.get('class','') for d in valid_detections)),
                    "positions": {
                        "izquierda": sum(1 for d in valid_detections if d.get('position')=='izquierda'),
                        "frente": sum(1 for d in valid_detections if d.get('position')=='frente'),
                        "derecha": sum(1 for d in valid_detections if d.get('position')=='derecha')
                    }
                }
            }
            
            shared_store.add_detection(data)
            print(f"✅ Guardado: {len(valid_detections)} objetos - {data['summary']['objects_detected']}")
        except Exception as e:
            print(f"⚠️ Error save: {e}")


def main():
    st.markdown("# 👁️ Asistente Visual")
    
    # Estado
    c1, c2 = st.columns(2)
    c1.success("✅ YOLO OK" if vision_agent.model else "❌ Error")
    stats = shared_store.get_stats()
    c2.info(f"📸 {stats['total_entries']} guardadas")
    
    # Video
    webrtc_streamer(
        key="cam",
        mode=WebRtcMode.SENDRECV,
        rtc_configuration=RTCConfiguration({
            "iceServers": [{"urls": ["stun:stun.l.google.com:19302"]}]
        }),
        video_processor_factory=VideoProcessor,
        media_stream_constraints={
            "video": {"width": 640, "height": 480, "frameRate": 15},
            "audio": False
        },
        async_processing=True
    )
    
    # Controles
    if st.toggle("🔊 Voz", value=True):
        audio.set_enabled(True)
    else:
        audio.set_enabled(False)
    
    # Última detección
    st.divider()
    latest = shared_store.get_latest()
    if latest:
        st.success(f"✅ Última: {latest['detection_count']} objetos - {latest['summary']['objects_detected']}")
    else:
        st.warning("⏳ Esperando detecciones...")


if __name__ == "__main__":
    main()
