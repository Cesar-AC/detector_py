import requests
import json
import logging
from config import Config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class LanguageAgent:
    def __init__(self):
        self.model = Config.OLLAMA_MODEL
        self.url = Config.OLLAMA_URL

    def generate_description(self, detections, mode="basica"):
        if not detections:
            return "No detecto nada relevante frente a ti."

        # Construir el prompt
        prompt = self._build_prompt(detections, mode)

        try:
            payload = {
                "model": self.model,
                "prompt": prompt,
                "stream": False,
                "options": {
                    "temperature": Config.OLLAMA_TEMPERATURE,
                    "num_predict": Config.OLLAMA_MAX_TOKENS
                }
            }
            
            response = requests.post(self.url, json=payload, timeout=Config.OLLAMA_TIMEOUT)
            response.raise_for_status()
            
            result = response.json()
            description = result.get("response", "").strip()
            return description

        except requests.exceptions.ConnectionError:
            logger.error("No se pudo conectar con Ollama. Asegúrate de que esté corriendo.")
            return self._fallback_description(detections)
        except Exception as e:
            logger.error(f"Error generando descripción con Ollama: {e}")
            return self._fallback_description(detections)

    def _build_prompt(self, detections, mode):
        # Simplificar la lista de detecciones para el prompt
        simplified_detections = []
        for d in detections:
            simplified_detections.append(f"- {d['class']} a la {d['position']} ({d['distance']})")
        
        detections_str = "\n".join(simplified_detections)
        
        base_instruction = (
            "Eres un asistente para personas ciegas. "
            "Describe brevemente lo que hay en la escena basándote en la siguiente lista de objetos detectados. "
            "Usa español natural. Sé directo y útil para la seguridad y movilidad. "
            "No menciones porcentajes de confianza ni coordenadas."
        )

        if mode == "detallada":
            base_instruction += " Da un poco más de detalle sobre la disposición de los objetos."
        else:
            base_instruction += " Sé extremadamente conciso (máximo 1 o 2 frases)."

        prompt = f"{base_instruction}\n\nObjetos detectados:\n{detections_str}\n\nDescripción:"
        return prompt

    def _fallback_description(self, detections):
        # Fallback reglado si falla la IA
        items = [d['class'] for d in detections]
        # Traducir algunas clases comunes si es necesario, o confiar en que YOLO devuelve inglés
        # y el usuario entienda, o hacer un map simple.
        # Por simplicidad, concatenamos.
        unique_items = list(set(items))
        return f"Detecto: {', '.join(unique_items)}."
