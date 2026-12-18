"""Genera las figuras estáticas del README en docs/img/ (no publican datos crudos ni nombres).

Uso:  py figuras.py
"""
import os

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import LinearSegmentedColormap
import pandas as pd

import metricas as m

VERDE, AMARILLO, ROJO = "#0aac23", "#fbb315", "#dc3c3d"
AZUL, GRIS, TINTA, TINTA2, REJILLA = "#257de0", "#c2c2c2", "#191919", "#666666", "#e7e7e7"
COLOR_ESTADO = {"VERDE": VERDE, "AMARILLO": AMARILLO, "ROJO": ROJO}
OUT = "docs/img"
os.makedirs(OUT, exist_ok=True)

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": GRIS, "axes.labelcolor": TINTA2, "xtick.color": TINTA2,
    "ytick.color": TINTA2, "axes.spines.top": False, "axes.spines.right": False,
    "axes.titleweight": "bold", "axes.titlecolor": TINTA, "figure.dpi": 130,
})

tel, cic = m.cargar()
c = m.cobertura_ciclos(tel, cic)
r = m.resumen_camion(c)

# 1) Semáforo: % de ciclos sin telemetría por camión
fig, ax = plt.subplots(figsize=(8, 3.4))
r2 = r.sort_values("pct_ciego")
ax.barh(r2.index, r2["pct_ciego"], color=[COLOR_ESTADO[e] for e in r2["estado"]], height=0.6)
for y, (p, n, tot, e) in enumerate(zip(r2["pct_ciego"], r2["ciclos_ciegos"], r2["ciclos"], r2["estado"])):
    ax.text(p + 0.6, y, f"{p:.1f}%  ({int(n)} de {int(tot)} ciclos) · {e}", va="center", color=TINTA, fontsize=9)
for u in (m.UMBRAL_AMARILLO, m.UMBRAL_ROJO):
    ax.axvline(u, color=TINTA2, lw=0.8, ls=":")
ax.set_xlim(0, r2["pct_ciego"].max() * 1.7)
ax.set_xlabel("% de ciclos del despacho sin ningún punto de telemetría")
ax.set_title(f"{int(c['ciego'].sum()):,} de {len(c):,} viajes del mes sin telemetría "
             f"({100 * c['ciego'].mean():.1f}%)", loc="left")
ax.grid(axis="x", color=REJILLA, lw=0.6)
ax.set_axisbelow(True)
fig.tight_layout()
fig.savefig(f"{OUT}/1_semaforo.png")
plt.close(fig)

# 2) Mapa de calor camión x día
mat = m.ciegos_por_dia(c).T
cmap = LinearSegmentedColormap.from_list("azul", ["#ffffff", "#cce3fd", "#84b9f3", "#2370cd", "#0e3d7e"])
fig, ax = plt.subplots(figsize=(11, 3.2))
im = ax.imshow(mat.values, aspect="auto", cmap=cmap, vmin=0)
ax.set_yticks(range(len(mat.index)), mat.index)
ax.set_xticks(range(len(mat.columns)), [f.strftime("%d-%b") for f in mat.columns], rotation=90, fontsize=8)
ax.set_xticks([x - 0.5 for x in range(1, len(mat.columns))], minor=True)
ax.set_yticks([y - 0.5 for y in range(1, len(mat.index))], minor=True)
ax.grid(which="minor", color="white", lw=2)
ax.tick_params(which="minor", length=0)
for s in ax.spines.values():
    s.set_visible(False)
cb = fig.colorbar(im, ax=ax, pad=0.01)
cb.set_label("Ciclos sin telemetría", color=TINTA2)
cb.outline.set_visible(False)
ax.set_title("Ciclos sin telemetría por camión y día: crónico (fila completa) vs. episodios (bloques)", loc="left")
fig.tight_layout()
fig.savefig(f"{OUT}/2_mapa_calor.png")
plt.close(fig)

# 3) Misma ruta, distinto camión
rc, destinos = m.comparacion_ruta(c)
fig, axes = plt.subplots(1, len(destinos), figsize=(10, 3.4), sharey=True)
for ax, d in zip(axes, destinos):
    s = rc[rc["descarga"] == d].sort_values("camion")
    ax.bar(s["camion"], s["pct_ciego"], color=AZUL, width=0.6)
    for x, (p, n) in enumerate(zip(s["pct_ciego"], s["ciclos"])):
        ax.text(x, p + 1, f"{p:.0f}%\n(n={n})", ha="center", va="bottom", fontsize=8, color=TINTA)
    ax.set_title(d, loc="left", fontsize=10)
    ax.grid(axis="y", color=REJILLA, lw=0.6)
    ax.set_axisbelow(True)
axes[0].set_ylabel("% ciclos sin telemetría")
axes[0].set_ylim(0, rc["pct_ciego"].max() * 1.35 + 5)
fig.suptitle("Misma ruta y misma red: la diferencia está en el equipo de cada camión",
             x=0.01, ha="left", fontweight="bold", color=TINTA)
fig.tight_layout()
fig.savefig(f"{OUT}/3_misma_ruta.png")
plt.close(fig)

# 4) Línea de tiempo del peor día del camión con más ciclos ciegos
cam = r.index[0]
dia = c[c["camion"] == cam].groupby("fecha")["ciego"].sum().idxmax()
ini, fin = pd.Timestamp(dia), pd.Timestamp(dia) + pd.Timedelta(days=1)
cd = c[(c["camion"] == cam) & (c["llega_carguio"] >= ini) & (c["llega_carguio"] < fin)]
td = tel[(tel["camion"] == cam) & (tel["fecha_hora"] >= ini) & (tel["fecha_hora"] < fin)]
fig, ax = plt.subplots(figsize=(11, 3.4))
for _, row in cd.iterrows():
    ax.axvspan(row["llega_carguio"], row["fin"], color=ROJO if row["ciego"] else GRIS,
               alpha=0.35 if row["ciego"] else 0.3, lw=0)
ax.scatter(td["fecha_hora"], td["velocidad"], s=4, color=AZUL, label="Punto de telemetría")
ax.fill_between([], [], color=GRIS, alpha=0.3, label="Ciclo del despacho con telemetría")
ax.fill_between([], [], color=ROJO, alpha=0.35, label="Ciclo del despacho SIN telemetría")
ax.set_xlim(ini, fin)
ax.set_ylabel("Velocidad (km/h)")
ax.xaxis.set_major_formatter(matplotlib.dates.DateFormatter("%H:%M"))
ax.legend(loc="upper left", bbox_to_anchor=(0, 1.22), ncol=3, frameon=False, fontsize=9)
ax.set_title(f"{cam} · {dia:%d-%b}: {len(cd)} ciclos en el despacho, {int(cd['ciego'].sum())} sin telemetría",
             loc="left", pad=28)
ax.grid(axis="y", color=REJILLA, lw=0.6)
ax.set_axisbelow(True)
fig.tight_layout()
fig.savefig(f"{OUT}/4_linea_tiempo.png")
plt.close(fig)

print(f"Figuras guardadas en {OUT}/ : 1_semaforo.png, 2_mapa_calor.png, 3_misma_ruta.png, 4_linea_tiempo.png")
