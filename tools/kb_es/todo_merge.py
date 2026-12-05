#!/usr/bin/env python3
"""Junta los meses de todo_month.py (todos los sectores) en un sqlite con las tablas licitacion y resultado, con el último
estado de cada licitación. Se hace en disco (sqlite), no en memoria, porque son más de un millón de licitaciones.

  todo_merge.py <carpeta con t-*.json.gz> <salida.sqlite>
"""
import gzip
import json
import os
import sqlite3
import sys
from pathlib import Path

from todo_month import LIC, RES


def main(src, out):
    if os.path.exists(out):
        os.remove(out)
    db = sqlite3.connect(out)
    db.execute("PRAGMA journal_mode = OFF")
    db.execute("PRAGMA synchronous = OFF")
    db.execute("CREATE TABLE raw (id TEXT PRIMARY KEY, upd TEXT, j TEXT)")
    files = sorted(Path(src).rglob("t-*.json.gz"))
    for f in files:
        d = json.loads(gzip.decompress(f.read_bytes()))
        db.executemany("INSERT INTO raw VALUES (?, ?, ?) ON CONFLICT(id) DO UPDATE SET upd = excluded.upd, j = excluded.j WHERE excluded.upd >= raw.upd",
                       ((k, v[0], json.dumps(v[1:], ensure_ascii=False)) for k, v in d.items()))
        db.commit()
        print(f.name, len(d), flush=True)
    db.execute(f"CREATE TABLE licitacion ({', '.join(f'[{c}]' for c in LIC)})")
    db.execute(f"CREATE TABLE resultado ({', '.join(f'[{c}]' for c in RES)})")
    nl = nr = 0
    lb, rb = [], []
    for (j,) in db.execute("SELECT j FROM raw"):
        lic, res = json.loads(j)
        lb.append(lic)
        rb += res
        if len(lb) >= 20000:
            db.executemany(f"INSERT INTO licitacion VALUES ({','.join('?' * len(LIC))})", lb)
            db.executemany(f"INSERT INTO resultado VALUES ({','.join('?' * len(RES))})", rb)
            nl += len(lb); nr += len(rb); lb, rb = [], []
    db.executemany(f"INSERT INTO licitacion VALUES ({','.join('?' * len(LIC))})", lb)
    db.executemany(f"INSERT INTO resultado VALUES ({','.join('?' * len(RES))})", rb)
    nl += len(lb); nr += len(rb)
    db.execute("DROP TABLE raw")
    db.commit()
    db.execute("VACUUM")
    db.close()
    print(json.dumps({"meses": len(files), "licitaciones": nl, "resultados": nr, "mb": os.path.getsize(out) // 1_000_000}))


if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    main(sys.argv[1], sys.argv[2])
