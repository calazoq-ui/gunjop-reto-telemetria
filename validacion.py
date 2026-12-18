"""Paso 12: validar alineación de relojes, modo de falla e impacto.
Requiere haber corrido antes diagnostico.py (genera data/ciclos_cobertura.parquet)."""
import numpy as np
import pandas as pd

pd.set_option("display.width", 200)

tel = pd.read_parquet("data/telemetria.parquet")
tel["camion"] = tel["camion"].str.strip().str.replace("-", "", regex=False)
tel = tel.sort_values(["camion", "fecha_hora"]).reset_index(drop=True)
cic = pd.read_parquet("data/ciclos_cobertura.parquet")
cic["dia"] = cic["llega_carguio"].dt.strftime("%m-%d")

# 1) ¿Relojes alineados? En ciclos con datos, telemetría en cada evento del despacho
print("=== 1) Alineación despacho vs telemetría (punto más cercano, ±15 s) ===")
ok = cic[~cic["ciego"]]
telk = tel[["camion", "fecha_hora", "velocidad", "cota"]].sort_values("fecha_hora")
filas = []
for e in ["llega_carguio", "sale_cargado", "llega_descarga", "sale_vacio"]:
    m = pd.merge_asof(ok[["camion", e]].sort_values(e), telk, left_on=e, right_on="fecha_hora",
                      by="camion", direction="nearest", tolerance=pd.Timedelta("15s"))
    filas.append({"evento": e, "emparejados_%": round(100 * m["velocidad"].notna().mean(), 1),
                  "vel_mediana": m["velocidad"].median(), "cota_mediana": m["cota"].median()})
print(pd.DataFrame(filas).to_string(index=False), "\n")

# 2) Modo de falla: tamaño del hueco que contiene cada ciclo ciego
print("=== 2) Modo de falla de los ciclos ciegos ===")
partes = []
for cam, c in cic[cic["ciego"]].groupby("camion"):
    t = tel.loc[tel["camion"] == cam, "fecha_hora"].values
    i = np.searchsorted(t, c["llega_carguio"].values)
    antes = t[np.clip(i - 1, 0, len(t) - 1)]
    despues = t[np.clip(i, 0, len(t) - 1)]
    partes.append(pd.DataFrame({"camion": cam, "hueco_h": (despues - antes) / np.timedelta64(1, "h")}))
g = pd.concat(partes)
g["modo"] = np.where(g["hueco_h"] > 2, "apagon_>2h", "intermitente_<=2h")
print(g.pivot_table(index="camion", columns="modo", values="hueco_h", aggfunc="size", fill_value=0).to_string(), "\n")

# 3) Ciclos ciegos por día (¿persistente o puntual?)
print("=== 3) Ciclos ciegos por día ===")
print(cic.pivot_table(index="dia", columns="camion", values="ciego", aggfunc="sum", fill_value=0).to_string(), "\n")

# 4) Impacto operacional
b = cic[cic["ciego"]]
print("=== 4) Impacto: operación sin telemetría ===")
print(f"Flota: {len(b)} ciclos | {b['dur_min'].sum()/60:,.0f} h de operación | {b['toneladas_reales'].sum():,.0f} t transportadas sin visibilidad")
print(b.groupby("camion").agg(ciclos=("ciego", "size"),
                              horas=("dur_min", lambda s: round(s.sum() / 60)),
                              toneladas=("toneladas_reales", lambda s: round(s.sum()))).to_string())
