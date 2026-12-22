"""Capa de visualización.  Ejecutar:  streamlit run dashboard/app.py"""
import sys
from pathlib import Path

import plotly.graph_objects as go
import streamlit as st

sys.path.append(str(Path(__file__).resolve().parent.parent / "src"))
from comun import leer_parquet  # noqa: E402

AZUL, ROJO, TINTA, GRIS, GRILLA = "#257de0", "#dc3c3d", "#191919", "#666666", "#e7e7e7"
CONTAMINANTES = {
    "pm2_5": "Material particulado fino (PM2.5)", "pm10": "Material particulado grueso (PM10)",
    "ozone": "Ozono", "nitrogen_dioxide": "Dióxido de nitrógeno",
    "sulphur_dioxide": "Dióxido de azufre", "carbon_monoxide": "Monóxido de carbono",
}

st.set_page_config(page_title="Calidad del aire en Chile", layout="wide")


@st.cache_data(ttl=600)
def cargar():
    return [leer_parquet("gold", t) for t in
            ("calidad_aire_clasificada", "resumen_grupos", "comparacion_k", "metricas")]


def estilo(fig, alto, eje_x="", eje_y="", **extra):
    fig.update_layout(height=alto, margin=dict(l=10, r=20, t=10, b=10), paper_bgcolor="white",
                      plot_bgcolor="white", font=dict(color=GRIS, size=13), bargap=0.25, separators=",.",
                      legend=dict(orientation="h", y=1.12, x=0), **extra)
    fig.update_xaxes(title=eje_x, gridcolor=GRILLA, zeroline=False)
    fig.update_yaxes(title=eje_y, gridcolor=GRILLA, zeroline=False)
    return fig


def mostrar(fig):
    st.plotly_chart(fig, config={"displayModeBar": False})


try:
    datos, resumen, comparacion, metricas = cargar()
except FileNotFoundError:
    st.error("Todavía no hay datos GOLD. Ejecuta antes src/silver.py y src/gold.py.")
    st.stop()

datos["hora_local"] = datos["hora_dato"].dt.tz_convert("America/Santiago").dt.tz_localize(None)
m = metricas.iloc[0]

st.title("Calidad del aire en Chile")
st.caption(f"Datos hasta el {datos['hora_local'].max():%d-%m-%Y a las %H:%M}, hora de Santiago.")

negocio, algoritmo = st.tabs(["Qué está pasando", "Cómo decide el algoritmo"])

with negocio:
    c1, c2 = st.columns(2)
    ciudades = sorted(datos["ciudad"].unique())
    ciudad = c1.selectbox("Ciudad", ciudades,
                          index=ciudades.index("Santiago") if "Santiago" in ciudades else 0)
    var = c2.selectbox("Contaminante", list(CONTAMINANTES), format_func=CONTAMINANTES.get)
    d = datos[datos["ciudad"] == ciudad].sort_values("hora_local")
    raras = d[d["anomalia"]]

    k1, k2, k3 = st.columns(3)
    k1.metric("Último valor (µg/m³)", f"{d[var].iloc[-1]:.1f}".replace(".", ","))
    k2.metric("Promedio del período (µg/m³)", f"{d[var].mean():.1f}".replace(".", ","))
    k3.metric("Horas anómalas", len(raras))

    st.subheader(f"{CONTAMINANTES[var]} en {ciudad}")
    fig = go.Figure()
    fig.add_scatter(x=d["hora_local"], y=d[var], mode="lines", name="Valor por hora",
                    line=dict(color=AZUL, width=1.5), hovertemplate="%{y:.1f} µg/m³")
    fig.add_scatter(x=raras["hora_local"], y=raras[var], mode="markers", name="Hora anómala",
                    marker=dict(color=ROJO, size=9, symbol="diamond", line=dict(color="white", width=1.5)),
                    customdata=raras["variable_principal"],
                    hovertemplate="lo más inusual: %{customdata}")
    fig.update_xaxes(tickformat="%d-%m", hoverformat="%d-%m-%Y %H:%M")
    mostrar(estilo(fig, 380, eje_y="µg/m³", hovermode="x unified"))
    st.caption("Una hora puede ser anómala por otro contaminante aunque este se vea normal.")

    izq, der = st.columns(2)
    with izq:
        st.subheader(f"Horas por tipo de situación en {ciudad}")
        c = d["grupo"].value_counts().reindex(resumen["grupo"], fill_value=0).sort_values()
        fig = go.Figure(go.Bar(x=c.values, y=c.index, orientation="h", marker_color=AZUL,
                               text=c.values, textposition="outside", cliponaxis=False,
                               hovertemplate="%{y}: %{x} horas<extra></extra>"))
        mostrar(estilo(fig, 300, eje_x="Horas"))
    with der:
        st.subheader("Horas anómalas más inusuales")
        t = raras.nlargest(10, "score_anomalia")[
            ["hora_local", "variable_principal", "desviaciones", "grupo"]]
        st.dataframe(t, hide_index=True, column_config={
            "hora_local": st.column_config.DatetimeColumn("Hora", format="DD-MM-YYYY HH:mm"),
            "variable_principal": "Lo más inusual",
            "desviaciones": st.column_config.NumberColumn("Desviaciones", format="%+.1f"),
            "grupo": "Tipo de situación"})

with algoritmo:
    k1, k2, k3 = st.columns(3)
    k1.metric("Horas analizadas", f"{int(m['filas']):,}".replace(",", "."))
    k2.metric("Marcadas como anómalas", int(m["anomalias"]))
    k3.metric("Estabilidad (0 a 1)", f"{m['estabilidad']:.2f}".replace(".", ","))
    st.write(
        f"**Isolation Forest** separa los datos con cortes al azar. Una hora rara queda sola con pocos "
        f"cortes y recibe un puntaje alto. Le pedimos marcar el {m['contaminacion']:.0%} más raro: ese "
        "porcentaje es una decisión nuestra, no algo que el algoritmo descubra. La estabilidad indica "
        "cuánto coinciden las horas marcadas al repetir el entrenamiento con otras semillas.")

    izq, der = st.columns(2)
    with izq:
        st.subheader("Puntaje de anomalía")
        corte = datos.loc[datos["anomalia"], "score_anomalia"].min()
        fig = go.Figure(go.Histogram(x=datos["score_anomalia"], nbinsx=50, marker_color=AZUL,
                                     hovertemplate="puntaje %{x}: %{y} horas<extra></extra>"))
        fig.add_vline(x=corte, line=dict(color=TINTA, width=1.5, dash="dash"),
                      annotation_text="anómalo →", annotation_position="top right")
        mostrar(estilo(fig, 320, "Puntaje (más alto = más raro)", "Horas"))
    with der:
        st.subheader("¿Cuántos grupos conviene usar?")
        fig = go.Figure(go.Scatter(x=comparacion["k"], y=comparacion["silhouette"],
                                   mode="lines+markers", line=dict(color=AZUL, width=2),
                                   marker=dict(size=9),
                                   hovertemplate="%{x} grupos: %{y:.2f}<extra></extra>"))
        fig.update_xaxes(dtick=1)
        fig.update_yaxes(rangemode="tozero")
        mostrar(estilo(fig, 320, "Cantidad de grupos", "Silhouette (más alto = mejor separados)"))

    st.subheader("Qué caracteriza a cada grupo (K-Means)")
    st.write(f"Usamos {int(m['grupos'])} grupos. La tabla muestra el promedio de cada contaminante en µg/m³.")
    st.dataframe(resumen, hide_index=True, column_config={
        "grupo": "Grupo", "horas": "Horas", "anomalias": "Anómalas",
        **{v: st.column_config.NumberColumn(n, format="%.1f") for v, n in CONTAMINANTES.items()}})
    st.caption("Los nombres comparan los grupos entre sí. No son categorías oficiales de salud.")

st.divider()
st.caption("Fuente: Copernicus Atmosphere Monitoring Service (CAMS) ENSEMBLE, a través de Open-Meteo.com "
           "(CC BY 4.0). Son estimaciones de un modelo atmosférico, no mediciones de estaciones.")
