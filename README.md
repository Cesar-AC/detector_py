# Asistente Visual para Personas con Discapacidad Visual

Este proyecto es un prototipo funcional de un asistente visual que utiliza Inteligencia Artificial para describir el entorno a personas con discapacidad visual.

## 🚀 Guía Rápida - Levantar el Proyecto

### Paso 1: Abrir Terminal en la carpeta del proyecto
```powershell
cd "C:\Users\LENOVO\Desktop\X Ciclo\Proyecto de Investigacion\lab 14"
```

### Paso 2: Activar el entorno virtual
```powershell
.\.venv\Scripts\Activate.ps1
```
> Deberías ver `(.venv)` al inicio de la línea de comandos.

### Paso 3: Iniciar la API (Terminal 1)
```powershell
python api.py
```
> La API correrá en http://localhost:8000

### Paso 4: Iniciar Streamlit (Terminal 2 - nueva ventana)
Abre otra terminal, activa el entorno y ejecuta:
```powershell
cd "C:\Users\LENOVO\Desktop\X Ciclo\Proyecto de Investigacion\lab 14"
.\.venv\Scripts\Activate.ps1
streamlit run app.py
```
> La aplicación abrirá en http://localhost:8501

### ⚡ Comando rápido (Todo en uno)
Si solo quieres probar la detección visual sin API:
```powershell
cd "C:\Users\LENOVO\Desktop\X Ciclo\Proyecto de Investigacion\lab 14"; .\.venv\Scripts\Activate.ps1; streamlit run app.py
```

---

## 📁 Estructura del Proyecto

| Archivo | Descripción |
|---------|-------------|
| `app.py` | Aplicación principal (Interfaz Streamlit + WebRTC) |
| `api.py` | API FastAPI para integración con n8n |
| `vision_agent.py` | Detección de objetos con YOLOv8 |
| `audio_module.py` | Síntesis de voz (Windows SAPI) |
| `shared_store.py` | Almacén compartido de detecciones (JSON) |
| `config.py` | Configuración centralizada |
| `requirements.txt` | Dependencias del proyecto |

## 📋 Requisitos Previos

1. **Python 3.9+** (recomendado 3.11 o 3.13)
2. **Webcam** conectada al equipo
3. **Windows** (para síntesis de voz SAPI)

## 🔧 Instalación desde cero

```powershell
# 1. Crear entorno virtual
python -m venv .venv

# 2. Activar entorno
.\.venv\Scripts\Activate.ps1

# 3. Instalar dependencias
pip install -r requirements.txt
```

## 🔗 Integración con n8n

Para guardar detecciones en Google Sheets automáticamente:

1. Asegúrate que la API esté corriendo (`python api.py`)
2. En n8n usa la URL: `http://host.docker.internal:8000/api/n8n/history/latest?only_with_detections=true`
3. Configura el filtro: `$json.success` = `true` AND `$json.excel_rows[0].class_en` ≠ `none`

## 🛠️ Solución de Problemas

### Error: "Puerto 8000 ya en uso"
```powershell
# Encontrar y terminar proceso en puerto 8000
Get-NetTCPConnection -LocalPort 8000 | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force }
```

### Error: "streamlit no reconocido"
Asegúrate de activar el entorno virtual primero:
```powershell
.\.venv\Scripts\Activate.ps1
```

### La cámara no funciona
- Verifica que ninguna otra aplicación use la cámara
- Permite el acceso a la cámara en el navegador

---

## 📚 Documentación Adicional

- [Integración n8n](N8N_INTEGRATION.md)
- [Mejoras Recomendadas](MEJORAS_RECOMENDADAS.md)
