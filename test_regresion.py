"""Prueba de regresión: metricas.py debe reproducir los números validados con los
scripts exploratorios (huecos.py, diagnostico.py, validacion.py) sobre los datos reales.

Uso:  py test_regresion.py
"""
import metricas as m

ESPERADO = {
    "filas_telemetria": 2_261_686,
    "filas_ciclos": 8_747,
    "ciclos_ciegos_flota": 1_155,
    "horas_ciegas_flota": 453,
    "toneladas_ciegas_flota": 267_282,
    "ciegos_por_camion": {"CA01": 154, "CA03": 663, "CA04": 0, "CA13": 247, "CA23": 86, "CA24": 5},
}

tel, cic = m.cargar()
c = m.cobertura_ciclos(tel, cic)

obtenido = {
    "filas_telemetria": len(tel),
    "filas_ciclos": len(c),
    "ciclos_ciegos_flota": int(c["ciego"].sum()),
    "horas_ciegas_flota": round(c["min_ciego"].sum() / 60),
    "toneladas_ciegas_flota": round(c["t_ciego"].sum()),
    "ciegos_por_camion": {k: int(v) for k, v in c.groupby("camion")["ciego"].sum().items()},
}

fallos = 0
for k, esp in ESPERADO.items():
    ok = obtenido[k] == esp
    fallos += not ok
    print(f"[{'OK ' if ok else 'FALLA'}] {k}: esperado={esp}  obtenido={obtenido[k]}")

print("\nResumen por camión:")
print(m.resumen_camion(c).to_string())
print(f"\nEpisodios de alerta (>= {m.RACHA_ALERTA} ciclos ciegos seguidos): {len(m.alertas_racha(c))}")
print("\nRESULTADO:", "TODO OK" if fallos == 0 else f"{fallos} diferencia(s) - revisar antes de continuar")
