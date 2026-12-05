#!/usr/bin/env python3
"""Un mes de la Plataforma de Contratación (PLACSP), TODOS los sectores, para la base del chat en español. Sin IA.

Usa el mismo lector que el panel BI (tenders/bi/build_db_2026.py de la rama del hilo BI) pero sin el filtro TI, y guarda
solo lo que necesita el chat (licitación y adjudicaciones por lote), sin documentos, criterios ni avisos.

  todo_month.py <ruta a tenders/bi/build_db_2026.py> <feed> <YYYYMM> <salida.json.gz>

Salida: {id: [actualizado, licitacion, [resultados]]} con el último estado de cada licitación publicada en BI_YEARS.
"""
import gzip
import json
import os
import sys
import tempfile
import time
import types
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

os.environ.setdefault("BI_YEARS", "2019-2026")
os.environ.setdefault("BI_LIGHT", "1")

LIC = ["id", "titulo", "organismo", "nivel", "comunidad", "provincia", "municipio", "estado", "tipo_contrato", "procedimiento",
       "cpv_principal", "ti_familias", "valor_estimado", "presupuesto_sin_iva", "fondos_ue", "num_lotes", "url", "fecha_publicacion",
       "fecha_limite"]
RES = ["licitacion", "lote", "resultado", "fecha_adjudicacion", "fecha_formalizacion", "ganador", "ganador_nif", "ganador_pyme",
       "importe_sin_iva", "presupuesto_lote", "baja_pct", "num_ofertas"]


def load_bi(path):
    """The BI module with the IT filter taken out (everything else unchanged)."""
    path = Path(path).resolve()
    src = path.read_text(encoding="utf-8")
    cut = "    if s < 1:\n        return eid, upd, None\n"
    if cut not in src:
        raise SystemExit("build_db_2026.py changed: IT filter not found")
    mod = types.ModuleType("bdb_todo")
    mod.__file__ = str(path)
    exec(compile(src.replace(cut, ""), str(path), "exec"), mod.__dict__)
    return mod


def main(bi, feed, ym, out):
    B = load_bi(bi)
    F = B.F
    url = F.FEEDS[feed].replace(".atom", f"_{ym}.zip")
    best, t0, size, n, bad = {}, time.time(), 0, 0, 0
    for attempt in range(3):
        try:
            best, n, bad = {}, 0, 0
            with tempfile.TemporaryFile() as tmp:
                req = urllib.request.Request(url, headers={"User-Agent": F.UA})
                with urllib.request.urlopen(req, timeout=1500) as r:
                    while True:
                        chunk = r.read(1 << 20)
                        if not chunk:
                            break
                        tmp.write(chunk)
                size = tmp.tell()
                tmp.seek(0)
                if not zipfile.is_zipfile(tmp):
                    tmp.seek(0)
                    raise ValueError(f"not a zip: {tmp.read(200)!r}")
                tmp.seek(0)
                zf = zipfile.ZipFile(tmp)
                for m in (m for m in zf.namelist() if m.endswith(".atom")):
                    for el in ET.fromstring(zf.read(m)):
                        if F.local(el.tag) != "entry":
                            continue
                        n += 1
                        try:
                            eid, upd, rec = B.record(el)
                        except Exception as e:  # noqa: BLE001  one odd entry must not stop the month
                            bad += 1
                            if bad <= 3:
                                print(f"  entry error: {e!r}", file=sys.stderr)
                            continue
                        if not rec:
                            continue
                        pid = rec["licitacion"]["id"]
                        if upd >= best.get(pid, ("",))[0]:
                            best[pid] = (upd, [rec["licitacion"].get(c) for c in LIC], [[x.get(c) for c in RES] for x in rec["resultado"]])
            break
        except Exception as e:  # noqa: BLE001
            print(f"  {feed} {ym} attempt {attempt + 1}: {e!r}", file=sys.stderr)
            if attempt == 2:
                raise
            time.sleep(120)
    print(f"{feed} {ym}: {size / 1e6:.0f} MB, {n:,} entries, {len(best):,} tenders, {bad} errors, {time.time() - t0:.0f}s")
    Path(out).write_bytes(gzip.compress(json.dumps({k: list(v) for k, v in best.items()}, ensure_ascii=False).encode()))


if __name__ == "__main__":
    main(*sys.argv[1:5])
