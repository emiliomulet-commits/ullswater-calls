#!/usr/bin/env python3
"""Export the Castilla y León subset of the historic IT tenders database (2019-2025, artifact licitaciones-ti-hist of bi-hist.yml)
plus the 2026 database, for the competitor BI report. Also a slim national table of awards (winner, buyer, amount, offers).

  python tools/cyl_bi/export_cyl.py <hist_dir> <sqlite_2026> <out_dir>
"""
import csv, gzip, sqlite3, sys
from pathlib import Path

hist_dir, db26, out = Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])
out.mkdir(parents=True, exist_ok=True)
dbs = sorted(hist_dir.rglob("*.sqlite")) + [Path(db26)]
print("dbs:", dbs)

def dump(con, q, path, args=()):
    cur = con.execute(q, args)
    cols = [d[0] for d in cur.description]
    with gzip.open(path, "wt", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(cols); n = 0
        for r in cur:
            w.writerow(r); n += 1
    print(path, n)

for db in dbs:
    tag = "2026" if db == Path(db26) else "hist"
    c = sqlite3.connect(db)
    tabs = [r[0] for r in c.execute("select name from sqlite_master where type='table'")]
    print(db, tabs)
    c.execute("create temp table cyl as select id from licitacion where comunidad = 'Castilla y León'")
    print("cyl tenders", c.execute("select count(*) from cyl").fetchone())
    dump(c, "select * from licitacion where id in (select id from cyl)", out / f"cyl_licitacion_{tag}.csv.gz")
    for t in ("resultado", "lote", "criterio"):
        if t in tabs:
            dump(c, f"select * from {t} where licitacion in (select id from cyl)", out / f"cyl_{t}_{tag}.csv.gz")
    dump(c, "select r.licitacion, r.lote, r.resultado, r.fecha_adjudicacion, r.num_ofertas, r.ganador, r.ganador_nif, r.ganador_pyme, "
            "r.importe_sin_iva, r.presupuesto_lote, r.baja_pct, substr(l.fecha_publicacion,1,4) anio, l.organismo, l.nivel, l.comunidad, "
            "l.provincia, l.cpv_principal, l.ti_familias, l.procedimiento from resultado r join licitacion l on l.id = r.licitacion "
            "where r.ganador is not null and r.ganador <> ''", out / f"es_adjudicaciones_{tag}.csv.gz")
