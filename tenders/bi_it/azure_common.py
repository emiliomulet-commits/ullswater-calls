"""Azure SQL connection and table load, the same way as tenders/bi/azure/load_azure.py (BI branch), so both loaders agree."""
import json
import os
import time

import pyodbc


def connect():
    srv = os.environ["AZURE_SQL_SERVER"].strip()
    if "." not in srv:
        srv += ".database.windows.net"
    db = os.environ.get("AZURE_SQL_DB", "licitaciones_ti").strip()
    drv = next((d for d in pyodbc.drivers() if "ODBC Driver 18" in d), None) or next(d for d in pyodbc.drivers() if "SQL Server" in d)
    cs = (f"DRIVER={{{drv}}};SERVER=tcp:{srv},1433;DATABASE={db};UID={os.environ['AZURE_SQL_USER'].strip()};"
          f"PWD={os.environ['AZURE_SQL_PASSWORD']};Encrypt=yes;TrustServerCertificate=no;Connection Timeout=60;")
    for _ in range(6):  # a paused free database takes up to a minute to wake up
        try:
            return pyodbc.connect(cs, autocommit=False)
        except pyodbc.Error as e:
            print("conexión fallida, reintento:", str(e)[:200], flush=True)
            time.sleep(30)
    raise SystemExit("no se pudo conectar a Azure SQL")


def sqltype(vals):
    vs = [v for v in vals if v is not None]
    if vs and all(isinstance(v, int) and not isinstance(v, bool) for v in vs):
        return "BIGINT"
    if vs and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vs):
        return "FLOAT"
    n = max((len(str(v)) for v in vs), default=1)
    return f"NVARCHAR({max(16, min(4000, n * 2))})" if n <= 2000 else "NVARCHAR(MAX)"


def load(cur, table, cols, rows):
    rows = [[(json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v) for v in r] for r in rows]
    types = [sqltype([r[i] for r in rows]) for i in range(len(cols))]
    cur.execute(f"IF OBJECT_ID('dbo.{table}', 'U') IS NOT NULL DROP TABLE dbo.{table}")
    cur.execute(f"CREATE TABLE dbo.{table} (" + ", ".join(f"[{c}] {t}" for c, t in zip(cols, types)) + ")")
    if rows:
        cur.fast_executemany = True
        q = f"INSERT INTO dbo.{table} (" + ", ".join(f"[{c}]" for c in cols) + ") VALUES (" + ", ".join("?" * len(cols)) + ")"
        for i in range(0, len(rows), 5000):
            cur.executemany(q, rows[i:i + 5000])
    print(f"{table}: {len(rows):,} filas", flush=True)
