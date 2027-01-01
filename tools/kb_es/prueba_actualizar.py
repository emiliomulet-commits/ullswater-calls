"""Comprueba actualizar.py: base antigua + actualización = base construida de cero.  prueba_actualizar.py <carpeta con t-*.json.gz> <tmp>"""
import glob
import gzip
import json
import os
import random
import shutil
import sqlite3
import sys

import actualizar
import build_kb
import todo_merge

COLS = ", ".join(c for c in actualizar.COL if c != "anio")


def construye(datos, d):
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(d + "/m")
    open(d + "/m/t-x-202612.json.gz", "wb").write(gzip.compress(json.dumps(datos).encode()))
    todo_merge.main(d + "/m", d + "/t.sqlite")
    build_kb.build(build_kb.Local(d + "/t.sqlite"), d + "/o")
    return d + "/o/kb_es.sqlite"


def main(src, tmp):
    random.seed(1)
    todo = {}
    for f in sorted(glob.glob(src + "/t-*.json.gz")):
        for k, v in json.loads(gzip.decompress(open(f, "rb").read())).items():
            if v[0] >= todo.get(k, ("",))[0]:
                todo[k] = v
    corte = sorted(v[0] for v in todo.values())[len(todo) // 2]
    vieja = {}
    for k, v in todo.items():
        if v[0] <= corte:
            vieja[k] = v
        elif random.random() < 0.6:  # ya estaba: con otro título, otro estado y a veces otro ganador o sin resultados
            l, r = list(v[1]), [list(x) for x in v[2]]
            if random.random() < 0.3:
                l[1] = "Título anterior zzviejo " + str(l[1])
            l[7] = "PUB"
            r = [] if random.random() < 0.6 else [x[:5] + ["Empresa Zzanterior SL", "B00000000"] + x[7:] for x in r]
            vieja[k] = [corte, l, r]
    a = construye(vieja, tmp + "/a")
    b = construye(todo, tmp + "/b")
    da, db = sqlite3.connect(a), sqlite3.connect(b)
    # lectura de la IA en una licitación que cambia: no se puede perder
    ia = next(k for k, v in todo.items() if v[0] > corte and k in vieja and str(vieja[k][1][1]).startswith("Título anterior"))
    n, t, o = da.execute("SELECT n, titulo, organismo FROM kb_lic WHERE id = ?", (ia,)).fetchone()
    da.execute("INSERT INTO kb_fts (kb_fts, rowid, texto) VALUES ('delete', ?, ?)", (n, f"{t} {o}"))
    da.execute("UPDATE kb_lic SET resumen = 'resumen xxinteligente' WHERE n = ?", (n,))
    da.execute("INSERT INTO kb_ia (lic, tecnologias) VALUES (?, 'tecnologia xxtec')", (ia,))
    da.execute("INSERT INTO kb_fts (rowid, texto) VALUES (?, ?)", (n, f"{t} {o} resumen xxinteligente tecnologia xxtec"))
    da.commit()
    sql = tmp + "/inc.sql"
    actualizar.main(src, corte, sql)
    for vez in (1, 2):
        da.executescript(open(sql, encoding="utf-8").read())
        for nombre, q in {"licitaciones": f"SELECT {COLS} FROM kb_lic ORDER BY id",
                          "adjudicaciones": "SELECT * FROM kb_adj ORDER BY lic, lote, ganador, importe, fecha, resultado, ofertas, baja, presupuesto, nif",
                          "empresas": "SELECT nombre_n, lotes, round(importe, 1), anio_min, anio_max, pyme FROM kb_emp WHERE lotes > 0 ORDER BY nombre_n"}.items():
            x, y = da.execute(q).fetchall(), db.execute(q).fetchall()
            dif = [(p, r) for p, r in zip(x, y) if p != r]
            assert len(x) == len(y) and not dif, f"vez {vez} {nombre}: {len(x)} y {len(y)}, {len(dif)} distintas, p. ej. {dif[:2]}"
        for q in ("zzviejo", "ayuntamiento obras", "software", "suministro hospital", "limpieza colegios"):
            x, y = ({r[0] for r in d.execute("SELECT l.id FROM kb_fts f JOIN kb_lic l ON l.n = f.rowid WHERE kb_fts MATCH ?", (q,))} for d in (da, db))
            assert x == y, f"vez {vez} búsqueda «{q}»: {len(x)} y {len(y)}"
        assert da.execute("SELECT l.id FROM kb_fts f JOIN kb_lic l ON l.n = f.rowid WHERE kb_fts MATCH 'xxinteligente xxtec'").fetchall() == [(ia,)], "se ha perdido la lectura de la IA"
        for t in ("kb_fts", "kb_emp_fts"):
            da.execute(f"INSERT INTO {t} ({t}) VALUES ('integrity-check')")
        emp = lambda d: {r[0] for r in d.execute("SELECT e.nombre_n FROM kb_emp_fts f JOIN kb_emp e ON e.n = f.rowid WHERE kb_emp_fts MATCH 'servicios' AND e.lotes > 0")}
        assert emp(da) == emp(db), "directorio de empresas"
        assert not da.execute("SELECT name FROM sqlite_master WHERE name LIKE 'inc_%'").fetchall()
    print("Actualización correcta:", dict(da.execute("SELECT k, v FROM kb_meta WHERE k IN ('licitaciones','lotes_con_resultado','hasta')")))


if __name__ == "__main__":
    main(*sys.argv[1:3])
