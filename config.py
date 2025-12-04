import os

class Config:
    # Camera Config
    CAMERA_ID = 0  # Default webcam
    FRAME_WIDTH = 640
    FRAME_HEIGHT = 480
    FPS = 30

    # YOLO Config
    YOLO_MODEL_PATH = "yolov8n.pt"
    CONFIDENCE_THRESHOLD = 0.5
    IOU_THRESHOLD = 0.45
    # Clases relevantes (subset de COCO)
    RELEVANT_CLASSES = [
        0, # person
        1, # bicycle
        2, # car
        3, # motorcycle
        5, # bus
        7, # truck
        9, # traffic light
        13, # bench
        15, # cat
        16, # dog
        24, # backpack
        26, # handbag
        28, # suitcase
        39, # bottle
        56, # chair
        57, # couch
        60, # dining table
        63, # laptop
        67, # cell phone
        73, # book
    ]

    # App Config
    APP_TITLE = "Asistente Visual (Solo YOLO)"
    SKIP_FRAMES = 3 # Process 1 every N frames

    # Ollama / Language model defaults (opcional)
    # Si no se dispone de Ollama, estos valores sirven como fallback
    OLLAMA_MODEL = "ollama-default"
    OLLAMA_URL = "http://localhost:11434"  # Cambiar si el servidor Ollama usa otra URL
    OLLAMA_TEMPERATURE = 0.2
    OLLAMA_MAX_TOKENS = 256
    OLLAMA_TIMEOUT = 5
    
    # Text-to-Speech defaults
    TTS_RATE = 150
    TTS_VOLUME = 1.0
    # Tiempo mínimo entre frases consecutivas (segundos)
    TTS_MIN_INTERVAL_SECONDS = 2.5
    # Tiempo mínimo para repetir exactamente el mismo mensaje (segundos)
    TTS_MESSAGE_COOLDOWN_SECONDS = 5.0

    # Database defaults (fallback) -- ajustar según entorno
    DB_HOST = "localhost"
    DB_NAME = "visual_assistant"
    DB_USER = "postgres"
    DB_PASSWORD = "postgres"
    DB_PORT = 5432
