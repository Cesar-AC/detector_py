import psycopg2
from psycopg2.extras import Json
import logging
from datetime import datetime
from config import Config

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class DatabaseManager:
    def __init__(self):
        self.conn = None
        self.connect()
        self.init_db()

    def connect(self):
        try:
            self.conn = psycopg2.connect(
                host=Config.DB_HOST,
                database=Config.DB_NAME,
                user=Config.DB_USER,
                password=Config.DB_PASSWORD,
                port=Config.DB_PORT
            )
            logger.info("Conectado a la base de datos PostgreSQL.")
        except Exception as e:
            logger.error(f"Error conectando a la base de datos: {e}")
            self.conn = None

    def init_db(self):
        if not self.conn:
            return
        
        try:
            with self.conn.cursor() as cur:
                # Tabla de perfiles de usuario
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS user_profiles (
                        id SERIAL PRIMARY KEY,
                        idioma VARCHAR(10) DEFAULT 'es',
                        velocidad_voz INT DEFAULT 150,
                        volumen FLOAT DEFAULT 1.0,
                        modo_descripcion VARCHAR(20) DEFAULT 'basica',
                        creado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        actualizado_en TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                    );
                """)
                
                # Tabla de historial de detecciones
                cur.execute("""
                    CREATE TABLE IF NOT EXISTS detections_log (
                        id SERIAL PRIMARY KEY,
                        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                        objetos_json JSONB,
                        modo VARCHAR(20),
                        usuario_id INT
                    );
                """)
                self.conn.commit()
                logger.info("Tablas inicializadas correctamente.")
        except Exception as e:
            logger.error(f"Error inicializando tablas: {e}")
            self.conn.rollback()

    def save_detection(self, detections, mode, user_id=1):
        if not self.conn:
            return
        
        try:
            with self.conn.cursor() as cur:
                cur.execute("""
                    INSERT INTO detections_log (objetos_json, modo, usuario_id)
                    VALUES (%s, %s, %s)
                """, (Json(detections), mode, user_id))
            self.conn.commit()
        except Exception as e:
            logger.error(f"Error guardando detección: {e}")
            self.conn.rollback()

    def get_user_profile(self, user_id=1):
        if not self.conn:
            return None
        
        try:
            with self.conn.cursor() as cur:
                cur.execute("SELECT * FROM user_profiles WHERE id = %s", (user_id,))
                return cur.fetchone()
        except Exception as e:
            logger.error(f"Error obteniendo perfil: {e}")
            return None

    def close(self):
        if self.conn:
            self.conn.close()
            logger.info("Conexión a base de datos cerrada.")
