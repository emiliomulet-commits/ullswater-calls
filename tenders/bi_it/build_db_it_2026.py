#!/usr/bin/env python3
"""Database of Italian IT public tenders (gare TI) of 2026, from ANAC Pubblicità Legale (PVL). No AI here: only what the
official notices carry. Same table names and, where the data exists, the same column names as the Spanish database
(tenders/bi/build_db_2026.py on the BI branch), plus «pais» = IT, so both load side by side into Azure SQL.

Source (public, no key, reachable from the cloud):
  GET https://pubblicitalegale.anticorruzione.it/api/v0/avvisi?dataPubblicazioneStart=DD/MM/YYYY&dataPubblicazioneEnd=…
      &codiceScheda=<template>&page=N&size=1000
  templates 4, 2, 5a, 5b = calls for tender (bandi, prior notices used as call, market consultations)
  template 7            = results (esiti): CIG, CPV, estimated value, winning offer, winners (aggiudicatari) and their tax codes,
                          and direct awards above threshold (aggiudicatari_ad, valore_affidamento)

  python tenders/bi_it/build_db_it_2026.py fetch <cache dir> [YYYYMM …]   one JSON.gz per template group and month (resumable)
  python tenders/bi_it/build_db_it_2026.py build <cache dir> <out dir>      licitaciones_ti_it_2026.sqlite, .xlsx, csv/, resumen.json

Tables: licitacion (one row per procedure, id «it-<idAvviso>» of the call, or of the result when the call is not in 2026),
lote (one per CIG), resultado (one per CIG awarded), aviso (every notice of the procedure).
A tender is IT when the Spanish selector rules (tenders/ti/ti_rules.py, CPV first) or the Italian title words of fetch_italy.py say so.
Winners who are natural persons (Italian personal tax code, 16 characters) are never stored by name: «Persona fisica» + hash.
Not in PVL (to add later from ANAC open data / BDNCP by CIG): number of offers, lowest/highest offer, award criteria weights.
"""
import gzip
import hashlib
import json
import re
import sqlite3
import sys
import time
import urllib.parse
from collections import Counter, defaultdict
from datetime import date, timedelta
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "ti"))
import fetch_italy as FI  # noqa: E402  (API access, notice parsing, levels, regions, CPV label map, IT rule)
import ti_rules  # noqa: E402

YEAR = 2026
GROUPS = {"bandi": "4,2,5a,5b", "esiti": "7"}
PERSON = re.compile(r"^[A-Z]{6}\d{2}[A-Z]\d{2}[A-Z]\d{3}[A-Z]$")
LEVEL = {"nacional": "Estatal", "autonomico": "Regional y sanidad", "diputacion": "Provincias y ciudades metropolitanas",
         "comarca": "Uniones de municipios y centrales de compra", "ayuntamiento": "Municipios", "otros": "Otros organismos"}
NATURE = {"works": "Obras", "services": "Servicios", "supplies": "Suministros"}


def months(args):
    if args:
        return args
    today = date.today()
    return [f"{YEAR}{m:02d}" for m in range(1, 13) if date(YEAR, m, 1) <= today]


def fetch(cache, yms):
    cache = Path(cache)
    cache.mkdir(parents=True, exist_ok=True)
    today = date.today()
    for ym in months(yms):
        y, m = int(ym[:4]), int(ym[4:])
        start = date(y, m, 1)
        end = min((date(y + (m == 12), m % 12 + 1, 1) - timedelta(days=1)), today)
        for g, tpl in GROUPS.items():
            f = cache / f"{g}_{ym}.json.gz"
            if f.exists() and end < today - timedelta(days=3):
                continue  # closed month already read
            rows, d0 = [], start
            while d0 <= end:  # one week at a time keeps every request small
                d1 = min(d0 + timedelta(days=6), end)
                page = 0
                while True:
                    q = urllib.parse.urlencode({"dataPubblicazioneStart": d0.strftime("%d/%m/%Y"), "dataPubblicazioneEnd": d1.strftime("%d/%m/%Y"),
                                                "codiceScheda": tpl, "page": page, "size": 1000})
                    d = FI.get(f"{FI.API}?{q}")
                    rows += d.get("content") or []
                    page += 1
                    if page >= (d.get("totalPages") or 0):
                        break
                    time.sleep(0.5)
                d0 = d1 + timedelta(days=1)
            f.write_bytes(gzip.compress(json.dumps(rows, ensure_ascii=False).encode()))
            print(f"{g} {ym}: {len(rows):,} notices", flush=True)


def items(x):
    _, f, lots = FI.parts(x)
    return f, lots


def is_ti(r):
    s, cats = ti_rules.signal(r["title"], r["cpv"])
    return s >= 1 or bool(FI.TI_TITLE.search(r["title"])), s, cats


def winner(soggetti):
    names, ids, pf = [], [], 0
    for s in soggetti or []:
        cf = re.sub(r"[^0-9A-Z]", "", (s.get("codice_fiscale") or "").upper())
        if cf.startswith("IT") and len(cf) == 13:
            cf = cf[2:]
        if PERSON.match(cf):
            pf = 1
            names.append("Persona fisica")
            ids.append("pf-" + hashlib.sha256(("IT" + cf).encode()).hexdigest()[:12])
        else:
            names.append(re.sub(r"\s+", " ", s.get("denominazione") or "").strip()[:200])
            ids.append(cf or ("n-" + FI.norm(s.get("denominazione") or "")[:60]))
    return {"ganador": " + ".join(names)[:400], "ganador_nif": ids[0] if ids and not ids[0].startswith(("pf-", "n-")) else "",
            "ganador_id": ids[0] if len(ids) == 1 else ("rti-" + hashlib.sha256("|".join(sorted(ids)).encode()).hexdigest()[:12] if ids else ""),
            "persona_fisica": pf, "num_aggiudicatari": len(ids), "miembros_ids": ",".join(ids)}


def latest(rows):
    """Corrections (tipo «rettifica») replace the earlier notice of the same procedure."""
    by = {}
    for x in sorted(rows, key=lambda x: x.get("dataPubblicazione") or ""):
        by[x.get("idAppalto") or x["idAvviso"]] = x
    return by


def build(cache, out):
    cache, out = Path(cache), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    cpvmap = json.loads(FI.SEED_CPV.read_text(encoding="utf-8"))
    extra = cache / "cpv_it_extra.json"
    if extra.exists():
        cpvmap.update(json.loads(extra.read_text(encoding="utf-8")))
    load = lambda g: [x for f in sorted(cache.glob(f"{g}_*.json.gz")) for x in json.loads(gzip.decompress(f.read_bytes()))]  # noqa: E731
    bandi_all, esiti_all = load("bandi"), load("esiti")
    print(f"read: {len(bandi_all):,} calls, {len(esiti_all):,} results", flush=True)
    recs = [FI.rec(x, cpvmap) for x in bandi_all + esiti_all]
    FI.resolve_cpv(recs, cpvmap)
    extra.write_text(json.dumps(cpvmap, ensure_ascii=False), encoding="utf-8")

    tables = {k: [] for k in ("licitacion", "lote", "resultado", "criterio", "documento", "aviso")}
    notices = defaultdict(list)
    for x in bandi_all + esiti_all:
        notices[x.get("idAppalto") or x["idAvviso"]].append(x)
    bandi, esiti = latest(bandi_all), latest(esiti_all)
    cig_owner = {}

    def add_tender(app, x, origen):
        r = FI.rec(x, cpvmap)
        ti, s, cats = is_ti(r)
        if not ti:
            return None
        f, lots = items(x)
        lid = "it-" + x["idAvviso"]
        today = date.today().isoformat()
        estado = ("Resultado publicado" if app in esiti else "En plazo" if (r["deadline"] or "") >= today
                  else "Plazo cerrado, sin resultado publicado")
        tables["licitacion"].append({
            "id": lid, "pais": "IT", "origen": origen, "appalto": app, "expediente": r["ref"], "titulo": r["title"],
            "url": r["url"], "documentos_url": r["docs"], "ted_url": r["ted"], "estado": estado,
            "fecha_publicacion": r["published"], "fecha_limite": r["deadline"], "organismo": r["buyer"], "organismo_via": r["via"],
            "organismo_nif": next((s.get("codice_fiscale") for s in f.get("soggetti_sa") or [] if s.get("codice_fiscale")), ""),
            "nivel": LEVEL.get(r["level"], r["level"]), "comunidad": r["region"], "provincia": r["province"], "municipio": r["city"],
            "tipo_contrato": NATURE.get(r["nature"], r["nature"]), "procedimiento": r["procedure"] if r["procedure"] not in (None, "", "?") else "Sin dato",
            "cpv_principal": r["cpv"][0] if r["cpv"] else "", "cpvs": ",".join(r["cpv"]), "cpv_nombres": " | ".join(r["cpv_it"]),
            "ti_senal": s, "ti_familias": ",".join(cats), "valor_estimado": r["value"], "presupuesto_sin_iva": r["value"], "num_lotes": r["lots"],
            "sistema_contratacion": "Acuerdo marco" if (f.get("accordo_quadro") or "Nulla") != "Nulla" else
                                    "Sistema dinámico de adquisición" if "Nessun" not in (f.get("sistema_dinamico_acquisizione") or "Nessun") else "No aplica",
            "criterio_adjudicacion": {"quality": "Varios criterios (calidad/precio)", "price": "Solo precio"}.get(r["award"], ""),
            "fondos_ue": {"ngeu": "PNRR / Next Generation EU", "eu": "Otros fondos UE"}.get(r["funds"], ""),
            "accordo_quadro": f.get("accordo_quadro") or "", "asta_elettronica": f.get("asta_elettronica") or "",
        })
        for l in lots:
            cig = l.get("cig") or ""
            if cig and cig not in cig_owner:
                cig_owner[cig] = lid
                tables["lote"].append({"licitacion": lid, "pais": "IT", "lote": cig, "nombre": re.sub(r"\s+", " ", l.get("descrizione") or "")[:400],
                                       "presupuesto_sin_iva": l.get("valore_complessivo_stimato"), "cpv_nombre": l.get("cpv") or "",
                                       "cpv": cpvmap.get((l.get("cpv") or "").strip(), ""), "criterio": l.get("criteri_aggiudicazione") or "",
                                       "duracion": l.get("durata_contratto") or l.get("durata"), "lugar": (l.get("luogo_istat") or "").title()})
        for u, tipo in ((r["docs"], "Documentos en la plataforma del comprador"), (r["ted"], "Anuncio en TED"), (r["url"], "Anuncio en ANAC")):
            if u:
                tables["documento"].append({"licitacion": lid, "pais": "IT", "tipo": tipo, "nombre": tipo, "url": u})
        for l in lots:
            if l.get("criteri_aggiudicazione"):
                tables["criterio"].append({"licitacion": lid, "pais": "IT", "lote": l.get("cig") or "", "criterio": l["criteri_aggiudicazione"],
                                           "tipo": "Calidad/precio" if "Qualit" in l["criteri_aggiudicazione"] else "Precio", "peso": None})
        for n in sorted(notices[app], key=lambda n: n.get("dataPubblicazione") or ""):
            tables["aviso"].append({"licitacion": lid, "pais": "IT", "aviso": n["idAvviso"], "tipo": n.get("tipologia"), "scheda": n.get("codiceScheda"),
                                    "correccion": 1 if n.get("tipo") == "rettifica" else 0, "fecha": (n.get("dataPubblicazione") or "")[:10]})
        return lid

    owner = {}
    for app, x in bandi.items():
        lid = add_tender(app, x, "bando")
        if lid:
            owner[app] = lid
    for app, x in esiti.items():
        lid = owner.get(app)
        _, lots = items(x)
        if not lid:
            lid = next((cig_owner[l["cig"]] for l in lots if l.get("cig") in cig_owner), None)
        if not lid:
            lid = add_tender(app, x, "resultado")
        if not lid:
            continue
        for l in lots:
            cig = l.get("cig") or ""
            if l.get("comunicazione_annullamento_revoca"):
                tables["resultado"].append({"licitacion": lid, "pais": "IT", "lote": cig, "resultado": "Anulado o revocado",
                                            "fecha_adjudicacion": (x.get("dataPubblicazione") or "")[:10]})
                continue
            groups = [("Adjudicado", a.get("soggetti"), a.get("importo")) for a in l.get("aggiudicatari") or []]
            groups += [("Adjudicación directa", a.get("soggetti"), a.get("importo") or l.get("valore_affidamento")) for a in l.get("aggiudicatari_ad") or []]
            bud = l.get("valore_complessivo_stimato")
            for res, sog, imp in groups or [("Sin adjudicatario publicado", [], None)]:
                imp = imp if imp is not None else l.get("valore_offerta_vincente")
                # Importes imposibles (errores de tecleo en ANAC: p. ej. 3.088 M€ por 2 licencias):
                # más de 10 veces el presupuesto del lote, o más de 200 M€ sin presupuesto → se apartan.
                dudoso = None
                if imp and ((bud and imp > bud * 10) or (not bud and imp > 200e6)):
                    dudoso, imp = imp, None
                w = winner(sog)
                tables["resultado"].append(dict(
                    {"licitacion": lid, "pais": "IT", "lote": cig, "resultado": res, "fecha_adjudicacion": (x.get("dataPubblicazione") or "")[:10],
                     "importe_sin_iva": imp, "presupuesto_lote": bud,
                     "baja_pct": round(100 * (1 - imp / bud), 2) if imp and bud and 0 < imp <= bud * 1.05 else None,
                     "oferta_ganadora": l.get("valore_offerta_vincente"), "importe_dudoso": dudoso, "cpv_nombre": l.get("cpv") or "",
                     "ganador_pyme": None, "num_ofertas": None}, **w))

    db_path = out / "licitaciones_ti_it_2026.sqlite"
    db_path.unlink(missing_ok=True)
    db = sqlite3.connect(db_path)
    cols_of = {}
    for k, rows in tables.items():
        cols = list(dict.fromkeys(c for r in rows for c in r)) or ["licitacion"]
        cols_of[k] = cols
        db.execute(f'CREATE TABLE {k} ({", ".join(f"[{c}]" for c in cols)})')
        db.executemany(f'INSERT INTO {k} VALUES ({",".join("?" * len(cols))})', [[r.get(c) for c in cols] for r in rows])
    for name, idx in (("lic", "licitacion(id)"), ("lote", "lote(licitacion)"), ("res", "resultado(licitacion)"), ("cri", "criterio(licitacion)"),
                      ("doc", "documento(licitacion)"), ("av", "aviso(licitacion)")):
        db.execute(f"CREATE INDEX i_{name} ON {idx}")
    db.commit()
    db.close()
    (out / "csv").mkdir(exist_ok=True)
    import csv
    for k, rows in tables.items():
        with open(out / "csv" / f"{k}.csv", "w", newline="", encoding="utf-8") as fh:
            w = csv.DictWriter(fh, fieldnames=cols_of[k])
            w.writeheader()
            w.writerows(rows)
    try:
        from openpyxl import Workbook
        wb = Workbook(write_only=True)
        for k, rows in tables.items():
            ws = wb.create_sheet(k)
            ws.append(cols_of[k])
            for r in rows:
                ws.append([r.get(c) for c in cols_of[k]])
        wb.save(out / "licitaciones_ti_it_2026.xlsx")
    except ImportError:
        print("openpyxl missing: no xlsx")
    L, R = tables["licitacion"], tables["resultado"]
    res = {"pais": "IT", "generado": date.today().isoformat(), "avisos_leidos": {"convocatorias": len(bandi_all), "resultados": len(esiti_all)},
           "licitaciones_ti": len(L), "por_origen": Counter(r["origen"] for r in L), "lotes": len(tables["lote"]), "resultados": len(R),
           "valor_estimado_eur": round(sum(r["valor_estimado"] or 0 for r in L)),
           "adjudicado_eur": round(sum(r.get("importe_sin_iva") or 0 for r in R)),
           "por_estado": Counter(r["estado"] for r in L), "por_tipo": Counter(r["tipo_contrato"] for r in L),
           "por_nivel": Counter(r["nivel"] for r in L), "por_familia": Counter(f for r in L for f in r["ti_familias"].split(",") if f),
           "top_ganadores": Counter(r["ganador"] for r in R if r.get("ganador") and not r.get("persona_fisica")).most_common(15)}
    (out / "resumen.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    {"fetch": lambda: fetch(sys.argv[2], sys.argv[3:]), "build": lambda: build(sys.argv[2], sys.argv[3])}[sys.argv[1]]()
