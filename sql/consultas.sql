-- =====================================================================
-- Consultas usadas en el reto (PostgreSQL 15, base acarreo_clazo).
-- Todas de solo lectura. Sesión blindada con:
SET default_transaction_read_only = on;
-- =====================================================================

-- ---------------------------------------------------------------------
-- A. Exploración (EJECUTADAS en el servidor con psql)
-- ---------------------------------------------------------------------

-- A1. Tablas de usuario  ->  public.ciclos, public.telemetria
-- \dt public.*

-- A2. Muestra de cada tabla
SELECT * FROM ciclos LIMIT 5;
SELECT * FROM telemetria LIMIT 5;

-- A3. Cobertura del despacho por camión
--     Resultado: 6 camiones (CA01, CA03, CA04, CA13, CA23, CA24), 15-ago a 14/15-sep-2026
SELECT camion, COUNT(*) AS ciclos, MIN(llega_carguio) AS desde, MAX(fin) AS hasta
FROM ciclos GROUP BY camion ORDER BY camion;

-- A4. Cobertura de la telemetría por camión
--     Resultado: de 57.321 puntos (CA-03) a 811.337 (CA-13); el ID usa guion ('CA-03')
SELECT camion, COUNT(*) AS puntos, MIN(fecha_hora) AS desde, MAX(fecha_hora) AS hasta
FROM telemetria GROUP BY camion ORDER BY camion;

-- A5. Turnos  ->  A = 4.496, B = 4.251
SELECT turno, COUNT(*) FROM ciclos GROUP BY turno;

-- A6. Extracción completa (la hace extract.py una sola vez, vía COPY)
-- COPY (SELECT * FROM ciclos)     TO STDOUT WITH CSV HEADER;
-- COPY (SELECT * FROM telemetria) TO STDOUT WITH CSV HEADER;

-- ---------------------------------------------------------------------
-- B. Versión SQL del indicador para producción
--    (NO ejecutada en el servidor del reto: el cálculo se hizo en Python,
--     metricas.py. Es la traducción propuesta para correrla por turno.)
-- ---------------------------------------------------------------------

-- B1. Ciclos ciegos: ciclos del despacho sin ningún punto de telemetría del
--     mismo camión entre la llegada al carguío y el fin del ciclo.
--     Nota de rendimiento: en producción conviene guardar el ID ya normalizado
--     en telemetria e indexar (camion, fecha_hora); REPLACE() impide usar el índice.
SELECT c.camion,
       c.ciclo_id,
       c.llega_carguio,
       c.fin,
       c.toneladas_reales
FROM ciclos c
WHERE c.fin >= now() - interval '12 hours'          -- último turno
  AND NOT EXISTS (
        SELECT 1
        FROM telemetria t
        WHERE REPLACE(t.camion, '-', '') = c.camion
          AND t.fecha_hora BETWEEN c.llega_carguio AND c.fin)
ORDER BY c.camion, c.llega_carguio;

-- B2. Semáforo por camión del último turno
WITH cobertura AS (
    SELECT c.camion,
           NOT EXISTS (
               SELECT 1 FROM telemetria t
               WHERE REPLACE(t.camion, '-', '') = c.camion
                 AND t.fecha_hora BETWEEN c.llega_carguio AND c.fin) AS ciego
    FROM ciclos c
    WHERE c.fin >= now() - interval '12 hours'
)
SELECT camion,
       COUNT(*)                                     AS ciclos,
       COUNT(*) FILTER (WHERE ciego)                AS ciclos_ciegos,
       ROUND(100.0 * COUNT(*) FILTER (WHERE ciego) / COUNT(*), 1) AS pct_ciego,
       CASE WHEN 100.0 * COUNT(*) FILTER (WHERE ciego) / COUNT(*) >= 10 THEN 'ROJO'
            WHEN 100.0 * COUNT(*) FILTER (WHERE ciego) / COUNT(*) >= 2  THEN 'AMARILLO'
            ELSE 'VERDE' END                        AS estado
FROM cobertura
GROUP BY camion
ORDER BY pct_ciego DESC;
