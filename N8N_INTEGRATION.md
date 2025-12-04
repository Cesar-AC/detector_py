# Guía de Integración con n8n

## 📋 Descripción General

Este documento explica cómo integrar el **Asistente Visual** con **n8n** para crear flujos de trabajo automatizados que incluyen:

- ✅ Detección de objetos en tiempo real
- ✅ Generación de descripciones con IA
- ✅ Alertas de seguridad vía Telegram/WhatsApp
- ✅ Logging automático a PostgreSQL y Google Sheets
- ✅ Síntesis de voz automática

---

## 🚀 Configuración Inicial

### 1. Instalar Dependencias Adicionales

```bash
pip install fastapi uvicorn python-multipart
```

### 2. Iniciar la API REST

```bash
python api.py
```

La API estará disponible en: `http://localhost:8000`

Documentación interactiva: `http://localhost:8000/docs`

### 3. Instalar n8n

**Opción A: Docker (Recomendado)**
```bash
docker run -it --rm --name n8n -p 5678:5678 -v ~/.n8n:/home/node/.n8n n8nio/n8n
```

**Opción B: npm**
```bash
npm install -g n8n
n8n start
```

Accede a n8n en: `http://localhost:5678`

---

## 📊 Flujos Disponibles

### **Flujo 1: Detección y Alertas en Tiempo Real**

**Casos de uso:**
- Monitoreo continuo del entorno
- Alertas inmediatas de objetos peligrosos
- Asistencia en navegación

**Componentes:**
1. **Webhook Trigger** - Recibe eventos desde Streamlit
2. **HTTP Request** - Llama a `/api/detect`
3. **Function Node** - Filtra objetos peligrosos
4. **IF Node** - Verifica si hay peligro
5. **Telegram Node** - Envía alerta
6. **PostgreSQL Node** - Registra evento
7. **Response Node** - Responde al webhook

**Configuración:**

```javascript
// En Streamlit (app.py), añadir:
import requests

def send_to_n8n(image_base64, user_id):
    webhook_url = "http://localhost:5678/webhook/visual-assistant"
    payload = {
        "event_type": "detection",
        "user_id": user_id,
        "image_base64": image_base64,
        "user_telegram_id": "YOUR_TELEGRAM_ID"
    }
    response = requests.post(webhook_url, json=payload)
    return response.json()
```

---

### **Flujo 2: Procesamiento Batch de Imágenes**

**Casos de uso:**
- Análisis de imágenes guardadas
- Generación de reportes históricos
- Entrenamiento y mejora del modelo

**Trigger:** Google Drive / Dropbox Watch

**Pasos:**
1. Detectar nueva imagen en carpeta
2. Descargar imagen
3. Convertir a base64
4. Enviar a `/api/analyze-scene`
5. Guardar resultados en Google Sheets
6. Enviar reporte por email

---

### **Flujo 3: Sistema de Monitoreo Continuo (Cron)**

**Casos de uso:**
- Vigilancia automática cada X segundos
- Detección de cambios en el entorno
- Registro histórico de eventos

**Trigger:** Schedule Trigger (cada 30 segundos)

**Pasos:**
1. Capturar frame de cámara
2. Detectar objetos
3. Comparar con frame anterior
4. Si hay cambios significativos → Alertar
5. Guardar en base de datos

---

## 🔧 Configuración de Nodos en n8n

### 1. Configurar Webhook

```
URL: http://localhost:5678/webhook/visual-assistant
Método: POST
Authentication: None (o añadir Bearer Token)
```

### 2. Configurar HTTP Request (Detect Objects)

```
URL: http://localhost:8000/api/detect
Método: POST
Headers:
  Content-Type: application/json
Body:
  {
    "image_base64": "{{$json["image_base64"]}}"
  }
```

### 3. Configurar Function Node (Filtrar Peligrosos)

```javascript
const detections = $input.item.json.detections || [];
const dangerousClasses = [
  'car', 'truck', 'bus', 'motorcycle', 'bicycle', 
  'knife', 'scissors', 'fire hydrant'
];

const dangerous = detections.filter(d => 
  dangerousClasses.includes(d.class) && 
  d.distance !== 'lejos'
);

return {
  json: {
    all_detections: detections,
    dangerous_objects: dangerous,
    is_dangerous: dangerous.length > 0,
    danger_level: dangerous.length > 2 ? 'high' : 
                  dangerous.length > 0 ? 'medium' : 'low'
  }
};
```

### 4. Configurar Telegram Node

**Credenciales:**
1. Hablar con @BotFather en Telegram
2. Crear nuevo bot: `/newbot`
3. Copiar el token
4. En n8n: Credentials → Telegram → Añadir token

**Mensaje:**
```
⚠️ ALERTA DE SEGURIDAD ⚠️

Objetos peligrosos detectados:
{{$json["dangerous_objects"].map(d => `- ${d.class} a la ${d.position} (${d.distance})`).join('\n')}}

Nivel de peligro: {{$json["danger_level"]}}

¡Ten cuidado!
```

### 5. Configurar PostgreSQL Node

**Credenciales:**
```
Host: localhost
Port: 5432
Database: visual_assistant_db
User: tu_usuario
Password: tu_contraseña
```

**Query:**
```sql
INSERT INTO events (user_id, event_type, description, metadata, created_at) 
VALUES (
  {{$json["user_id"]}}, 
  'detection', 
  '{{$json["description"]}}', 
  '{{JSON.stringify($json["all_detections"])}}', 
  NOW()
)
```

### 6. Configurar Google Sheets Node

**Credenciales:**
1. Crear proyecto en Google Cloud Console
2. Habilitar Google Sheets API
3. Crear credenciales OAuth 2.0
4. En n8n: Añadir credenciales de Google Sheets

**Configuración:**
```
Operation: Append
Sheet ID: TU_SHEET_ID
Range: Sheet1!A:F
Values:
  - Timestamp: {{new Date().toISOString()}}
  - User ID: {{$json["user_id"]}}
  - Danger Level: {{$json["danger_level"]}}
  - Total Objects: {{$json["all_detections"].length}}
  - Dangerous Objects: {{$json["dangerous_objects"].length}}
  - Description: {{$json["description"]}}
```

---

## 🔄 Integración con Streamlit

### Modificar `app.py` para enviar eventos a n8n:

```python
import requests
import base64
import cv2

# Configuración
N8N_WEBHOOK_URL = "http://localhost:5678/webhook/visual-assistant"

def frame_to_base64(frame):
    """Convierte frame de OpenCV a base64"""
    _, buffer = cv2.imencode('.jpg', frame)
    return base64.b64encode(buffer).decode('utf-8')

def send_detection_to_n8n(frame, user_id=1):
    """Envía frame a n8n para procesamiento"""
    try:
        image_base64 = frame_to_base64(frame)
        payload = {
            "event_type": "detection",
            "user_id": user_id,
            "image_base64": image_base64,
            "user_telegram_id": "YOUR_TELEGRAM_ID"
        }
        response = requests.post(N8N_WEBHOOK_URL, json=payload, timeout=5)
        return response.json()
    except Exception as e:
        print(f"Error enviando a n8n: {e}")
        return None

# En la clase VideoProcessor, añadir:
class VideoProcessor(VideoTransformerBase):
    def __init__(self):
        self.frame_count = 0
        self.last_n8n_send = 0
    
    def recv(self, frame):
        img = frame.to_ndarray(format="bgr24")
        img = cv2.flip(img, 1)
        
        self.frame_count += 1
        
        # Enviar a n8n cada 5 segundos (150 frames a 30fps)
        if self.frame_count - self.last_n8n_send > 150:
            send_detection_to_n8n(img)
            self.last_n8n_send = self.frame_count
        
        # ... resto del código
```

---

## 📈 Mejoras Adicionales Recomendadas

### 1. **Sistema de Caché**
```python
# Añadir a api.py
from functools import lru_cache
import hashlib

@lru_cache(maxsize=100)
def cached_detection(image_hash):
    # Evitar procesar la misma imagen múltiples veces
    pass
```

### 2. **Rate Limiting**
```python
from slowapi import Limiter
from slowapi.util import get_remote_address

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter

@app.post("/api/detect")
@limiter.limit("10/minute")
async def detect_objects(request: DetectionRequest):
    # ...
```

### 3. **Webhooks Salientes**
```python
# Notificar a sistemas externos cuando se detecta algo
async def notify_external_system(event_data):
    async with httpx.AsyncClient() as client:
        await client.post(
            "https://tu-sistema.com/webhook",
            json=event_data
        )
```

### 4. **Sistema de Prioridades**
```python
# En vision_agent.py
PRIORITY_CLASSES = {
    'person': 10,
    'car': 8,
    'bicycle': 7,
    'dog': 6,
    # ...
}

def prioritize_detections(detections):
    return sorted(
        detections, 
        key=lambda x: PRIORITY_CLASSES.get(x['class'], 0),
        reverse=True
    )
```

---

## 🧪 Testing del Flujo

### 1. Test Manual con cURL

```bash
# Test de detección
curl -X POST http://localhost:8000/api/detect \
  -H "Content-Type: application/json" \
  -d '{"image_base64": "BASE64_STRING_HERE"}'

# Test de descripción
curl -X POST http://localhost:8000/api/describe \
  -H "Content-Type: application/json" \
  -d '{
    "detections": [
      {"class": "person", "position": "frente", "distance": "cerca"}
    ],
    "mode": "basica"
  }'
```

### 2. Test del Webhook de n8n

```bash
curl -X POST http://localhost:5678/webhook/visual-assistant \
  -H "Content-Type: application/json" \
  -d '{
    "event_type": "detection",
    "user_id": 1,
    "image_base64": "BASE64_STRING",
    "user_telegram_id": "YOUR_ID"
  }'
```

---

## 📊 Monitoreo y Logs

### Ver logs de la API:
```bash
tail -f api.log
```

### Ver logs de n8n:
```bash
docker logs -f n8n
```

### Dashboard de PostgreSQL:
```sql
-- Eventos recientes
SELECT * FROM events ORDER BY created_at DESC LIMIT 10;

-- Estadísticas por usuario
SELECT user_id, COUNT(*) as total_events 
FROM events 
GROUP BY user_id;

-- Objetos más detectados
SELECT metadata->>'class' as object_class, COUNT(*) 
FROM events 
WHERE event_type = 'detection' 
GROUP BY object_class 
ORDER BY COUNT(*) DESC;
```

---

## 🔐 Seguridad

### 1. Añadir autenticación a la API:

```python
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

security = HTTPBearer()

@app.post("/api/detect")
async def detect_objects(
    request: DetectionRequest,
    credentials: HTTPAuthorizationCredentials = Depends(security)
):
    if credentials.credentials != "YOUR_SECRET_TOKEN":
        raise HTTPException(status_code=401, detail="Invalid token")
    # ...
```

### 2. Configurar HTTPS en producción

### 3. Validar inputs con Pydantic

---

## 📚 Recursos Adicionales

- [Documentación de n8n](https://docs.n8n.io/)
- [FastAPI Docs](https://fastapi.tiangolo.com/)
- [YOLOv8 Docs](https://docs.ultralytics.com/)
- [Telegram Bot API](https://core.telegram.org/bots/api)

---

## 🆘 Troubleshooting

### Problema: n8n no puede conectarse a la API
**Solución:** Verificar que la API esté corriendo en `http://localhost:8000`

### Problema: Telegram no envía mensajes
**Solución:** Verificar token del bot y que el chat_id sea correcto

### Problema: PostgreSQL connection refused
**Solución:** Verificar que PostgreSQL esté corriendo y las credenciales sean correctas

### Problema: Ollama timeout
**Solución:** Aumentar `OLLAMA_TIMEOUT` en `config.py` o usar modo fallback
