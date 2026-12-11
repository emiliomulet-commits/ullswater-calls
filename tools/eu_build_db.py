#!/usr/bin/env python3
"""Phase 2 of the plan: the 2016-2026 history of EU IT tenders WITHOUT AI, in SQLite (same tables as Azure, eu_*).

  python tools/eu_build_db.py <ted_raw_dir> <ft_dir> <out.sqlite>

Sources: TED search API v3 harvest (one JSON per half-year) and the Funding & Tenders portal search harvest (one JSON per
month). Guide 1: identifiers and structured data; Guide 2: buyer category by name (tools/eu_buyers.py) and IT filter by CPV.
"""
import glob
import json
import re
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import eu_buyers as B  # noqa: E402

IT = re.compile(r"^(72|48|302|32|5031|5032|5033|642|7931|7221|30230000|3812|3123|35125000|35720000)")
# gestion_indirecta_ue (CFCU, NAO… of third countries spending EU funds) added to the scope by Emilio on 11-12-2026
IN_SCOPE = {"institucion_ue", "agencia_ue", "banco_ue", "ayuda_exterior_ue", "europeo_no_ue", "otan", "gestion_indirecta_ue"}
CALL = {"cn-standard", "cn-social", "cn-desg", "pin-cfc-standard", "pin-cfc-social", "subco", "qu-sy"}

SCHEMA = """
CREATE TABLE eu_organismo (nombre_ted TEXT PRIMARY KEY, organismo TEXT, organo TEXT, categoria TEXT, pais TEXT,
  en_alcance INTEGER, avisos_ti INTEGER);
CREATE TABLE eu_aviso (ted_pub TEXT PRIMARY KEY, tipo TEXT, fecha TEXT, anio INTEGER, comprador TEXT, categoria TEXT,
  pais TEXT, procedimiento_id TEXT, referencia_interna TEXT, titulo TEXT, cpv TEXT, cpv_todos TEXT, ti_cpv INTEGER,
  procedimiento TEXT, marco_por_lote TEXT, valor REAL, valor_lotes REAL, valor_adjudicado REAL, moneda TEXT,
  ofertas TEXT, ganadores TEXT, paises_ganadores TEXT, pyme_ganadores TEXT, fecha_contrato TEXT, plazo TEXT,
  duracion_lote TEXT, ft_id TEXT, json TEXT);
CREATE TABLE eu_licitacion (lic_id TEXT PRIMARY KEY, origen TEXT, anio INTEGER, fecha TEXT, titulo TEXT, comprador TEXT,
  categoria TEXT, cpv TEXT, ti_cpv INTEGER, valor REAL, ft_id TEXT, ted_pubs TEXT, procedimiento_ft TEXT,
  sistema_contratacion TEXT, referencia TEXT, plazo TEXT, n_documentos INTEGER, url TEXT, para_lectura_ia INTEGER);
CREATE TABLE eu_documento (ft_id TEXT, fichero TEXT, tipo TEXT, titulo TEXT, idioma TEXT, obsoleto INTEGER);
"""


def first(v):
    if isinstance(v, list):
        return first(v[0]) if v else None
    if isinstance(v, dict):
        for k in ("eng", "en", "ENG"):
            if k in v:
                return first(v[k])
        return first(list(v.values())[0]) if v else None
    return v


def nums(v):
    out = []

    def walk(x):
        if isinstance(x, list):
            for y in x:
                walk(y)
        elif isinstance(x, dict):
            for y in x.values():
                walk(y)
        else:
            try:
                out.append(float(x))
            except (TypeError, ValueError):
                pass
    walk(v)
    return out


def flat(v):
    out = []

    def walk(x):
        if isinstance(x, list):
            for y in x:
                walk(y)
        elif isinstance(x, dict):
            for y in x.values():
                walk(y)
        elif x not in (None, ""):
            out.append(str(x))
    walk(v)
    return out


def main(ted_dir, ft_dir, out):
    Path(out).unlink(missing_ok=True)
    db = sqlite3.connect(out)
    db.executescript(SCHEMA)
    # TED notices
    org, avisos, seen = {}, [], set()
    for f in sorted(glob.glob(f"{ted_dir}/*.json")):
        for r in json.load(open(f)):
            if r["publication-number"] in seen:  # the indirect-management harvest overlaps the main one
                continue
            seen.add(r["publication-number"])
            b = (first(r.get("buyer-name")) or "").strip()
            cat = B.category(b)
            o = org.setdefault(b, {"organismo": B.canonical(b), "organo": B.organ(b), "categoria": cat,
                                   "pais": first(r.get("buyer-country")), "n": 0})
            o["n"] += 1
            cpvs = flat(r.get("classification-cpv"))
            fturl = re.search(r"tender-details/(?:docs/)?(?:etender/)?([0-9a-f-]{36}(?:-[A-Z]+)?|\d{3,6})", json.dumps(r.get("document-url-lot") or ""))
            avisos.append((
                r["publication-number"], r.get("notice-type"), first(r.get("publication-date")), int(r["publication-number"][-4:]),
                b, cat, first(r.get("buyer-country")), first(r.get("procedure-identifier")), first(r.get("internal-identifier-proc")),
                first(r.get("notice-title")) or first(r.get("title-proc")), cpvs[0] if cpvs else None, ",".join(sorted(set(cpvs))),
                int(any(IT.match(c) for c in cpvs)), first(r.get("procedure-type")), ",".join(flat(r.get("framework-agreement-lot"))),
                max(nums(r.get("total-value")) or [0]) or None, sum(nums(r.get("estimated-value-lot"))) or None,
                max(nums(r.get("result-value-notice")) or [0]) or None, first(r.get("total-value-cur")) or first(r.get("tender-value-cur")),
                ",".join(flat(r.get("received-submissions-type-val"))), " | ".join(flat(r.get("winner-name"))),
                ",".join(flat(r.get("winner-country"))), ",".join(flat(r.get("winner-size"))), first(r.get("contract-conclusion-date")),
                first(r.get("deadline-receipt-tender-date-lot")) or first(r.get("deadline")),
                ",".join(flat(r.get("duration-period-value-lot"))[:3]), fturl.group(1) if fturl else None, json.dumps(r, ensure_ascii=False)))
    db.executemany("INSERT INTO eu_aviso VALUES (" + ",".join("?" * 28) + ")", avisos)
    db.executemany("INSERT INTO eu_organismo VALUES (?,?,?,?,?,?,?)",
                   [(k, v["organismo"], v["organo"], v["categoria"], v["pais"], int(v["categoria"] in IN_SCOPE), v["n"]) for k, v in org.items()])
    # F&T tenders (one row per cftId, English record)
    ft, docs = {}, []
    for f in sorted(glob.glob(f"{ft_dir}/*.json")):
        for r in json.load(open(f)):
            m = r["metadata"]
            cid = first(m.get("cftId"))
            if cid in ft:
                continue
            pubs = []
            try:
                for x in json.loads(first(m.get("cftContractNoticeLink")) or "[]") or []:
                    mm = re.match(r"(\d{4})/S \d+-0*(\d+)", x.get("publicationReference", ""))
                    if mm:
                        pubs.append(f"{mm.group(2)}-{mm.group(1)}")
            except (ValueError, AttributeError, TypeError):
                pass
            try:
                dl = (json.loads(first(m.get("cftDocuments")) or "{}") or {}).get("cftDocuments", []) or []
            except (ValueError, AttributeError):
                dl = []
            for d in dl:
                ref = (d.get("hermesDocumentReferences") or [{}])[-1]
                docs.append((cid, ref.get("documentFileName"), d.get("documentType"), d.get("documentTitle"), d.get("languageCode"), int(bool(d.get("obsolete")))))
            ft[cid] = {"cid": cid, "fecha": (first(m.get("es_SortDate")) or "")[:10], "titulo": first(m.get("title")), "cpv": first(m.get("mainCpv")),
                       "pubs": pubs, "proc": first(m.get("procedureType")), "sys": first(m.get("cftContractingSystems")),
                       "ref": first(m.get("callIdentifier")), "plazo": (first(m.get("deadlineDate")) or "")[:10], "n_docs": len(dl),
                       "url": first(m.get("url")), "ident": first(m.get("identifier"))}
    db.executemany("INSERT INTO eu_documento VALUES (?,?,?,?,?,?)", docs)
    # tenders: one per procedure. eForms: procedure id; legacy: each call notice; F&T-only: each F&T tender
    lic = {}
    pub2ft = {p: c for c, v in ft.items() for p in v["pubs"]}
    ident2cid = {v["ident"]: c for c, v in ft.items() if v["ident"]}
    ident2cid.update({(v["ident"] or "").replace("-CN", ""): c for c, v in ft.items() if v["ident"]})
    rows = db.execute("SELECT ted_pub, tipo, fecha, anio, titulo, comprador, categoria, cpv, ti_cpv, valor, valor_lotes, procedimiento_id, "
                      "referencia_interna, plazo, ft_id FROM eu_aviso").fetchall()
    for pub, tipo, fecha, anio, titulo, comp, cat, cpv, ti, val, vlot, pid, ref, plazo, ftid in rows:
        if tipo not in CALL:
            continue
        key = pid or pub
        cid = pub2ft.get(pub) or (ftid if ftid in ft else None) or (ident2cid.get(ftid) if ftid else None)
        L = lic.setdefault(key, {"origen": "TED" + ("+F&T" if cid else ""), "anio": anio, "fecha": fecha, "titulo": titulo, "comprador": comp,
                                 "categoria": cat, "cpv": cpv, "ti": ti, "valor": None, "ft": cid, "pubs": [], "ref": ref, "plazo": plazo})
        L["pubs"].append(pub)
        L["valor"] = max(x for x in (L["valor"] or 0, val or 0, vlot or 0)) or None
        L["ft"] = L["ft"] or cid
    in_ted = {L["ft"] for L in lic.values() if L["ft"]}
    for cid, v in ft.items():
        if cid in in_ted:
            continue
        lic[f"FT-{cid}"] = {"origen": "F&T", "anio": int(v["fecha"][:4] or 0), "fecha": v["fecha"], "titulo": v["titulo"], "comprador": None,
                            "categoria": "institucion_o_agencia_ue", "cpv": v["cpv"], "ti": int(bool(v["cpv"] and IT.match(v["cpv"]))),
                            "valor": None, "ft": cid, "pubs": v["pubs"], "ref": v["ref"], "plazo": v["plazo"]}
    out_rows = []
    for k, L in lic.items():
        f = ft.get(L["ft"]) or {}
        in_scope = L["categoria"] in IN_SCOPE or L["categoria"] == "institucion_o_agencia_ue"
        # candidate for AI reading: in scope, IT by CPV (or no CPV: the cheap stage-1 classification decides), with documents,
        # and value over 200,000 EUR or unknown
        cand = int(in_scope and (L["ti"] or not L["cpv"]) and bool(f.get("n_docs")) and (L["valor"] is None or L["valor"] > 200000))
        out_rows.append((k, L["origen"], L["anio"], L["fecha"], L["titulo"], L["comprador"], L["categoria"], L["cpv"], L["ti"], L["valor"],
                         L["ft"], ",".join(L["pubs"]), f.get("proc"), f.get("sys"), L["ref"] or f.get("ref"), L["plazo"] or f.get("plazo"),
                         f.get("n_docs"), f.get("url"), cand))
    db.executemany("INSERT INTO eu_licitacion VALUES (" + ",".join("?" * 19) + ")", out_rows)
    db.commit()
    for q in ("SELECT categoria, COUNT(*) FROM eu_licitacion GROUP BY 1 ORDER BY 2 DESC",
              "SELECT origen, COUNT(*), SUM(ti_cpv), SUM(para_lectura_ia) FROM eu_licitacion GROUP BY 1",
              "SELECT anio, COUNT(*), SUM(para_lectura_ia) FROM eu_licitacion WHERE ti_cpv=1 OR cpv IS NULL GROUP BY 1 ORDER BY 1"):
        print(q[:60], db.execute(q).fetchall())


if __name__ == "__main__":
    main(*sys.argv[1:4])
