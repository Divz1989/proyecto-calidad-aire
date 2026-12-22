"""Funciones compartidas: de dónde se lee y dónde se escribe.

Variables de entorno (todas opcionales; sin ellas todo queda en la carpeta datos/):
  PG_CONN          conexión a PostgreSQL
  KEY_VAULT_URL    si no hay PG_CONN, se busca en Key Vault el secreto "pg-conn"
  STORAGE_ACCOUNT  nombre del Storage Account donde van silver y gold
"""
import json
import os
from pathlib import Path

import pandas as pd

VARIABLES = ["pm2_5", "pm10", "ozone", "nitrogen_dioxide", "sulphur_dioxide", "carbon_monoxide"]
DATOS = Path(__file__).resolve().parent.parent / "datos"


def _conexion_postgres():
    if os.environ.get("PG_CONN"):
        return os.environ["PG_CONN"]
    if os.environ.get("KEY_VAULT_URL"):
        from azure.identity import DefaultAzureCredential
        from azure.keyvault.secrets import SecretClient

        cliente = SecretClient(os.environ["KEY_VAULT_URL"], DefaultAzureCredential())
        return cliente.get_secret("pg-conn").value
    return None


def leer_raw():
    """Devuelve ciudad, hora_dato y payload (dict) desde PostgreSQL o el archivo local."""
    conexion = _conexion_postgres()
    if conexion:
        import psycopg

        with psycopg.connect(conexion) as conn:
            filas = conn.execute("SELECT ciudad, hora_dato, payload FROM raw.calidad_aire").fetchall()
        return pd.DataFrame(filas, columns=["ciudad", "hora_dato", "payload"])

    archivo = DATOS / "raw" / "calidad_aire.jsonl"
    if not archivo.exists():
        raise SystemExit("No hay datos RAW. Ejecuta primero: python function/ingesta.py --dias 90")
    with archivo.open(encoding="utf-8") as f:
        return pd.DataFrame([json.loads(linea) for linea in f])


def _ruta(capa, tabla):
    """Ruta y credenciales según si trabajamos en Azure o en local."""
    cuenta = os.environ.get("STORAGE_ACCOUNT")
    if cuenta:
        # anon=False: usa tu "az login" o la identidad administrada del clúster, sin claves en el código
        return f"abfs://{capa}/{tabla}", {"account_name": cuenta, "anon": False}
    return str(DATOS / capa / tabla), None


def guardar_parquet(df, capa, tabla, particiones=None):
    ruta, opciones = _ruta(capa, tabla)
    if particiones:
        # delete_matching reemplaza la partición: ejecutar dos veces no duplica datos
        df.to_parquet(ruta, index=False, partition_cols=particiones,
                      storage_options=opciones, existing_data_behavior="delete_matching")
    else:
        ruta = f"{ruta}.parquet"
        if opciones is None:
            Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        df.to_parquet(ruta, index=False, storage_options=opciones)
    print(f"Guardado {capa}/{tabla}: {len(df)} filas")


def leer_parquet(capa, tabla, particionada=False):
    ruta, opciones = _ruta(capa, tabla)
    return pd.read_parquet(ruta if particionada else f"{ruta}.parquet", storage_options=opciones)
