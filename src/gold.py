"""SILVER -> GOLD: el algoritmo convierte el dato en información.

  * Isolation Forest: ¿esta hora es rara para esta ciudad?
  * K-Means:          ¿a qué tipo de situación se parece esta hora?
"""
import argparse
from itertools import combinations

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.ensemble import IsolationForest
from sklearn.metrics import silhouette_score
from sklearn.preprocessing import StandardScaler

from comun import VARIABLES, guardar_parquet, leer_parquet

CONTAMINACION = 0.02   # supuesto nuestro: marcar como anómalo el 2 % más raro
GRUPOS = 4             # supuesto nuestro: cantidad de tipos de situación
SEMILLA = 42           # para que el resultado se pueda repetir
NOMBRES = {
    "pm2_5": "material particulado fino", "pm10": "material particulado grueso",
    "ozone": "ozono", "nitrogen_dioxide": "dióxido de nitrógeno",
    "sulphur_dioxide": "dióxido de azufre", "carbon_monoxide": "monóxido de carbono",
}


def detectar_anomalias(df):
    df = df.copy()
    # Comparamos cada hora con lo habitual EN SU CIUDAD. Sin esto, la ciudad más
    # contaminada aparecería siempre como "anómala".
    g = df.groupby("ciudad")[VARIABLES]
    desvio = g.transform("std").replace(0, 1).fillna(1)
    z = (df[VARIABLES] - g.transform("mean")) / desvio

    def entrenar(semilla):
        return IsolationForest(n_estimators=300, contamination=CONTAMINACION,
                               random_state=semilla).fit(z)

    modelo = entrenar(SEMILLA)
    df["score_anomalia"] = -modelo.score_samples(z)   # más alto = más raro
    df["anomalia"] = modelo.predict(z) == -1

    # Explicación simple: la variable que más se aleja de lo normal en esa ciudad
    df["variable_principal"] = z.abs().idxmax(axis=1).map(NOMBRES)
    df["desviaciones"] = [fila[np.abs(fila).argmax()] for fila in z.to_numpy()]

    # Estabilidad: ¿otras semillas marcan las mismas horas? 1 = idéntico, 0 = nada en común
    conjuntos = [set(np.flatnonzero(entrenar(s).predict(z) == -1)) for s in range(5)]
    estabilidad = np.mean([len(a & b) / max(len(a | b), 1) for a, b in combinations(conjuntos, 2)])
    return df, float(estabilidad)


def agrupar(df):
    df = df.copy()
    # Aquí sí comparamos entre ciudades, porque buscamos tipos de situación en común
    x = pd.DataFrame(StandardScaler().fit_transform(df[VARIABLES]), columns=VARIABLES, index=df.index)

    # Silhouette: qué tan separados quedan los grupos (de -1 a 1; más alto es mejor)
    comparacion = []
    for k in range(2, 7):
        etiquetas = KMeans(k, n_init=10, random_state=SEMILLA).fit_predict(x)
        if k == GRUPOS:
            elegido = etiquetas
        comparacion.append({"k": k, "silhouette": silhouette_score(
            x, etiquetas, sample_size=min(5000, len(x)), random_state=SEMILLA)})

    # El nombre sale de los datos: qué contaminante destaca más en cada grupo
    centros = x.groupby(elegido).mean()
    orden = centros.mean(axis=1).sort_values().index
    nombres, usados = {}, {}
    for i, grupo in enumerate(orden):
        c = centros.loc[grupo]
        if i == len(orden) - 1:   # el promedio más alto entre todos los contaminantes
            nombre = "Mayor contaminación general"
        elif c.max() < 0.3:       # ningún contaminante sobresale
            nombre = "Más limpio" if i == 0 else "Intermedio"
        else:
            nombre = f"Alto {NOMBRES[c.idxmax()]}"

        usados[nombre] = usados.get(nombre, 0) + 1
        nombres[grupo] = nombre if usados[nombre] == 1 else f"{nombre} ({usados[nombre]})"
    df["grupo"] = pd.Series(elegido, index=df.index).map(nombres)
    return df, pd.DataFrame(comparacion)


def resumir(df):
    resumen = df.groupby("grupo")[VARIABLES].mean()
    resumen.insert(0, "horas", df["grupo"].value_counts())
    resumen["anomalias"] = df.groupby("grupo")["anomalia"].sum()
    return resumen.reset_index()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--espera", help="no se usa: solo obliga a AML a ejecutar silver antes")
    parser.parse_args()

    silver = leer_parquet("silver", "calidad_aire", particionada=True)
    silver["ciudad"] = silver["ciudad"].astype(str)
    silver["mes"] = silver["mes"].astype(str)
    if len(silver) < 200:
        raise SystemExit("Muy pocos datos para el modelo. Carga historia: python function/ingesta.py --dias 90")

    gold, estabilidad = detectar_anomalias(silver)
    gold, comparacion = agrupar(gold)
    metricas = pd.DataFrame([{
        "ejecutado": pd.Timestamp.now(tz="UTC"), "filas": len(gold),
        "anomalias": int(gold["anomalia"].sum()), "contaminacion": CONTAMINACION,
        "estabilidad": estabilidad, "grupos": GRUPOS,
    }])
    print(metricas.T.to_string(header=False))
    print(comparacion.round(3).to_string(index=False))

    guardar_parquet(gold, "gold", "calidad_aire_clasificada")
    guardar_parquet(resumir(gold), "gold", "resumen_grupos")
    guardar_parquet(comparacion, "gold", "comparacion_k")
    guardar_parquet(metricas, "gold", "metricas")
