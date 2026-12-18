"""Cobertura de telemetría usando el despacho como testigo.

Idea central: el sistema de despacho registra cada ciclo de acarreo de forma
independiente al equipo embarcado. Si el despacho cierra un ciclo y no existe
ningún punto de telemetría entre `llega_carguio` y `fin`, ese viaje ocurrió
"a ciegas": el camión trabajó y la operación no tuvo posición, velocidad ni
combustible de ese tramo.
"""
import numpy as np
import pandas as pd

UMBRAL_ROJO = 10.0       # % de ciclos ciegos en el período
UMBRAL_AMARILLO = 2.0
UMBRAL_APAGON_H = 2.0    # hueco que contiene al ciclo ciego
RACHA_ALERTA = 2         # ciclos ciegos consecutivos que disparan alerta (~40 min)


def cargar(ruta="data"):
    """Lee los parquet de extract.py y normaliza el ID de camión ('CA-01' -> 'CA01')."""
    tel = pd.read_parquet(f"{ruta}/telemetria.parquet",
                          columns=["camion", "fecha_hora", "x", "y", "cota", "velocidad"])
    cic = pd.read_parquet(f"{ruta}/ciclos.parquet")
    tel["camion"] = tel["camion"].astype(str).str.strip().str.replace("-", "", regex=False)
    cic["camion"] = cic["camion"].astype(str).str.strip()
    tel = tel.sort_values(["camion", "fecha_hora"]).reset_index(drop=True)
    return tel, cic


def cobertura_ciclos(tel, cic):
    """Agrega a cada ciclo: puntos de telemetría dentro, si es ciego y el hueco que lo contiene."""
    partes = []
    for cam, c in cic.groupby("camion"):
        t = tel.loc[tel["camion"] == cam, "fecha_hora"].values
        c = c.copy()
        if len(t) == 0:
            c["pts"] = 0
            c["hueco_h"] = np.nan
            partes.append(c)
            continue
        i0 = np.searchsorted(t, c["llega_carguio"].values)
        i1 = np.searchsorted(t, c["fin"].values)
        c["pts"] = i1 - i0
        antes = t[np.clip(i0 - 1, 0, len(t) - 1)]
        despues = t[np.clip(i0, 0, len(t) - 1)]
        c["hueco_h"] = np.where(c["pts"] == 0, (despues - antes) / np.timedelta64(1, "h"), 0.0)
        partes.append(c)
    c = pd.concat(partes, ignore_index=True)
    c["dur_min"] = (c["fin"] - c["llega_carguio"]).dt.total_seconds() / 60
    c["ciego"] = c["pts"] == 0
    c["pts_min"] = c["pts"] / c["dur_min"]
    c["fecha"] = c["llega_carguio"].dt.normalize()
    c["min_ciego"] = c["dur_min"] * c["ciego"]
    c["t_ciego"] = c["toneladas_reales"] * c["ciego"]
    c["modo"] = np.where(~c["ciego"], "",
                         np.where(c["hueco_h"] > UMBRAL_APAGON_H, "apagón >2h", "corte ≤2h"))
    return c.sort_values("llega_carguio").reset_index(drop=True)


def estado(pct):
    if pct >= UMBRAL_ROJO:
        return "ROJO"
    return "AMARILLO" if pct >= UMBRAL_AMARILLO else "VERDE"


def resumen_camion(c):
    r = c.groupby("camion").agg(
        ciclos=("ciego", "size"),
        ciclos_ciegos=("ciego", "sum"),
        horas_ciegas=("min_ciego", lambda s: s.sum() / 60),
        toneladas_ciegas=("t_ciego", "sum"),
        pts_min_mediana=("pts_min", "median"),
    )
    r["pct_ciego"] = 100 * r["ciclos_ciegos"] / r["ciclos"]
    r["estado"] = r["pct_ciego"].apply(estado)
    return r.round(1).sort_values("pct_ciego", ascending=False)


def ciegos_por_dia(c):
    """Matriz día x camión con el número de ciclos ciegos."""
    return c.pivot_table(index="fecha", columns="camion", values="ciego",
                         aggfunc="sum", fill_value=0).astype(int)


def comparacion_ruta(c, top=2):
    """% de ciclos ciegos por camión en los destinos con más ciclos (misma ruta => misma red)."""
    destinos = c["descarga"].value_counts().head(top).index.tolist()
    sub = c[c["descarga"].isin(destinos)]
    r = sub.groupby(["descarga", "camion"]).agg(ciclos=("ciego", "size"), ciegos=("ciego", "sum"))
    r["pct_ciego"] = (100 * r["ciegos"] / r["ciclos"]).round(1)
    return r.reset_index(), destinos


def alertas_racha(c, min_racha=RACHA_ALERTA):
    """Episodios de >= min_racha ciclos ciegos consecutivos por camión.

    `alerta_en` es el momento en que la regla habría avisado (fin del ciclo n° min_racha).
    """
    filas = []
    for cam, g in c.sort_values("llega_carguio").groupby("camion"):
        bloque = (g["ciego"] != g["ciego"].shift()).cumsum()
        for _, r in g[g["ciego"]].groupby(bloque[g["ciego"]]):
            if len(r) >= min_racha:
                filas.append({
                    "camion": cam,
                    "inicio": r["llega_carguio"].iloc[0],
                    "fin": r["fin"].iloc[-1],
                    "alerta_en": r["fin"].iloc[min_racha - 1],
                    "ciclos_ciegos": len(r),
                    "horas": round(r["dur_min"].sum() / 60, 1),
                    "toneladas": round(r["toneladas_reales"].sum()),
                })
    cols = ["camion", "inicio", "fin", "alerta_en", "ciclos_ciegos", "horas", "toneladas"]
    if not filas:
        return pd.DataFrame(columns=cols)
    return pd.DataFrame(filas)[cols].sort_values("inicio").reset_index(drop=True)
