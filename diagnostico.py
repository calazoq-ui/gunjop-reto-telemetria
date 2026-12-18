"""Paso 11: ¿los ciclos ciegos son reales y cuál es la causa de los huecos?"""
import numpy as np
import pandas as pd

pd.set_option("display.width", 200)

tel = pd.read_parquet("data/telemetria.parquet")
cic = pd.read_parquet("data/ciclos.parquet")
tel["camion"] = tel["camion"].str.strip().str.replace("-", "", regex=False)
cic["camion"] = cic["camion"].str.strip()
tel = tel.sort_values(["camion", "fecha_hora"]).reset_index(drop=True)

# A) Puntos de telemetría dentro de cada ciclo
partes = []
for cam, c in cic.groupby("camion"):
    t = tel.loc[tel["camion"] == cam, "fecha_hora"].values
    c = c.copy()
    c["pts"] = np.searchsorted(t, c["fin"].values) - np.searchsorted(t, c["llega_carguio"].values)
    partes.append(c)
cic = pd.concat(partes)
cic["dur_min"] = (cic["fin"] - cic["llega_carguio"]).dt.total_seconds() / 60
cic["ciego"] = cic["pts"] == 0
cic["hora"] = cic["llega_carguio"].dt.hour
cic.to_parquet("data/ciclos_cobertura.parquet", index=False)

print(f"=== FLOTA: {cic['ciego'].sum()} ciclos ciegos de {len(cic)} ({100*cic['ciego'].mean():.1f}%) ===\n")

print("=== 1) ¿Los ciclos ciegos fueron trabajo real? (medianas) ===")
print(cic.groupby("ciego")[["dur_min", "toneladas", "toneladas_reales"]].median().round(1).to_string(), "\n")

print("=== 2) % ciclos ciegos por camión y turno ===")
print((100 * cic.pivot_table(index="camion", columns="turno", values="ciego", aggfunc="mean")).round(1).to_string(), "\n")

print("=== 3) % ciclos ciegos por hora de inicio (flota) ===")
print((100 * cic.groupby("hora")["ciego"].mean()).round(1).to_frame("pct_ciego").T.to_string(), "\n")

print("=== 4) % ciclos ciegos por destino y camión (¿zona o equipo?) ===")
print((100 * cic.pivot_table(index="descarga", columns="camion", values="ciego", aggfunc="mean")).round(0).to_string(), "\n")
print("Ciclos por destino y camión:")
print(cic.pivot_table(index="descarga", columns="camion", values="ciego", aggfunc="size", fill_value=0).to_string(), "\n")

# B) Huecos > 5 min: ¿el camión se movió mientras no transmitía?
tel["dt"] = tel.groupby("camion")["fecha_hora"].diff().dt.total_seconds()
prev = tel.groupby("camion")[["x", "y", "velocidad"]].shift(1)
tel["salto_m"] = np.hypot(tel["x"] - prev["x"], tel["y"] - prev["y"])
tel["vel_antes"] = prev["velocidad"]
h = tel[tel["dt"] > 300].copy()
h["se_movio"] = h["salto_m"] > 200

print("=== 5) Huecos > 5 min: ¿el camión se movió durante el hueco? ===")
print(h.groupby("camion").agg(
    huecos=("dt", "size"),
    horas=("dt", lambda s: round(s.sum() / 3600, 1)),
    pct_se_movio=("se_movio", lambda s: round(100 * s.mean(), 1)),
    salto_mediana_m=("salto_m", "median"),
    vel_antes_mediana=("vel_antes", "median"),
).round(1).to_string())
