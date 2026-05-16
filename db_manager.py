"""
=============================================================================
db_manager.py  –  Gestión de conexiones (COMPLETADO)
Taller Calidad de Software | Unisabaneta
=============================================================================
Provee conexiones a PostgreSQL y MongoDB leyendo las credenciales desde
variables de entorno (configuradas en docker-compose.yml o en .env).
=============================================================================
"""

import os
import logging
import psycopg2
from pymongo import MongoClient

log = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# PostgreSQL
# ─────────────────────────────────────────────────────────────────────────────

def get_pg_config() -> dict:
    """Lee configuración de PostgreSQL desde variables de entorno."""
    return {
        "dbname":   os.environ.get("POSTGRES_DB",       "biblioteca_db"),
        "user":     os.environ.get("POSTGRES_USER",     "postgres"),
        "password": os.environ.get("POSTGRES_PASSWORD", "yourpassword"),
        "host":     os.environ.get("POSTGRES_HOST",     "localhost"),
        "port":     int(os.environ.get("POSTGRES_PORT", 5432)),
    }


def connect_postgres() -> psycopg2.extensions.connection:
    """
    Crea y retorna una conexión a PostgreSQL.
    Lanza excepción si no puede conectar (el orquestador debe manejarla).
    """
    config = get_pg_config()
    try:
        conn = psycopg2.connect(**config)
        log.info("Conexión a PostgreSQL: OK  [host=%s  db=%s]",
                 config["host"], config["dbname"])
        return conn
    except Exception as exc:
        log.error("No se pudo conectar a PostgreSQL: %s", exc)
        raise


# ─────────────────────────────────────────────────────────────────────────────
# MongoDB
# ─────────────────────────────────────────────────────────────────────────────

def get_mongo_config() -> tuple[str, str]:
    """Retorna (uri, nombre_db) desde variables de entorno."""
    uri = os.environ.get("MONGO_URI", "mongodb://localhost:27017/")
    db  = os.environ.get("MONGO_DB",  "biblioteca_nosql")
    return uri, db


def connect_mongo() -> tuple[MongoClient, object]:
    """
    Crea y retorna (cliente, base_de_datos) de MongoDB.
    Realiza un ping para validar la conexión antes de retornar.
    """
    uri, db_name = get_mongo_config()
    try:
        client = MongoClient(uri, serverSelectionTimeoutMS=10_000)
        client.server_info()   # fuerza conexión real
        db = client[db_name]
        log.info("Conexión a MongoDB: OK  [uri=%s  db=%s]", uri, db_name)
        return client, db
    except Exception as exc:
        log.error("No se pudo conectar a MongoDB: %s", exc)
        raise


# ─────────────────────────────────────────────────────────────────────────────
# Context managers (uso opcional)
# ─────────────────────────────────────────────────────────────────────────────

class PostgresConn:
    """Context manager que garantiza cierre de conexión."""
    def __enter__(self):
        self.conn = connect_postgres()
        return self.conn

    def __exit__(self, exc_type, exc_val, exc_tb):
        if exc_type:
            self.conn.rollback()
        self.conn.close()
        return False


class MongoConn:
    """Context manager que garantiza cierre del cliente Mongo."""
    def __enter__(self):
        self.client, self.db = connect_mongo()
        return self.client, self.db

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.client.close()
        return False
