"""Monitor de salud de telemetría — flota de acarreo.

Ejecutar:  streamlit run app.py
"""
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

import metricas as m

# Paleta: estados (bueno/advertencia/crítico), serie base y rampa secuencial azul
VERDE, AMARILLO, ROJO = "#0aac23", "#fbb315", "#dc3c3d"
AZUL, GRIS, TINTA2 = "#257de0", "#c2c2c2", "#666666"
COLOR_ESTADO = {"VERDE": VERDE, "AMARILLO": AMARILLO, "ROJO": ROJO}
RAMPA = [[0, "#ffffff"], [0.01, "#cce3fd"], [0.3, "#84b9f3"], [0.6, "#2370cd"], [1, "#0e3d7e"]]

st.set_page_config(page_title="Monitor de salud de telemetría", layout="wide")


@st.cache_resource(show_spinner="Cargando y cruzando despacho con telemetría…")
def datos():
    tel, cic = m.cargar()
    return tel, m.cobertura_ciclos(tel, cic)


tel, c_all = datos()

# ---------------------------------------------------------------- filtros
st.sidebar.header("Filtros")
fmin, fmax = c_all["fecha"].min().date(), c_all["fecha"].max().date()
rango = st.sidebar.date_input("Período", (fmin, fmax), min_value=fmin, max_value=fmax)
if isinstance(rango, (tuple, list)):
    d0, d1 = (rango[0], rango[-1]) if len(rango) else (fmin, fmax)
else:
    d0 = d1 = rango
todos = sorted(c_all["camion"].unique())
camiones = st.sidebar.multiselect("Camiones", todos, default=todos)
racha = st.sidebar.slider("Alerta: ciclos ciegos consecutivos", 1, 5, m.RACHA_ALERTA)
st.sidebar.caption(f"Semáforo: VERDE < {m.UMBRAL_AMARILLO:.0f}% · AMARILLO < {m.UMBRAL_ROJO:.0f}% · "
                   f"ROJO ≥ {m.UMBRAL_ROJO:.0f}% de ciclos sin telemetría.")

fechas = c_all["fecha"].dt.date
c = c_all[(fechas >= d0) & (fechas <= d1) & c_all["camion"].isin(camiones)]
if c.empty:
    st.warning("No hay ciclos para los filtros elegidos.")
    st.stop()

# ---------------------------------------------------------------- encabezado
st.title("Monitor de salud de telemetría · flota de acarreo")
st.markdown(
    "**El despacho como testigo.** Cada ciclo que cierra el sistema de despacho prueba que el camión "
    "trabajó. Si en ese intervalo no llegó **ningún** punto de telemetría, el viaje fue *ciego*: "
    "sin posición, velocidad ni combustible. Este monitor mide esos viajes por camión y avisa cuando ocurren."
)

n_ciegos = int(c["ciego"].sum())
k1, k2, k3, k4 = st.columns(4)
k1.metric("Ciclos del despacho", f"{len(c):,}")
k2.metric("Ciclos sin telemetría", f"{n_ciegos:,} ({100 * n_ciegos / len(c):.1f}%)")
k3.metric("Horas de operación sin telemetría", f"{c['min_ciego'].sum() / 60:,.0f} h")
k4.metric("Toneladas movidas sin telemetría", f"{c['t_ciego'].sum():,.0f} t")

# ---------------------------------------------------------------- 1. semáforo
st.subheader("1 · Estado por camión")
r = m.resumen_camion(c).reset_index()
col_a, col_b = st.columns([3, 2])
with col_a:
    fig = go.Figure(go.Bar(
        x=r["pct_ciego"], y=r["camion"], orientation="h",
        marker_color=[COLOR_ESTADO[e] for e in r["estado"]],
        text=[f"{p:.1f}% · {e}" for p, e in zip(r["pct_ciego"], r["estado"])],
        textposition="outside",
        customdata=r[["ciclos_ciegos", "ciclos"]],
        hovertemplate="%{y}: %{x:.1f}% (%{customdata[0]} de %{customdata[1]} ciclos)<extra></extra>",
    ))
    for u in (m.UMBRAL_AMARILLO, m.UMBRAL_ROJO):
        fig.add_vline(x=u, line_dash="dot", line_color=TINTA2, line_width=1)
    fig.update_layout(height=300, margin=dict(l=0, r=40, t=10, b=0),
                      xaxis_title="% de ciclos sin telemetría", yaxis=dict(autorange="reversed"),
                      xaxis=dict(range=[0, max(r["pct_ciego"].max() * 1.35, 12)]))
    st.plotly_chart(fig, width="stretch")
with col_b:
    tabla = r[["camion", "estado", "ciclos", "ciclos_ciegos", "pct_ciego", "horas_ciegas",
               "toneladas_ciegas", "pts_min_mediana"]].rename(columns={
        "camion": "Camión", "estado": "Estado", "ciclos": "Ciclos", "ciclos_ciegos": "Ciegos",
        "pct_ciego": "% ciego", "horas_ciegas": "Horas", "toneladas_ciegas": "Toneladas",
        "pts_min_mediana": "Puntos/min (mediana)"})
    st.dataframe(tabla, hide_index=True, width="stretch")

# ---------------------------------------------------------------- 2. mapa de calor
st.subheader("2 · ¿Crónico o episodio? Ciclos sin telemetría por día")
mat = m.ciegos_por_dia(c).T
fig = px.imshow(mat, x=[f.strftime("%d-%b") for f in mat.columns], y=mat.index,
                color_continuous_scale=RAMPA, aspect="auto",
                labels=dict(x="Día", y="Camión", color="Ciclos ciegos"))
fig.update_traces(xgap=2, ygap=2,
                  hovertemplate="%{y} · %{x}: %{z} ciclos sin telemetría<extra></extra>")
fig.update_layout(height=280, margin=dict(l=0, r=0, t=10, b=0))
st.plotly_chart(fig, width="stretch")
st.caption("Fila oscura todos los días = falla crónica del equipo. Bloque de días = episodio que se pudo cortar el primer día.")

# ---------------------------------------------------------------- 3. causa
st.subheader("3 · ¿Red o equipo? Misma ruta, distinto camión")
rc, destinos = m.comparacion_ruta(c)
fig = px.bar(rc, x="camion", y="pct_ciego", facet_col="descarga", text="pct_ciego",
             custom_data=["ciegos", "ciclos"], color_discrete_sequence=[AZUL],
             labels=dict(camion="Camión", pct_ciego="% ciclos sin telemetría", descarga="Destino"))
fig.update_traces(texttemplate="%{text:.0f}%", textposition="outside",
                  hovertemplate="%{x}: %{y:.1f}% (%{customdata[0]} de %{customdata[1]} ciclos)<extra></extra>")
fig.for_each_annotation(lambda an: an.update(text=an.text.split("=")[-1]))
fig.update_layout(height=320, margin=dict(l=0, r=0, t=30, b=0))
fig.update_yaxes(range=[0, max(rc["pct_ciego"].max() * 1.25, 5)])
st.plotly_chart(fig, width="stretch")
st.caption("Los camiones recorren la misma ruta con la misma cobertura de red. Si la causa fuera la red, "
           "todos fallarían por igual; la diferencia entre camiones apunta al equipo embarcado.")

# ---------------------------------------------------------------- 4. línea de tiempo
st.subheader("4 · Ver el hueco: ciclos del despacho vs. telemetría recibida")
peor = r.iloc[0]["camion"]
t1, t2 = st.columns(2)
cam_sel = t1.selectbox("Camión", sorted(c["camion"].unique()),
                       index=sorted(c["camion"].unique()).index(peor))
dias_cam = c[c["camion"] == cam_sel].groupby("fecha")["ciego"].sum()
dias_opts = list(dias_cam.index)
dia_sel = t2.selectbox("Día", dias_opts, index=dias_opts.index(dias_cam.idxmax()),
                       format_func=lambda d: f"{d:%d-%b}  ({int(dias_cam[d])} ciclos ciegos)")

ini, fin = pd.Timestamp(dia_sel), pd.Timestamp(dia_sel) + pd.Timedelta(days=1)
cd = c[(c["camion"] == cam_sel) & (c["llega_carguio"] >= ini) & (c["llega_carguio"] < fin)]
td = tel[(tel["camion"] == cam_sel) & (tel["fecha_hora"] >= ini) & (tel["fecha_hora"] < fin)]
fig = go.Figure()
for _, row in cd.iterrows():
    fig.add_vrect(x0=row["llega_carguio"], x1=row["fin"], line_width=0,
                  fillcolor=ROJO if row["ciego"] else GRIS, opacity=0.35 if row["ciego"] else 0.25)
fig.add_trace(go.Scattergl(x=td["fecha_hora"], y=td["velocidad"], mode="markers",
                           marker=dict(size=4, color=AZUL), name="Punto de telemetría",
                           hovertemplate="%{x|%H:%M:%S} · %{y} km/h<extra></extra>"))
fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(size=12, color=GRIS, symbol="square"),
                         name="Ciclo con telemetría"))
fig.add_trace(go.Scatter(x=[None], y=[None], mode="markers", marker=dict(size=12, color=ROJO, symbol="square"),
                         name="Ciclo SIN telemetría"))
fig.update_layout(height=340, margin=dict(l=0, r=0, t=10, b=0), yaxis_title="Velocidad (km/h)",
                  xaxis=dict(range=[ini, fin]), legend=dict(orientation="h", y=1.12))
st.plotly_chart(fig, width="stretch")
st.caption(f"{cam_sel} · {dia_sel:%d-%b}: {len(cd)} ciclos en el despacho, {int(cd['ciego'].sum())} sin ningún "
           f"punto de telemetría; {len(td):,} puntos recibidos en el día.")

# ---------------------------------------------------------------- 5. alertas
st.subheader("5 · Alertas: a quién avisar y cuándo")
a = m.alertas_racha(c, racha)
if a.empty:
    st.success("Sin episodios en el período con los filtros elegidos.")
else:
    a["anticipacion_h"] = ((a["fin"] - a["alerta_en"]).dt.total_seconds() / 3600).round(1)
    st.markdown(
        f"**Regla:** avisar a mantenimiento de equipos embarcados cuando un camión cierre **{racha} ciclos "
        f"seguidos** sin telemetría. En el período habría generado **{len(a)} alertas**, que cubren "
        f"**{a['ciclos_ciegos'].sum():,} ciclos ciegos** y **{a['toneladas'].sum():,.0f} t**. "
        f"*Anticipación* = horas entre el aviso y el fin del episodio, tiempo que hoy pasa sin que nadie se entere."
    )
    a = a.sort_values(["ciclos_ciegos", "inicio"], ascending=[False, True])
    st.dataframe(a.rename(columns={
        "camion": "Camión", "inicio": "Inicio del episodio", "fin": "Fin del episodio",
        "alerta_en": "La alerta habría sonado", "ciclos_ciegos": "Ciclos ciegos", "horas": "Horas",
        "toneladas": "Toneladas", "anticipacion_h": "Anticipación (h)"}),
        hide_index=True, width="stretch")
    st.download_button("Descargar alertas (CSV)", a.to_csv(index=False).encode("utf-8"),
                       file_name="alertas_telemetria.csv", mime="text/csv")

with st.expander("Cómo se calcula y limitaciones"):
    st.markdown(f"""
- **Ciclo ciego:** ciclo del despacho sin ningún punto de telemetría del mismo camión entre `llega_carguio` y `fin`.
  Los IDs se normalizan (`CA-01` en telemetría = `CA01` en despacho).
- **Validado con los datos reales:** el 94–96 % de los eventos del despacho tiene un punto de telemetría a ±15 s
  (los relojes están alineados), y los ciclos ciegos tienen la misma duración y las mismas `toneladas_reales`
  (sensor de carga, independiente) que los demás: fueron trabajo real.
- **Umbrales** ({m.UMBRAL_AMARILLO:.0f}% / {m.UMBRAL_ROJO:.0f}%, racha de {m.RACHA_ALERTA}): propuesta inicial; hay que calibrarlos con la operación.
- **No detecta** baja densidad de datos (un ciclo con 1 punto no es ciego) ni la causa física exacta
  (antena, alimentación, SIM, firmware): eso requiere inspeccionar el equipo.
- Hoy corre sobre una extracción del mes; en producción la misma regla correría por turno contra la base (ver `sql/consultas.sql`).
""")
