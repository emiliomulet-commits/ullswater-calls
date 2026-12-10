#!/usr/bin/env python3
"""Load the AI readings (tenders/eu/lecturas_hist) into the historical SQLite: eu_lectura (one row per tender) and
eu_producto (one row per product). Re-runnable: replaces both tables.

  python tools/eu_load_readings.py <eu_licitaciones.sqlite> <readings_dir> <lista_historico.json>
"""
import glob
import json
import sqlite3
import sys


def s(v):
    return None if v in (None, "", [], {}) else (v if isinstance(v, (str, int, float)) else json.dumps(v, ensure_ascii=False))


def main(db_path, rdir, lista):
    n2lic = {e["n"]: e["lic_id"] for e in json.load(open(lista))}
    db = sqlite3.connect(db_path)
    db.executescript("""DROP TABLE IF EXISTS eu_lectura; DROP TABLE IF EXISTS eu_producto;
      CREATE TABLE eu_lectura (lic_id TEXT PRIMARY KEY, version TEXT, clase_ti TEXT, familia_ti TEXT, frontera INTEGER, objeto TEXT,
        importe REAL, forma TEXT, meses REAL, programa TEXT, criterio TEXT, n_productos INTEGER, usd REAL, json TEXT);
      CREATE TABLE eu_producto (lic_id TEXT, fabricante TEXT, inferido INTEGER, producto TEXT, modelo TEXT, version TEXT, tipo TEXT,
        familia TEXT, cantidad TEXT, unidad TEXT, lote TEXT, specs TEXT, normas TEXT, cita TEXT);""")
    for f in glob.glob(f"{rdir}/*.json"):
        r = json.load(open(f))
        d = r.get("datos") or {}
        if "error" in d:
            continue
        lic = n2lic.get(r["n"], r["n"])
        a = d.get("alcance") or {}
        o, v, ad = d.get("objeto") or {}, d.get("valor") or {}, d.get("adjudicacion") or {}
        prods = [p for p in (d.get("productos") or []) if isinstance(p, dict)]
        imp = v.get("importe")
        db.execute("INSERT OR REPLACE INTO eu_lectura VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
            lic, r.get("version_metodo"), str(a.get("clase_ti") or "").split(":")[0] or None, s(a.get("familia_ti") or o.get("familia")),
            int(bool(a.get("frontera"))), s(o.get("es")), imp if isinstance(imp, (int, float)) else None, s(v.get("forma")),
            v.get("meses") if isinstance(v.get("meses"), (int, float)) else None, s((d.get("contexto") or {}).get("programa")),
            s(ad.get("criterio")), len(prods), r["uso"].get("usd"), json.dumps(d, ensure_ascii=False)))
        for p in prods:
            db.execute("INSERT INTO eu_producto VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)", (
                lic, s(p.get("fabricante")), int(bool(p.get("inferido"))), s(p.get("producto")), s(p.get("modelo")), s(p.get("version")),
                s(p.get("tipo")), s(p.get("familia")), s(p.get("cantidad")), s(p.get("unidad")), s(p.get("lote")), s(p.get("specs")),
                s(p.get("normas")), s(p.get("c"))))
    db.commit()
    print(db.execute("SELECT COUNT(*), SUM(n_productos), ROUND(SUM(usd),3) FROM eu_lectura").fetchone())
    print(db.execute("SELECT fabricante, COUNT(*) FROM eu_producto WHERE fabricante IS NOT NULL GROUP BY 1 ORDER BY 2 DESC LIMIT 15").fetchall())


if __name__ == "__main__":
    main(*sys.argv[1:4])
