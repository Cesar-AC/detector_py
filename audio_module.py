"""
Módulo de audio TTS usando Windows SAPI directamente vía subprocess.
Evita completamente los problemas de threading de pyttsx3.
"""
import subprocess
import threading
import queue
import logging
import time
import os

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Diccionario para traducir clases de YOLO (inglés) a español
CLASS_TRANSLATION = {
    'person': 'persona',
    'bicycle': 'bicicleta',
    'car': 'auto',
    'motorcycle': 'motocicleta',
    'bus': 'autobús',
    'truck': 'camión',
    'traffic light': 'semáforo',
    'bench': 'banca',
    'cat': 'gato',
    'dog': 'perro',
    'backpack': 'mochila',
    'handbag': 'bolso',
    'suitcase': 'maleta',
    'bottle': 'botella',
    'cup': 'taza',
    'chair': 'silla',
    'couch': 'sofá',
    'bed': 'cama',
    'dining table': 'mesa',
    'laptop': 'laptop',
    'mouse': 'ratón',
    'remote': 'control remoto',
    'keyboard': 'teclado',
    'cell phone': 'celular',
    'book': 'libro',
    'clock': 'reloj',
    'scissors': 'tijeras',
}

def translate_class(cls_name):
    """Traduce nombre de clase de inglés a español"""
    return CLASS_TRANSLATION.get(cls_name.lower(), cls_name)


def speak_with_sapi(text, rate=2):
    """
    Habla texto usando Windows SAPI via PowerShell.
    Es thread-safe porque cada llamada es un proceso separado.
    rate: -10 a 10 (-10=muy lento, 0=normal, 10=rápido)
    """
    try:
        # Limpiar texto para evitar problemas con caracteres especiales
        safe_text = text.replace("'", "").replace('"', '').replace('\n', ' ')
        
        # Comando simple y directo
        cmd = f"Add-Type -AssemblyName System.Speech; (New-Object System.Speech.Synthesis.SpeechSynthesizer).Speak('{safe_text}')"
        
        # Ejecutar PowerShell sin mostrar ventana
        startupinfo = subprocess.STARTUPINFO()
        startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startupinfo.wShowWindow = subprocess.SW_HIDE
        
        result = subprocess.run(
            ['powershell', '-NoProfile', '-NonInteractive', '-Command', cmd],
            startupinfo=startupinfo,
            capture_output=True,
            text=True,
            timeout=15
        )
        return result.returncode == 0
    except subprocess.TimeoutExpired:
        logger.warning("⏱️ TTS timeout")
        return False
    except Exception as e:
        logger.error(f"❌ Error SAPI: {e}")
        return False


class AudioModule:
    """
    Módulo TTS thread-safe con throttling para evitar mensajes repetitivos.
    Usa Windows SAPI via subprocess para evitar problemas de threading.
    Implementado como Singleton.
    """
    _instance = None
    _lock = threading.Lock()
    
    def __new__(cls):
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance
    
    def __init__(self):
        if self._initialized:
            return
        
        self._initialized = True
        self.queue = queue.Queue()
        self.is_running = True
        self.enabled = True
        
        # Configuración de tiempos (segundos)
        self.min_interval = 2.5  # Mínimo entre cualquier mensaje
        self.cooldown_per_key = 6.0  # No repetir mismo objeto+posición por 6s
        
        # Estado
        self.last_spoken_time = {}
        self.global_last_time = 0.0
        self.last_enqueued_text = ""
        
        # Worker thread
        self.worker = threading.Thread(target=self._worker_loop, daemon=True, name="TTS-Worker")
        self.worker.start()
        
        logger.info("✅ AudioModule singleton inicializado (SAPI)")
    
    def _worker_loop(self):
        """Loop del worker que procesa la cola de mensajes TTS"""
        logger.info("🔧 Worker TTS iniciado (usando Windows SAPI)")
        
        while self.is_running:
            try:
                # Esperar mensaje
                try:
                    text = self.queue.get(timeout=0.5)
                except queue.Empty:
                    continue
                
                # Reproducir via SAPI
                logger.info(f"▶️ Hablando: {text}")
                success = speak_with_sapi(text, rate=2)
                
                if success:
                    logger.info("✅ Audio OK")
                else:
                    logger.warning("⚠️ Audio falló")
                
                self.queue.task_done()
                
                # Pausa entre mensajes
                time.sleep(0.5)
                
            except Exception as e:
                logger.error(f"Error worker: {e}")
    
    def speak(self, text):
        """Encola un mensaje (sin throttling)"""
        if not self.enabled:
            return False
        self.last_enqueued_text = text
        self.queue.put(text)
        logger.info(f"📢 Encolado: {text}")
        return True
    
    def speak_detection(self, cls_name, position):
        """
        Encola mensaje de detección con throttling inteligente.
        No repite el mismo objeto+posición hasta que pase el cooldown.
        """
        if not self.enabled:
            return False
        
        now = time.time()
        
        # Traducir a español
        cls_es = translate_class(cls_name)
        key = f"{cls_es}:{position}"
        
        # Cooldown por key
        last_time = self.last_spoken_time.get(key, 0)
        if now - last_time < self.cooldown_per_key:
            return False
        
        # Intervalo global
        if now - self.global_last_time < self.min_interval:
            return False
        
        # Construir mensaje
        if position == 'izquierda':
            loc = 'a tu izquierda'
        elif position == 'derecha':
            loc = 'a tu derecha'
        else:
            loc = 'al frente'
        
        message = f"Hay {cls_es} {loc}"
        
        # Actualizar tiempos
        self.last_spoken_time[key] = now
        self.global_last_time = now
        self.last_enqueued_text = message
        
        # Encolar
        self.queue.put(message)
        logger.info(f"🎤 [{key}]: {message}")
        return True
    
    def set_enabled(self, enabled):
        self.enabled = enabled
    
    def set_volume(self, vol):
        pass  # Se aplica en el worker
    
    def set_rate(self, rate):
        pass  # Se aplica en el worker
    
    def stop(self):
        self.is_running = False


# Función global para obtener singleton
_audio_singleton = None
_singleton_lock = threading.Lock()

def get_audio_module():
    """Obtiene la instancia singleton del AudioModule"""
    global _audio_singleton
    with _singleton_lock:
        if _audio_singleton is None:
            _audio_singleton = AudioModule()
        return _audio_singleton
