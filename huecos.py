"""Paso 10: calidad y cobertura de la telemetría por camión."""
import numpy as np
import pandas as pd

pd.set_option("display.width", 200)

tel = pd.read_parquet("data/telemetria.parquet")
cic = pd.read_parquet("data/ciclos.parquet")

# Normalizar ID de camión: 'CA-01' -> 'CA01' (así se cruzan las tablas)
tel["camion"] = tel["camion"].str.strip().str.replace("-", "", regex=False)
cic["camion"] = cic["camion"].str.strip()
tel = tel.sort_values(["camion", "fecha_hora"]).reset_index(drop=True)

# 1) Duplicados
print("Duplicados exactos (todas las columnas):", tel.duplicated().sum())
print("Duplicados camion+fecha_hora:", tel.duplicated(["camion", "fecha_hora"]).sum(), "\n")

# 2) Intervalo entre puntos consecutivos (segundos)
tel["dt"] = tel.groupby("camion")["fecha_hora"].diff().dt.total_seconds()

def resumen(g):
    dt = g["dt"].dropna()
    return pd.Series({
        "puntos": len(g),
        "dt_p50_s": dt.median(),
        "dt_p90_s": dt.quantile(0.9),
        "dt_max_h": dt.max() / 3600,
        "huecos_>60s": (dt > 60).sum(),
        "huecos_>10min": (dt > 600).sum(),
        "horas_en_huecos_>60s": dt[dt > 60].sum() / 3600,
        "pct_con_milisegundos": 100 * (g["fecha_hora"].dt.microsecond > 0).mean(),
    })

print("=== INTERVALOS POR CAMIÓN ===")
print(tel.groupby("camion")[["dt", "fecha_hora"]].apply(resumen).round(2).to_string(), "\n")

# 3) Puntos por día (¿intervalo lento constante o apagones?)
tel["dia"] = tel["fecha_hora"].dt.strftime("%m-%d")
print("=== PUNTOS POR DÍA (miles) ===")
print((tel.pivot_table(index="dia", columns="camion", values="dt",
                       aggfunc="size", fill_value=0) / 1000).round(1).to_string(), "\n")

# 4) Ciclos del despacho vs telemetría disponible durante el ciclo
filas = []
for cam, c in cic.groupby("camion"):
    t = tel.loc[tel["camion"] == cam, "fecha_hora"].values
    n = np.searchsorted(t, c["fin"].values) - np.searchsorted(t, c["llega_carguio"].values)
    dur_min = (c["fin"] - c["llega_carguio"]).dt.total_seconds().values / 60
    filas.append({
        "camion": cam,
        "ciclos": len(c),
        "ciclos_SIN_telemetria": int((n == 0).sum()),
        "ciclos_<1_punto_por_min": int((n < dur_min).sum()),
        "puntos_por_min_mediana": round(float(np.median(n / dur_min)), 1),
        "duracion_ciclo_mediana_min": round(float(np.median(dur_min)), 1),
    })
print("=== CICLOS DESPACHO vs TELEMETRÍA ===")
print(pd.DataFrame(filas).to_string(index=False))
