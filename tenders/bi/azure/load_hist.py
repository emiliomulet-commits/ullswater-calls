#!/usr/bin/env python3
"""Load the historic IT tenders database (bi-hist.yml, tenders 2019-2025 from PLACSP open data, no AI) into Azure SQL as
h_* tables, and views that join them with 2026: v_licitacion_todas, v_resultado_todas (+ year), v_adjudicaciones_todas.

  python tenders/bi/azure/load_hist.py <licitaciones_ti_hist.sqlite>
"""
import sqlite3
import sys

sys.path.insert(0, __import__("os").path.dirname(__file__))
from load_azure import connect, load  # noqa: E402


def main(dbp):
    con = connect()
    cur = con.cursor()
    s = sqlite3.connect(dbp)
    for t in ("licitacion", "lote", "resultado", "criterio", "documento"):
        try:
            q = s.execute(f"SELECT * FROM {t}")
        except sqlite3.OperationalError:
            continue
        cols = [d[0] for d in q.description]
        load(cur, f"h_{t}", cols, [list(r) for r in q])
        con.commit()
    for v, a, b in (("v_licitacion_todas", "licitacion", "h_licitacion"), ("v_resultado_todas", "resultado", "h_resultado"),
                    ("v_lote_todas", "lote", "h_lote")):
        ca = {r[0] for r in cur.execute(f"SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = '{a}'").fetchall()}
        cb = [r[0] for r in cur.execute(f"SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = '{b}' ORDER BY ORDINAL_POSITION").fetchall()]
        common = ", ".join(f"[{c}]" for c in cb if c in ca)
        if not common:
            continue
        cur.execute(f"CREATE OR ALTER VIEW dbo.{v} AS SELECT {common}, '2026' AS origen FROM dbo.{a} UNION ALL SELECT {common}, '2019-2025' AS origen FROM dbo.{b}")
        con.commit()
        print(v, "ok", flush=True)
    cur.execute("CREATE OR ALTER VIEW dbo.v_adjudicaciones_todas AS SELECT r.*, LEFT(l.fecha_publicacion, 4) AS anio, l.titulo, l.organismo, l.nivel, "
                "l.comunidad, l.provincia, l.tipo_contrato, l.procedimiento, l.cpv_principal, l.ti_familias, l.url FROM dbo.v_resultado_todas r "
                "JOIN dbo.v_licitacion_todas l ON l.id = r.licitacion")
    con.commit()
    print("histórico cargado", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
