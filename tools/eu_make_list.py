#!/usr/bin/env python3
"""List of the historical tenders to read with AI (phases 4-5), in the format tools/eu_read.py expects.

  python tools/eu_make_list.py <eu_licitaciones.sqlite> <ft_dir> <out.json>

Takes eu_licitacion.para_lectura_ia = 1 (built by tools/eu_build_db.py), newest first, so a spend cap or a stop keeps the
most recent tenders. Documents: the non-obsolete files listed by the Funding & Tenders portal.
"""
import glob
import json
import re
import sqlite3
import sys


def first(v):
    if isinstance(v, list):
        return first(v[0]) if v else None
    return v


def main(db_path, ft_dir, out):
    ft = {}
    for f in sorted(glob.glob(f"{ft_dir}/*.json")):
        for r in json.load(open(f)):
            m = r["metadata"]
            cid = first(m.get("cftId"))
            if cid not in ft:
                ft[cid] = {"ident": first(m.get("identifier")) or "", "desc": re.sub(r"<[^>]+>", " ", first(m.get("description")) or "")[:3000]}
    db = sqlite3.connect(db_path)
    docs = {}
    for cid, f, tipo, tit, lang, obs in db.execute("SELECT ft_id, fichero, tipo, titulo, idioma, obsoleto FROM eu_documento"):
        if f:
            docs.setdefault(cid, []).append({"f": f, "tipo": tipo, "titulo": tit, "obsoleto": bool(obs)})
    rows = db.execute("SELECT lic_id, ft_id, titulo, comprador, fecha, cpv, ted_pubs, url, valor, sistema_contratacion FROM eu_licitacion "
                      "WHERE para_lectura_ia = 1 ORDER BY fecha DESC").fetchall()
    lst = []
    for lic, cid, tit, comp, fecha, cpv, pubs, url, valor, sist in rows:
        ident = ft.get(cid, {}).get("ident", "")
        ft_id = ident if re.fullmatch(r"[0-9a-f-]{36}-CN", ident) else cid  # new portal: docs under the notice uuid; eTendering: cftId
        d = [x for x in docs.get(cid, []) if not x["obsoleto"]]
        if not d:
            continue
        lst.append({"n": re.sub(r"[^A-Za-z0-9_-]", "_", lic)[:60], "lic_id": lic, "ft_id": ft_id, "titulo": tit, "comprador": comp or "Comisión Europea u otra institución/agencia (portal F&T)",
                    "fecha": fecha, "cpv": cpv, "ted": [p for p in (pubs or "").split(",") if p], "url": url, "valor_ted": valor,
                    "sistema_contratacion_ft": sist, "descripcion_ft": ft.get(cid, {}).get("desc"), "docs": d})
    json.dump(lst, open(out, "w"), ensure_ascii=False)
    print(len(lst), "licitaciones,", sum(len(e["docs"]) for e in lst), "documentos")


if __name__ == "__main__":
    main(*sys.argv[1:4])
