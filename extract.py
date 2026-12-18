"""Extrae ciclos y telemetria a data/*.parquet (una sola lectura, sesión read-only).

Requiere un túnel SSH activo:  ssh -N -L 15432:localhost:5432 <usuario>@<servidor>
y un archivo .env con PGHOST, PGPORT, PGDATABASE, PGUSER, PGPASSWORD.
"""
import os, time
import pandas as pd
import psycopg2
from dotenv import load_dotenv

load_dotenv()
os.makedirs("data", exist_ok=True)

FECHAS = {
    "ciclos": ["llega_carguio", "sale_cargado", "llega_descarga", "sale_vacio", "fin"],
    "telemetria": ["fecha_hora"],
}

conn = psycopg2.connect()            # usa PGHOST, PGPORT, etc. del .env
conn.set_session(readonly=True)      # la sesión no puede escribir

for tabla, cols_fecha in FECHAS.items():
    t0 = time.time()
    csv = f"data/{tabla}.csv"
    with conn.cursor() as cur, open(csv, "w", encoding="utf-8", newline="") as f:
        cur.copy_expert(f"COPY (SELECT * FROM {tabla}) TO STDOUT WITH CSV HEADER", f)
    df = pd.read_csv(csv)
    for c in cols_fecha:
        df[c] = pd.to_datetime(df[c], format="ISO8601")
    df.to_parquet(f"data/{tabla}.parquet", index=False)
    os.remove(csv)
    print(f"{tabla}: {df.shape[0]:,} filas x {df.shape[1]} cols  ({time.time()-t0:.0f} s)")
    print(df.dtypes.to_string(), "\n")

conn.close()
