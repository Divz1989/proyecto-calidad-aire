"""Ingesta: API de Open-Meteo -> capa RAW.

Lo usan dos cosas:
  * la Azure Function, cada hora (function_app.py)
  * tú, una sola vez, para cargar historia:  python function/ingesta.py --dias 90

Si existe la variable PG_CONN guarda en PostgreSQL.
Si no existe, guarda en un archivo local (datos/raw/) para poder probar sin Azure.
"""
import argparse
import json
import os
from datetime import datetime, timezone
from pathlib import Path

import requests

API_URL = "https://air-quality-api.open-meteo.com/v1/air-quality"
VARIABLES = ["pm2_5", "pm10", "ozone", "nitrogen_dioxide", "sulphur_dioxide", "carbon_monoxide"]

# Ciudades bien separadas: el modelo que alimenta la API tiene celdas de unos 45 km.
CIUDADES = {
    "Antofagasta": (-23.65, -70.40),
    "Santiago": (-33.45, -70.66),
    "Concepción": (-36.83, -73.05),
    "Temuco": (-38.74, -72.59),
    "Coyhaique": (-45.57, -72.07),
}

ARCHIVO_LOCAL = Path(__file__).resolve().parent.parent / "datos" / "raw" / "calidad_aire.jsonl"


def consultar_api(ciudad, dias_atras=1):
    """Pide las horas pasadas de una ciudad y devuelve una fila por hora."""
    lat, lon = CIUDADES[ciudad]
    respuesta = requests.get(
        API_URL,
        params={
            "latitude": lat,
            "longitude": lon,
            "hourly": ",".join(VARIABLES),
            "past_days": dias_atras,   # la API permite hasta 92
            "forecast_days": 1,        # incluye el día de hoy
            "timezone": "GMT",
        },
        timeout=60,
    )
    respuesta.raise_for_status()       # si la API falla, el error queda a la vista
    datos = respuesta.json()

    ahora = datetime.now(timezone.utc)
    filas = []
    for i, texto_hora in enumerate(datos["hourly"]["time"]):
        hora = datetime.fromisoformat(texto_hora).replace(tzinfo=timezone.utc)
        valores = {v: datos["hourly"][v][i] for v in VARIABLES}
        # Las horas futuras son pronóstico y las vacías todavía no están publicadas.
        if hora > ahora or all(v is None for v in valores.values()):
            continue
        payload = {
            "latitude": datos["latitude"],
            "longitude": datos["longitude"],
            "time": texto_hora,
            "unidades": datos["hourly_units"],
            "valores": valores,
        }
        filas.append((ciudad, hora, payload))
    return filas


def guardar_en_postgres(filas, conexion):
    import psycopg

    with psycopg.connect(conexion) as conn, conn.cursor() as cur:
        cur.execute("SELECT count(*) FROM raw.calidad_aire")
        antes = cur.fetchone()[0]
        cur.executemany(
            """INSERT INTO raw.calidad_aire (ciudad, hora_dato, payload)
               VALUES (%s, %s, %s)
               ON CONFLICT (ciudad, hora_dato) DO NOTHING""",
            [(c, h, json.dumps(p)) for c, h, p in filas],
        )
        cur.execute("SELECT count(*) FROM raw.calidad_aire")
        return cur.fetchone()[0] - antes


def guardar_en_archivo(filas):
    ARCHIVO_LOCAL.parent.mkdir(parents=True, exist_ok=True)
    existentes = set()
    if ARCHIVO_LOCAL.exists():
        with ARCHIVO_LOCAL.open(encoding="utf-8") as f:
            existentes = {(d["ciudad"], d["hora_dato"]) for d in map(json.loads, f)}
    nuevas = [f for f in filas if (f[0], f[1].isoformat()) not in existentes]
    with ARCHIVO_LOCAL.open("a", encoding="utf-8") as f:
        for ciudad, hora, payload in nuevas:
            registro = {"ciudad": ciudad, "hora_dato": hora.isoformat(), "payload": payload}
            f.write(json.dumps(registro, ensure_ascii=False) + "\n")
    return len(nuevas)


def ejecutar(dias_atras=1):
    """Ingesta completa. Vuelve a pedir el último día: si una hora falló, se recupera sola."""
    filas = [fila for ciudad in CIUDADES for fila in consultar_api(ciudad, dias_atras)]
    conexion = os.environ.get("PG_CONN")
    nuevas = guardar_en_postgres(filas, conexion) if conexion else guardar_en_archivo(filas)
    return len(filas), nuevas


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--dias", type=int, default=1, help="días de historia (máximo 92)")
    args = parser.parse_args()
    leidas, nuevas = ejecutar(args.dias)
    destino = "PostgreSQL" if os.environ.get("PG_CONN") else str(ARCHIVO_LOCAL)
    print(f"Horas leídas: {leidas} | filas nuevas: {nuevas} | destino: {destino}")
