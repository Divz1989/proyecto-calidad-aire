"""RAW -> SILVER: pasa de JSON a una tabla limpia y tipada, en Parquet."""
import argparse
from pathlib import Path

import pandas as pd

from comun import VARIABLES, guardar_parquet, leer_raw


def limpiar(raw):
    """Devuelve la tabla limpia y un resumen de lo que se descartó."""
    # 1. Abrir el JSON: cada contaminante pasa a ser una columna
    valores = pd.json_normalize([p["valores"] for p in raw["payload"]]).reindex(columns=VARIABLES)
    df = pd.concat([raw[["ciudad", "hora_dato"]].reset_index(drop=True), valores], axis=1)

    # 2. Tipos correctos
    df["hora_dato"] = pd.to_datetime(df["hora_dato"], utc=True)
    df[VARIABLES] = df[VARIABLES].apply(pd.to_numeric, errors="coerce")
    inicial = len(df)

    # 3. Duplicados
    df = df.drop_duplicates(["ciudad", "hora_dato"])
    sin_duplicados = len(df)

    # 4. Una concentración negativa es imposible: se trata como dato faltante
    df[VARIABLES] = df[VARIABLES].mask(df[VARIABLES] < 0)

    # 5. Huecos cortos (hasta 3 filas seguidas): se completan entre los valores vecinos
    df = df.sort_values(["ciudad", "hora_dato"]).reset_index(drop=True)
    df["imputado"] = df[VARIABLES].isna().any(axis=1)
    df[VARIABLES] = df.groupby("ciudad")[VARIABLES].transform(
        lambda s: s.interpolate(limit=3, limit_area="inside"))
    df = df.dropna(subset=VARIABLES)

    # 6. Columnas útiles para analizar
    local = df["hora_dato"].dt.tz_convert("America/Santiago")
    df["hora_del_dia"] = local.dt.hour
    df["mes"] = local.dt.strftime("%Y-%m")

    resumen = {
        "filas_raw": inicial,
        "duplicadas": inicial - sin_duplicados,
        "sin_datos_suficientes": sin_duplicados - len(df),
        "filas_silver": len(df),
        "filas_imputadas": int(df["imputado"].sum()),
    }
    return df.reset_index(drop=True), resumen


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--marca", help="carpeta donde avisar a AML que este paso terminó")
    args = parser.parse_args()

    silver, resumen = limpiar(leer_raw())
    print(resumen)
    guardar_parquet(silver, "silver", "calidad_aire", particiones=["ciudad", "mes"])

    if args.marca:
        Path(args.marca).mkdir(parents=True, exist_ok=True)
        (Path(args.marca) / "listo.txt").write_text(str(resumen), encoding="utf-8")
