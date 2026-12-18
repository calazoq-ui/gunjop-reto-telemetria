# IA.md · Qué me dio la IA y qué corregí

## Herramienta usada

- **Claude (Anthropic), en claude.ai**, en una sola conversación de trabajo (16 y 17 de diciembre de 2026). La usé como "líder técnico": proponía cada paso, yo lo ejecutaba en mi PC o en el servidor y le devolvía la salida (capturas de pantalla).
- La IA **no tuvo acceso al servidor ni a los datos**. Todo comando contra la base lo ejecuté yo, y la IA trabajó solo con lo que yo le mostraba.

## Prompt inicial (resumen)

Le pedí que actuara como *Senior Engineer en productos embebidos, telemetría minera y data engineering*, que trabajara por etapas (conexión → exploración → hallazgo → herramienta → validación → documentación), que **no inventara tablas ni resultados**, que usara solo consultas de lectura, que protegiera las credenciales con variables de entorno y que esperara mis resultados antes de avanzar. También le indiqué que la base correcta era `acarreo_clazo` (corrección enviada por GUNJOP por WhatsApp).

## Qué me dio la IA

| Etapa | Aporte de la IA |
|---|---|
| Conexión | Diagnóstico por puertos (5432, 3306, 1433 y 27017 cerrados; 22 abierto ⇒ acceso por SSH), comandos de instalación (Python y Git con `winget`), entrada por SSH y `psql`, `SET default_transaction_read_only = on` |
| Exploración | Consultas SQL de inventario (`\dt`, muestras, conteos por camión y turno) e interpretación del modelo de datos |
| Extracción | Túnel SSH, `.env` con variables `PG*` y `extract.py` (COPY en una sesión de solo lectura) |
| Análisis | `huecos.py`, `diagnostico.py` y `validacion.py`: intervalos entre puntos, ciclos sin telemetría, comparación por destino, movimiento durante huecos, alineación de relojes y modo de falla |
| Hallazgo | Planteamiento de las hipótesis alternativas y de la prueba para descartar cada una; la idea de usar el despacho como "testigo" de la telemetría |
| Herramienta | `metricas.py`, `app.py` (Streamlit), `figuras.py`, `test_regresion.py` y `sql/consultas.sql`. La IA los probó **solo con datos sintéticos** de la misma estructura |
| Documentación | Borrador de este IA.md y del README.md |

## Errores de la IA y cómo se corrigieron

| # | Lo que dijo la IA | Qué mostró la evidencia | Cómo se detectó |
|---|---|---|---|
| 1 | Primer kit de conexión pensado para conectarse **directo** al puerto de la base | El servidor solo expone SSH (22); PostgreSQL escucha en `127.0.0.1`. Hubo que pasar a SSH + túnel | Mi prueba de puertos con `Test-NetConnection` y `ss -tln` en el servidor |
| 2 | Que `ciclos` probablemente contenía **toda la flota** (por ver CA13, CA23 y CA24) | Son los **mismos 6 camiones** que en `telemetria`; solo cambia el formato del ID (`CA01` vs `CA-01`) | El conteo por camión de ambas tablas que ejecuté en `psql` |
| 3 | Que en el tajo los camiones **suben cargados**, así que la cota de descarga sería mayor | Es al revés: carguío ~770 m y descarga ~719 m (acarreo cargado hacia abajo). Sirvió igual como validación: la cota coincide con el banco codificado en los nombres (`MJ-776`, `BOT-700`) | Salida de `validacion.py` |
| 4 | Que CA03 tenía **cortes intermitentes** cortos | 623 de sus 663 viajes ciegos caen en apagones **mayores a 2 h**. Corregí la conclusión: todos los camiones fallan con el mismo modo (apagones largos), y CA03 falla con mucha más frecuencia | Salida de `validacion.py` (sección 2) |
| 5 | Que `ciclos_<1_punto_por_min` añadía información | En los datos reales es casi igual a `ciclos_SIN_telemetria` (salvo CA03: 949 vs 663). Usé "ciclos sin telemetría" como indicador principal porque es binario, fácil de explicar y de auditar | Comparación de ambas columnas en `huecos.py` |
| 6 | Código de la app con un parámetro de Streamlit obsoleto (`use_container_width`) | Se reemplazó por `width="stretch"` | Advertencia al probar la app |

## Validaciones que hice yo

- Ejecuté cada consulta y cada script, y revisé las salidas antes de pasar al siguiente paso.
- Comprobé que la extracción estuviera completa: 2,261,686 filas = la suma de los conteos por camión del servidor; 8,747 = turnos A + B.
- Mantuve las credenciales en `.env`, fuera del código.
- Mientras el túnel estuvo abierto respeté el alcance: en el servidor vi otros servicios escuchando (por ejemplo, MongoDB en `127.0.0.1:27017`) y no los consulté, porque mis credenciales son para `acarreo_clazo`.

## Qué no hizo la IA

- No ejecutó nada en el servidor ni tuvo las credenciales en un archivo de código.
- No vio los datos reales: interpretó las salidas que yo le compartí.
- La causa física de la falla (antena, alimentación, SIM o firmware) **no la determinó ni la IA ni yo**: los datos no alcanzan para eso, y así está declarado en el README.
