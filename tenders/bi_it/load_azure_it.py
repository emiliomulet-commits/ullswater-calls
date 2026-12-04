#!/usr/bin/env python3
"""Loads the Italian IT tenders database (build_db_it_2026.py) into the same Azure SQL database as Spain (licitaciones_ti),
as tables it_licitacion, it_lote, it_resultado, it_criterio, it_documento, it_aviso, and (re)creates views that put both countries side by side.

  python tenders/bi_it/load_azure_it.py <licitaciones_ti_it_2026.sqlite>

Same connection secrets as the Spanish loader: AZURE_SQL_SERVER, AZURE_SQL_USER, AZURE_SQL_PASSWORD (AZURE_SQL_DB optional).
The Spanish tables (licitacion, resultado, ia_* …) are loaded by tenders/bi/azure/load_azure.py on the BI branch and are not
touched here. The AI tables ia_* already hold the Italian readings (id «it-<idAvviso>», pais = IT), which match
it_licitacion.id, so the *_pais views below show them with their tender data.

Views for Power BI (column «pais» = ES or IT):
  v_licitacion_pais          every tender of both countries with the common fields
  v_adjudicaciones_pais      every award (winner, amount, discount) with its tender
  v_tecnologias_ia_pais, v_licitadores_ia_pais, v_perfiles_ia_pais, v_precios_ganador_ia_pais   AI readings with their tender
"""
import os
import sqlite3
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from azure_common import connect, load  # noqa: E402

LIC = ("id, pais, titulo, organismo, nivel, comunidad, provincia, estado, tipo_contrato, procedimiento, fecha_publicacion, "
       "importe_licitacion, cpv_principal, ti_familias, url")
VIEWS = [
    ("v_licitacion_pais",
     "SELECT CAST(l.id AS NVARCHAR(80)) AS id, 'ES' AS pais, l.titulo, l.organismo, l.nivel, l.comunidad, l.provincia, l.estado, l.tipo_contrato, "
     "l.procedimiento, l.fecha_publicacion, COALESCE(l.valor_estimado, l.presupuesto_sin_iva) AS importe_licitacion, l.cpv_principal, "
     "l.ti_familias, l.url FROM dbo.licitacion l "
     "UNION ALL SELECT CAST(i.id AS NVARCHAR(80)), 'IT', i.titulo, i.organismo, i.nivel, i.comunidad, i.provincia, i.estado, i.tipo_contrato, "
     "i.procedimiento, i.fecha_publicacion, i.valor_estimado, i.cpv_principal, i.ti_familias, i.url FROM dbo.it_licitacion i"),
    ("v_adjudicaciones_pais",
     "SELECT CAST(r.licitacion AS NVARCHAR(80)) AS licitacion, r.lote, r.resultado, r.fecha_adjudicacion, r.ganador, r.ganador_id, r.persona_fisica, "
     "r.importe_sin_iva, r.presupuesto_lote, r.baja_pct, r.num_ofertas, "
     "l.pais, l.titulo, l.organismo, l.nivel, l.comunidad, l.estado, l.tipo_contrato, l.fecha_publicacion, l.importe_licitacion, l.ti_familias, l.url "
     "FROM dbo.resultado r JOIN dbo.v_licitacion_pais l ON l.id = CAST(r.licitacion AS NVARCHAR(80)) AND l.pais = 'ES' "
     "UNION ALL SELECT CAST(r.licitacion AS NVARCHAR(80)), r.lote, r.resultado, r.fecha_adjudicacion, r.ganador, r.ganador_id, r.persona_fisica, "
     "r.importe_sin_iva, r.presupuesto_lote, r.baja_pct, NULL, "
     "l.pais, l.titulo, l.organismo, l.nivel, l.comunidad, l.estado, l.tipo_contrato, l.fecha_publicacion, l.importe_licitacion, l.ti_familias, l.url "
     "FROM dbo.it_resultado r JOIN dbo.v_licitacion_pais l ON l.id = r.licitacion AND l.pais = 'IT'"),
]
for v, t in (("v_tecnologias_ia_pais", "ia_tecnologia"), ("v_licitadores_ia_pais", "ia_licitador"), ("v_perfiles_ia_pais", "ia_perfil"),
             ("v_precios_ganador_ia_pais", "ia_precio_ganador")):
    VIEWS.append((v, f"SELECT t.*, l.pais AS pais_licitacion, l.titulo, l.organismo, l.nivel, l.comunidad, l.estado, l.tipo_contrato, "
                     f"l.fecha_publicacion, l.importe_licitacion, l.url FROM dbo.{t} t JOIN dbo.v_licitacion_pais l ON l.id = CAST(t.licitacion AS NVARCHAR(80))"))


def main(dbp):
    con = connect()
    cur = con.cursor()
    s = sqlite3.connect(dbp)
    for t in ("licitacion", "lote", "resultado", "criterio", "documento", "aviso"):
        q = s.execute(f"SELECT * FROM {t}")
        load(cur, "it_" + t, [d[0] for d in q.description], [list(r) for r in q.fetchall()])
        con.commit()
    for v, q in VIEWS:
        try:
            cur.execute(f"CREATE OR ALTER VIEW dbo.{v} AS {q}")
            con.commit()
            print(f"vista {v}: ok", flush=True)
        except Exception as e:  # noqa: BLE001  a view never stops the load (e.g. the Spanish tables are being reloaded)
            con.rollback()
            print(f"vista {v}: {str(e)[:300]}", flush=True)
    for row in cur.execute("SELECT pais, COUNT(*) FROM dbo.v_licitacion_pais GROUP BY pais").fetchall():
        print("v_licitacion_pais", row[0], f"{row[1]:,}", flush=True)
    print("carga de Italia en Azure terminada", flush=True)


if __name__ == "__main__":
    main(sys.argv[1])
