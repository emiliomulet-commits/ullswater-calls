#!/usr/bin/env python3
"""Load the EU IT tenders history (tools/eu_build_db.py + tools/eu_load_readings.py) into Azure SQL (licitaciones_ti):
tables eu_organismo, eu_aviso, eu_licitacion, eu_documento, eu_lectura, eu_producto (replaced on every run) and two views for
Power BI. Same connection secrets and helpers as the Spanish and Italian loaders (tenders/bi_it/azure_common.py).

  python tools/eu_load_azure.py <eu_licitaciones.sqlite>

Views:
  v_eu_licitacion_ia   every EU tender with its AI reading when it has one (class, family, object, amount, products…)
  v_eu_producto_ia     every product/brand the AI found, with its tender (year, buyer, value)
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tenders/bi_it"))
from azure_common import connect, load  # noqa: E402

TABLES = ["eu_organismo", "eu_aviso", "eu_licitacion", "eu_documento", "eu_lectura", "eu_producto"]
VIEWS = [
    ("v_eu_licitacion_ia",
     "SELECT l.lic_id, l.origen, l.anio, l.fecha, l.titulo, l.comprador, l.categoria, l.cpv, l.ti_cpv, l.valor, l.ft_id, l.referencia, "
     "l.plazo, l.n_documentos, l.url, l.para_lectura_ia, CASE WHEN r.lic_id IS NULL THEN 0 ELSE 1 END AS leida_ia, r.clase_ti, r.familia_ti, "
     "r.frontera, r.objeto AS objeto_ia, r.importe AS importe_ia, r.forma, r.meses, r.programa, r.criterio, r.n_productos "
     "FROM dbo.eu_licitacion l LEFT JOIN dbo.eu_lectura r ON r.lic_id = l.lic_id"),
    ("v_eu_producto_ia",
     "SELECT p.*, l.anio, l.fecha, l.titulo, l.comprador, l.categoria, l.valor, r.clase_ti, r.familia_ti "
     "FROM dbo.eu_producto p JOIN dbo.eu_licitacion l ON l.lic_id = p.lic_id LEFT JOIN dbo.eu_lectura r ON r.lic_id = p.lic_id"),
]


def main(dbp):
    s = sqlite3.connect(dbp)
    con = connect()
    cur = con.cursor()
    for t in TABLES:
        q = s.execute(f"SELECT * FROM {t}")
        load(cur, t, [d[0] for d in q.description], [list(r) for r in q.fetchall()])
    for v, q in VIEWS:
        cur.execute(f"CREATE OR ALTER VIEW dbo.{v} AS {q}")
    con.commit()
    for row in cur.execute("SELECT anio, COUNT(*), SUM(leida_ia), SUM(CASE WHEN clase_ti IN ('ti_nucleo','ti_parcial') THEN 1 ELSE 0 END) "
                           "FROM dbo.v_eu_licitacion_ia WHERE anio >= 2016 GROUP BY anio ORDER BY anio").fetchall():
        print("año", row[0], "licitaciones", row[1], "leídas con IA", row[2], "TI", row[3], flush=True)
    con.close()


if __name__ == "__main__":
    main(sys.argv[1])
