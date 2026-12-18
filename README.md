# 1 de cada 8 viajes de acarreo ocurre sin telemetría, y nadie lo está viendo

**Reto técnico GUNJOP · Carlos Lazo · diciembre 2026**
Datos: base `acarreo_clazo` (PostgreSQL 15), 6 camiones, 15-ago al 14-sep-2026.

---

## Resumen

La operación tiene dos sistemas que registran a los mismos camiones: el **despacho** (tabla `ciclos`, cada viaje con sus tiempos y toneladas) y la **telemetría** embarcada (tabla `telemetria`, posición, velocidad y combustible cada pocos segundos). Al cruzarlos encontré que:

- **1,155 de 8,747 viajes del mes (13.2 %) no tienen ni un solo punto de telemetría.** Suman **453 horas de operación** y **267,282 toneladas** movidas sin posición, velocidad ni consumo.
- Fueron **viajes reales**: duran lo mismo (20.1 vs 20.2 min) y llevan la misma carga según el sensor de carga útil (236.2 vs 236.4 t) que los viajes con telemetría.
- **La causa está en el equipo embarcado, no en la red.** En la misma ruta (BOT-700-DES_RAM_S), CA04 nunca perdió datos (0 % de 821 viajes) y CA03 los perdió en el 42 % de 721 viajes.
- **CA03 estuvo "ciego" en el 42 % de sus viajes durante todo el mes**, casi todos los días, y el problema no se corrigió en 31 días. El episodio de CA13 del 06 al 11-sep empeoró día a día (28 → 63 viajes ciegos por día).

**Lo que construí:** un *monitor de salud de telemetría* (Streamlit) que usa el despacho como testigo. Cada ciclo cerrado prueba que el camión trabajó, así que si en ese intervalo no llegó telemetría, el equipo de ese camión está fallando. El monitor muestra un semáforo por camión, un mapa de días afectados y la evidencia de la causa, y genera **alertas accionables** cuando un camión cierra 2 ciclos seguidos sin telemetría (~40 min). No requiere ningún sensor nuevo, solo cruzar dos sistemas que ya existen.

![Semáforo por camión](docs/img/1_semaforo.png)

---

## Por qué importa

La telemetría es la base de casi todo lo que se monitorea en una flota: velocidades y excesos en rampa, tiempos de cola reales, consumo de combustible por ruta, rutas tomadas y paradas no programadas. Un viaje sin telemetría es un viaje en el que **nada de eso se puede saber ni controlar**.

El problema es silencioso. En el despacho, CA03 aparece trabajando con normalidad (1,567 ciclos, el segundo con más viajes de la flota). Solo al cruzar el despacho con la telemetría se ve que **la operación no tiene datos de 4 de cada 10 de sus viajes**. Cualquier indicador construido sobre la telemetría, como litros por tonelada o velocidad media por ruta, está calculado sobre una flota incompleta y sesgada hacia los camiones que sí transmiten.

Para un fabricante de equipos embarcados, además, es una medida directa de la **confiabilidad del producto en campo**: los equipos que más datos generan (CA13 y CA23, 2 s de intervalo) no son los más confiables, y el más simple y estable (CA04, ~10 s) tuvo 0 viajes ciegos.

---

## Qué encontré

### 1. Cobertura de telemetría por camión

| Camión | Ciclos (despacho) | Puntos de telemetría | Intervalo p50 / p90 | Horas en huecos > 60 s | Ciclos sin telemetría | % |
|---|---|---|---|---|---|---|
| **CA03** | 1,567 | 57,321 | 11 s / 30 s | **521 h (70 % del mes)** | **663** | **42.3 %** |
| CA13 | 1,501 | 811,337 | 2 s / 4 s | 200 h | 247 | 16.5 % |
| CA01 | 1,466 | 392,328 | 2 s / 16 s | 149 h | 154 | 10.5 % |
| CA23 | 1,227 | 639,925 | 2 s / 4 s | 267 h | 86 | 7.0 % |
| CA24 | 1,345 | 163,529 | 10 s / 30 s | 128 h | 5 | 0.4 % |
| **CA04** | 1,641 | 197,246 | 9 s / 30 s | 29 h | **0** | **0.0 %** |
| **Flota** | **8,747** | **2,261,686** | | | **1,155** | **13.2 %** |

Se observan **perfiles de equipo distintos**. CA13 y CA23 registran con milisegundos y un intervalo de 2 s. CA04 y CA24 registran en segundos enteros, con una mediana de ~10 s y un p90 de exactamente 30 s, lo que sugiere un registro por evento con un máximo de 30 s. *Esto último es una hipótesis: los datos no dicen qué hardware o firmware lleva cada camión.*

### 2. ¿Crónico o episodio?

![Mapa de calor](docs/img/2_mapa_calor.png)

- **CA03 es crónico:** tuvo viajes ciegos casi todos los días del mes, de 20 a 48 por día.
- **CA01, CA13 y CA23 tienen episodios:**
  - CA01: del 27-ago al 02-sep, con un pico de 61 viajes el 01-sep.
  - CA13: del 20 al 24-ago y del 06 al 11-sep.
  - CA23: días aislados.
- **CA04 y CA24 están sanos.** El hueco de 83 h de CA24 (30-ago al 01-sep) coincide con días en que **no tuvo ciclos**: el camión no trabajó, y la telemetría lo reflejó correctamente.

### 3. Modo de falla: apagones largos con el camión trabajando

El **96 % de los viajes ciegos (1,105 de 1,155)** cae dentro de un hueco de telemetría **mayor a 2 horas**. No son cortes de segundos: el equipo deja de enviar datos durante horas mientras el camión opera, y esos datos **nunca llegan a la base** (no se recuperan después).

En CA03, el 71 % de sus huecos mayores a 5 min terminan con el camión **a más de 200 m** de donde desapareció (salto mediano de 834 m): **circuló sin transmitir**. En los demás camiones, los huecos largos ocurren mayormente estacionados (salto de 0–30 m, velocidad previa de 0), lo que es compatible con el equipo apagado junto con el camión, que es lo esperable.

![Línea de tiempo](docs/img/4_linea_tiempo.png)

---

## Cómo lo verifiqué

| Pregunta | Prueba | Resultado |
|---|---|---|
| ¿La extracción está completa? | Comparar filas en Parquet con `COUNT(*)` por camión en el servidor | 2,261,686 = suma exacta por camión; 8,747 = turnos A (4,496) + B (4,251) |
| ¿Hay duplicados? | `duplicated()` total y por (camión, fecha_hora) | 0 y 0 |
| ¿Se pueden cruzar las tablas? | Normalizar el ID (`CA-01` en telemetría = `CA01` en despacho) | 6 camiones idénticos en ambas tablas |
| **¿Los relojes están alineados?** | Punto de telemetría más cercano (±15 s) a cada evento del despacho | Se emparejan el 94–96 % de los eventos; velocidad de 4–9 km/h en llegadas y salidas (maniobra) |
| ¿La telemetría describe el mismo lugar? | Cota del GPS en el carguío y en la descarga | ~770 m en el carguío (frentes `MJ-776…`, `MJ-785…`) y ~719 m en la descarga (`BOT-700…`, `BOT-738…`): coincide con el banco codificado en los nombres del despacho |
| ¿Los viajes ciegos fueron reales? | Comparar duración y `toneladas_reales` (sensor independiente) | 20.1 vs 20.2 min; 236.2 vs 236.4 t |

---

## Qué descarté

| Hipótesis | Por qué la descarté |
|---|---|
| Los "viajes ciegos" son errores del despacho | Tienen la misma duración y la misma carga medida por otro sensor |
| Es la cobertura de red (LTE) en ciertas zonas | En la misma ruta y el mismo destino, CA04 = 0 % y CA03 = 42–51 %. Si fuera la red, fallarían todos |
| Depende del turno o de la hora | Flota entre 11 % y 17 % en casi todas las horas; CA03 alto en ambos turnos (45 % A, 40 % B) y CA04 en 0 % en ambos |
| El camión estaba apagado (hueco legítimo) | Hay ciclos del despacho dentro del hueco, y en CA03 el camión reaparece a 834 m (mediana) |
| CA03 tiene cortes intermitentes cortos | Era mi hipótesis inicial; los datos mostraron que 623 de sus 663 viajes ciegos caen en apagones mayores a 2 h |
| Desfase de reloj entre sistemas | Se emparejan el 94–96 % de los eventos a ±15 s |

**Hallazgo secundario, no concluyente:** `toneladas_reales` (mediana de 236 t) supera de forma sistemática a `toneladas` del despacho (mediana de 211.5 t, casi constante), un ~12 % más. Puede ser que la producción reportada esté subestimada, que haya sobrecarga o que el sensor esté descalibrado. Con estos datos no puedo saber cuál de los dos valores es el correcto, así que no lo presento como hallazgo.

---

## La herramienta: monitor de salud de telemetría

```
PostgreSQL (servidor) --COPY, solo lectura--> extract.py --> data/*.parquet
                                                               |
                                             metricas.py  (lógica única y probada)
                                          /       |        \
                                    app.py    figuras.py   test_regresion.py
                                 (Streamlit)  (README)     (regresión)
```

| Sección del monitor | Para qué sirve |
|---|---|
| KPIs | Ciclos, viajes ciegos, horas y toneladas sin telemetría en el período elegido |
| 1 · Estado por camión | Semáforo: VERDE < 2 %, AMARILLO < 10 %, ROJO ≥ 10 % de viajes ciegos |
| 2 · Mapa de calor | Distingue una falla crónica de un episodio |
| 3 · Misma ruta | Evidencia de que la causa es el equipo y no la red |
| 4 · Línea de tiempo | Muestra el hueco: ciclos del despacho frente a puntos de telemetría en un día |
| 5 · Alertas | Episodios de N ciclos ciegos seguidos: cuándo habría sonado la alerta, horas y toneladas; exportable a CSV |

**Regla de acción propuesta:** cuando un camión cierra **2 ciclos seguidos** sin telemetría, avisar a mantenimiento de equipos embarcados con el camión, la hora del último dato y la ubicación. La sección 5 del monitor lista las alertas que la regla habría generado en el mes. El episodio de CA13 del 06-sep ya sumaba 28 viajes ciegos ese mismo día: se habría detectado el primer día y no después de seis.

**En producción**, la misma regla corre por turno directamente contra la base (`sql/consultas.sql`, sección B). Esa versión SQL es una traducción propuesta y **no la ejecuté** en el servidor del reto.

![Misma ruta](docs/img/3_misma_ruta.png)

---

## Limitaciones

- **Un mes y 6 camiones.** Los umbrales (2 %, 10 %, racha de 2) son una propuesta inicial y hay que calibrarlos con la operación.
- **Mide ausencia total**, no baja densidad: un viaje con 1 solo punto cuenta como cubierto. `puntos/min` se muestra aparte.
- **No identifica la causa física** (antena, alimentación, tarjeta SIM, firmware o buffer). Para eso hay que inspeccionar el equipo de CA03 y comparar su configuración con la de CA04.
- No sé si los datos se perdieron en el equipo, en la red o en la ingesta del servidor. Solo sé que no llegaron a la base.
- La herramienta corre sobre una extracción del mes; no está conectada en tiempo real.

## Qué haría después (en producción)

1. **Inspeccionar el equipo de CA03** (alimentación, antena, SIM, versión de firmware) y compararlo con el de CA04, que es la referencia sana.
2. **Store-and-forward en el firmware:** guardar en memoria local mientras no hay enlace y reenviar después, para que un apagón de red no sea una pérdida de datos.
3. **Heartbeat del equipo:** un mensaje de vida cada N segundos aunque el camión esté detenido, para distinguir "camión apagado" de "equipo caído" sin depender del despacho.
4. Correr el monitor por turno contra la base, con alertas por correo o WhatsApp al responsable de equipos embarcados.

---

## Cómo ejecutarlo

Requisitos: Python 3.12, acceso SSH al servidor y credenciales de la base.

```powershell
git clone <url-del-repo>; cd <repo>
py -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

1. Crear `.env` (no se versiona) con `PGHOST=localhost`, `PGPORT=15432`, `PGDATABASE=acarreo_clazo`, `PGUSER=...` y `PGPASSWORD=...`.
2. Abrir un túnel SSH en otra terminal: `ssh -N -L 15432:localhost:5432 <usuario>@<servidor>`.
3. Ejecutar, en orden:

```powershell
py extract.py           # descarga ciclos y telemetria a data/*.parquet (una sola lectura)
py huecos.py            # exploración: intervalos, puntos por día, ciclos sin telemetría
py diagnostico.py       # causa: turno, hora, destino, movimiento durante huecos
py validacion.py        # alineación de relojes, modo de falla, impacto
py test_regresion.py    # metricas.py reproduce los números validados
py figuras.py           # genera docs/img/*.png
streamlit run app.py    # monitor interactivo
```

Los datos (`data/`) y las credenciales (`.env`) no se publican en el repositorio.

| Archivo | Contenido |
|---|---|
| `extract.py` | Extracción con `COPY` en una sesión de solo lectura |
| `huecos.py`, `diagnostico.py`, `validacion.py` | Análisis exploratorio, en el orden en que se hizo |
| `metricas.py` | Lógica del indicador (usada por la app, las figuras y la prueba) |
| `app.py` | Monitor en Streamlit |
| `figuras.py` | Figuras estáticas del README |
| `test_regresion.py` | Prueba de regresión contra los números validados |
| `sql/consultas.sql` | Consultas ejecutadas y versión SQL del indicador para producción |
| `IA.md` | Qué aportó la IA y qué corregí |
