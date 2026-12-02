#!/usr/bin/env python3
"""Database of Spanish IT public tenders (licitaciones TI) published in 2026, from the PLACSP open data. No AI here:
only what the official CODICE records already carry (buyer, amounts, CPV, place, procedure, criteria and weights,
documents, and the result of every lot: winner, amount, number of offers, lowest/highest offer).

Two steps (so GitHub Actions can read the monthly zips in parallel):

  build_db_2026.py month <feed> <YYYYMM> <out.json.gz>
      reads <feed>_<YYYYMM>.zip and keeps the latest state of every entry that (a) was first published in 2026 and
      (b) has an IT signal (tenders/ti/ti_rules.py: CPV or title words). Output {id: record}.

  build_db_2026.py merge <dir with month files> <out dir>
      keeps the newest state of each tender across months and writes:
        licitaciones_ti_2026.sqlite   tables licitacion, lote, resultado, criterio, documento, aviso
        licitaciones_ti_2026.xlsx     the same tables, one sheet each
        csv/<table>.csv
        resumen.json                  counts and totals for the panel and the plan

Winners that are natural persons (NIF of a person: DNI/NIE) are never stored by name: «Persona física» + hash.
"""
import gzip
import os
import hashlib
import json
import re
import sqlite3
import sys
import tempfile
import time
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
sys.path.insert(0, str(HERE.parent / "ti"))
import fetch_spain as F  # noqa: E402
import ti_rules  # noqa: E402

YEAR = "2026"
# Historic loads (bi-hist.yml): BI_YEARS="2019-2025" keeps tenders first published in those years, BI_TAG names the outputs,
# BI_LIGHT=1 skips the raw Atom entries, the xlsx and the csv (too big for the whole history).
_Y = os.environ.get("BI_YEARS", YEAR).split("-")
YEARS = tuple(str(y) for y in range(int(_Y[0]), int(_Y[-1]) + 1))
TAG = os.environ.get("BI_TAG", "ti_2026")
LIGHT = os.environ.get("BI_LIGHT") == "1"
# BI_RAW=ai (with BI_LIGHT): keep the raw Atom entry only of the tenders the AI will read (main CPV is IT, more than 200,000 EUR)
RAW_AI = os.environ.get("BI_RAW") == "ai"


def ai_candidate(rec):
    lic = rec["licitacion"]
    return lic.get("ti_senal") == 3 and max(lic.get("presupuesto_sin_iva") or 0, lic.get("valor_estimado") or 0) > 200000
STATUS = {"PRE": "Anuncio previo", "PUB": "En plazo", "EV": "Pendiente de adjudicación", "ADJ": "Adjudicada",
          "RES": "Resuelta", "ANUL": "Anulada"}
RESULT = {"1": "Adjudicado provisionalmente", "2": "Adjudicado definitivamente", "3": "Desierto", "4": "Desistimiento",
          "5": "Renuncia", "6": "Desierto provisionalmente", "7": "Desierto definitivamente", "8": "Adjudicado",
          "9": "Formalizado", "10": "Licitador mejor valorado: requerimiento de documentación", "11": "Anulado"}
URGENCY = {"1": "Ordinaria", "2": "Urgente", "3": "Emergencia"}
SYSTEM = {"0": "No aplica", "1": "Acuerdo marco", "2": "Sistema dinámico de adquisición", "3": "Contrato basado en acuerdo marco",
          "4": "Contrato basado en sistema dinámico"}
SUBMISSION = {"1": "Electrónica", "2": "Manual", "3": "Manual y electrónica"}
UNIT = {"ANN": "años", "MON": "meses", "DAY": "días"}
PERSON = re.compile(r"^(\d{8}[A-Z]|[XYZ]\d{7}[A-Z])$")


def t(el, *path):
    return F.txt(el, *path)


def num(el, *path):
    try:
        v = float(F.txt(el, *path))
        return round(v, 2) if v > 0 else None
    except ValueError:
        return None


def clean(s, n=400):
    return re.sub(r"\s+", " ", s or "").strip()[:n]


def ids_of(party):
    """{scheme: id} of PartyIdentification (NIF, DIR3, ID_PLATAFORMA…)."""
    out = {}
    for pi in F.kids(party, "PartyIdentification"):
        e = F.kid(pi, "ID")
        if e is not None and e.text:
            out[(e.get("schemeName") or "ID").upper()] = e.text.strip()
    return out


def cpvs_of(pp):
    out = []
    for c in F.deep(pp, "ItemClassificationCode"):
        v = (c.text or "").strip()[:8]
        if v and v not in out:
            out.append(v)
    return out


def docs_of(cfs):
    out = []
    for kind, tag in (("Pliego administrativo", "LegalDocumentReference"), ("Pliego técnico", "TechnicalDocumentReference"),
                      ("Otro documento", "AdditionalDocumentReference"), ("Documento general", "GeneralDocumentDocumentReference")):
        for d in F.deep(cfs, tag):
            uri = next((u.text.strip() for u in F.deep(d, "URI") if u.text), "")
            if uri:
                out.append({"tipo": kind, "nombre": clean(t(d, "ID"), 200), "url": uri})
    return out


def criteria_of(el, lot=""):
    out = []
    for c in F.deep(el, "AwardingCriteria"):
        w = num(c, "WeightNumeric")
        code = t(c, "AwardingCriteriaTypeCode").upper()
        out.append({"lote": lot, "criterio": clean(t(c, "Description"), 300),
                    "tipo": "Juicio de valor" if code.startswith("SUBJ") else ("Fórmula" if code.startswith("OBJ") else code),
                    "subtipo": t(c, "AwardingCriteriaSubTypeCode"), "peso": w})
    return out


def first_pub(cfs, upd):
    dates = []
    for n in F.deep(cfs, "ValidNoticeInfo"):
        for d in F.deep(n, "IssueDate"):
            if d.text and re.match(r"\d{4}-\d{2}-\d{2}", d.text):
                dates.append(d.text[:10])
    if not dates:
        dates = [d.text[:10] for d in F.deep(cfs, "IssueDate") if d.text and re.match(r"\d{4}-\d{2}-\d{2}", d.text)]
    return min(dates) if dates else (upd[:10] or "")


def winner(wp):
    ids = ids_of(wp)
    nif = ids.get("NIF") or next(iter(ids.values()), "")
    nifc = re.sub(r"[^0-9A-Z]", "", nif.upper())
    if nifc.startswith("ES") and len(nifc) > 9:
        nifc = nifc[2:]
    name = clean(t(wp, "PartyName", "Name"), 200)
    if PERSON.match(nifc):
        return {"nombre": "Persona física", "nif": "", "persona_fisica": 1,
                "id_empresa": "pf-" + hashlib.sha256(("ES" + nifc).encode()).hexdigest()[:12]}
    return {"nombre": name, "nif": nifc, "persona_fisica": 0, "id_empresa": nifc or ("n-" + F.norm(name)[:60])}


def record(entry):
    eid = t(entry, "id")
    upd = t(entry, "updated")
    cfs = next((e for e in entry if F.local(e.tag) == "ContractFolderStatus"), None)
    if cfs is None:
        return eid, upd, None
    pp = F.kid(cfs, "ProcurementProject")
    title = clean(t(pp, "Name") or t(entry, "title"), 500)
    lots_el = F.kids(cfs, "ProcurementProjectLot")
    cpvs = cpvs_of(pp)
    for lot in lots_el:
        for c in cpvs_of(F.kid(lot, "ProcurementProject")):
            if c not in cpvs:
                cpvs.append(c)
    pub = first_pub(cfs, upd)
    if pub[:4] not in YEARS:
        return eid, upd, None
    s, cats = ti_rules.signal(title, cpvs)
    if s < 1:
        return eid, upd, None
    party = F.kid(cfs, "LocatedContractingParty")
    p = F.kid(party, "Party")
    buyer = clean(t(p, "PartyName", "Name"), 250)
    parents = F.parent_chain(party)
    pids = ids_of(p)
    city = t(p, "PostalAddress", "CityName")
    pc = t(p, "PostalAddress", "PostalZone")
    nuts = [(e.text or "").strip() for e in F.deep(pp, "CountrySubentityCode") + F.deep(p, "CountrySubentityCode") if e.text]
    prov, reg = F.region_of(pc, nuts, [buyer] + parents + [city])
    lvl = F.classify(buyer, parents, t(party, "ContractingPartyTypeCode"))
    tp = F.kid(cfs, "TenderingProcess")
    terms = F.kid(cfs, "TenderingTerms")
    per = F.kid(pp, "PlannedPeriod")
    dur = F.kid(per, "DurationMeasure")
    pid = eid.rsplit("/", 1)[-1]
    link = next((l.get("href") for l in F.kids(entry, "link") if l.get("href")), "")
    summary = t(entry, "summary")
    status = t(cfs, "ContractFolderStatusCode")
    lic = {
        "id": pid, "expediente": clean(t(cfs, "ContractFolderID"), 80), "titulo": title, "url": link,
        "estado": STATUS.get(status, status), "estado_codigo": status, "actualizado": upd[:19],
        "fecha_publicacion": pub,
        "fecha_limite": t(tp, "TenderSubmissionDeadlinePeriod", "EndDate")[:10],
        "hora_limite": t(tp, "TenderSubmissionDeadlinePeriod", "EndTime")[:5],
        "organismo": buyer, "organismo_nif": pids.get("NIF", ""), "organismo_dir3": pids.get("DIR3", ""),
        "organismo_superior": " > ".join(reversed(parents))[:500], "nivel": lvl,
        "comunidad": reg, "provincia": prov, "municipio": city[:80], "codigo_postal": pc[:10], "nuts": ",".join(dict.fromkeys(nuts)),
        "perfil_contratante": t(party, "BuyerProfileURIID")[:300],
        "tipo_contrato": F.NATURE.get(t(pp, "TypeCode"), t(pp, "TypeCode")), "tipo_codigo": t(pp, "TypeCode"),
        "subtipo_codigo": t(pp, "SubTypeCode"),
        "procedimiento": F.PROC.get(t(tp, "ProcedureCode"), t(tp, "ProcedureCode")),
        "tramitacion": URGENCY.get(t(tp, "UrgencyCode"), t(tp, "UrgencyCode")),
        "sistema_contratacion": SYSTEM.get(t(tp, "ContractingSystemCode"), t(tp, "ContractingSystemCode")),
        "presentacion": SUBMISSION.get(t(tp, "SubmissionMethodCode"), t(tp, "SubmissionMethodCode")),
        "subasta_electronica": 1 if F.deep(tp, "AuctionTerms") else 0,
        "cpv_principal": cpvs[0] if cpvs else "", "cpvs": ",".join(cpvs),
        "ti_senal": s, "ti_familias": ",".join(cats.keys()) if hasattr(cats, "keys") else ",".join(cats),
        "valor_estimado": num(pp, "BudgetAmount", "EstimatedOverallContractAmount"),
        "presupuesto_sin_iva": num(pp, "BudgetAmount", "TaxExclusiveAmount"),
        "presupuesto_con_iva": num(pp, "BudgetAmount", "TotalAmount"),
        "duracion": num(per, "DurationMeasure"), "duracion_unidad": UNIT.get(dur.get("unitCode"), dur.get("unitCode")) if dur is not None else "",
        "inicio": t(per, "StartDate")[:10], "fin": t(per, "EndDate")[:10],
        "prorrogas": clean(" ".join((e.text or "") for e in F.deep(pp, "OptionsDescription")) + " " +
                           " ".join((e.text or "") for e in F.deep(F.kid(pp, "ContractExtension"), "Description")), 500),
        "num_lotes": len(lots_el),
        "criterio_adjudicacion": {"price": "Solo precio", "quality": "Varios criterios"}.get(F.award_of(cfs), ""),
        "fondos_ue": {"ngeu": "Next Generation EU", "eu": "Otros fondos UE", "none": ""}.get(F.funds_of(cfs, title + " " + summary), ""),
        "clasificacion_exigida": ",".join(dict.fromkeys((e.text or "").strip() for e in F.deep(terms, "CodeValue") if e.text))[:200],
        "garantia_definitiva_pct": num(F.kid(terms, "FinalFinancialGuarantee"), "AmountRate") if terms is not None else None,
        "admite_variantes": t(terms, "VariantConstraintIndicator"),
        "resumen": clean(summary, 1000),
    }
    lots = []
    for lot in lots_el:
        lpp = F.kid(lot, "ProcurementProject")
        lots.append({"licitacion": pid, "lote": t(lot, "ID"), "nombre": clean(t(lpp, "Name"), 400),
                     "presupuesto_sin_iva": num(lpp, "BudgetAmount", "TaxExclusiveAmount"),
                     "presupuesto_con_iva": num(lpp, "BudgetAmount", "TotalAmount"), "cpvs": ",".join(cpvs_of(lpp))})
    crits = criteria_of(terms) if terms is not None else []
    for lot in lots_el:
        crits += criteria_of(F.kid(lot, "TenderingTerms"), t(lot, "ID")) if F.kid(lot, "TenderingTerms") is not None else []
    budgets = {l["lote"]: l["presupuesto_sin_iva"] for l in lots}
    results = []
    for r in F.kids(cfs, "TenderResult"):
        atp = F.kid(r, "AwardedTenderedProject")
        lid = t(atp, "ProcurementProjectLotID")
        w = winner(F.kid(r, "WinningParty")) if F.kid(r, "WinningParty") is not None else {"nombre": "", "nif": "", "persona_fisica": 0, "id_empresa": ""}
        amt = num(atp, "LegalMonetaryTotal", "TaxExclusiveAmount")
        bud = budgets.get(lid) if lid else lic["presupuesto_sin_iva"]
        try:
            nof = int(float(t(r, "ReceivedTenderQuantity") or 0)) or None
        except ValueError:
            nof = None
        code = t(r, "ResultCode")
        results.append({
            "licitacion": pid, "lote": lid, "resultado": RESULT.get(code, code), "fecha_adjudicacion": t(r, "AwardDate")[:10],
            "num_ofertas": nof, "oferta_mas_baja": num(r, "LowerTenderAmount"), "oferta_mas_alta": num(r, "HigherTenderAmount"),
            "ganador": w["nombre"], "ganador_nif": w["nif"], "ganador_id": w["id_empresa"], "persona_fisica": w["persona_fisica"],
            "ganador_pyme": {"true": 1, "false": 0}.get(t(r, "SMEAwardedIndicator").lower()),
            "importe_sin_iva": amt, "importe_con_iva": num(atp, "LegalMonetaryTotal", "PayableAmount"),
            "presupuesto_lote": bud,
            "baja_pct": round(100 * (1 - amt / bud), 2) if amt and bud and 0 < amt <= bud * 1.05 else None,
            "contrato": clean(t(r, "Contract", "ID"), 80), "fecha_formalizacion": t(r, "Contract", "IssueDate")[:10],
            "motivo": clean(t(r, "Description"), 300),
        })
    notices = [{"licitacion": pid, "tipo": t(n, "NoticeTypeCode"),
                "fecha": min([d.text[:10] for d in F.deep(n, "IssueDate") if d.text] or [""]),
                "medio": ",".join(dict.fromkeys(t(a, "PublicationMediaName") for a in F.deep(n, "AdditionalPublicationStatus")))}
               for n in F.deep(cfs, "ValidNoticeInfo")]
    docs = [dict(d, licitacion=pid) for d in docs_of(cfs)]
    return eid, upd, {"licitacion": lic, "lote": lots, "resultado": results, "criterio": [dict(c, licitacion=pid) for c in crits],
                      "documento": docs, "aviso": notices}


def month(feed, ym, out):
    url = F.FEEDS[feed].replace(".atom", f"_{ym}.zip")
    best, t0 = {}, time.time()
    for attempt in range(3):
        try:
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
                n = bad = 0
                for m in (m for m in zf.namelist() if m.endswith(".atom")):
                    for el in ET.fromstring(zf.read(m)):
                        if F.local(el.tag) != "entry":
                            continue
                        n += 1
                        try:
                            eid, upd, rec = record(el)
                        except Exception as e:  # one odd entry must not stop the month
                            bad += 1
                            if bad <= 3:
                                print(f"  entry error: {e!r}", file=sys.stderr)
                            continue
                        if rec and eid and upd >= best.get(eid, ("", None))[0]:
                            best[eid] = (upd, rec, ET.tostring(el, encoding="unicode"))
            break
        except Exception as e:
            print(f"  {feed} {ym} attempt {attempt + 1}: {e!r}", file=sys.stderr)
            if attempt == 2:
                raise
            time.sleep(120)
    print(f"{feed} {ym}: {size / 1e6:.0f} MB, {n:,} entries, {len(best):,} IT tenders of {YEARS[0]}-{YEARS[-1]}, {bad} errors, {time.time() - t0:.0f}s")
    Path(out).write_bytes(gzip.compress(json.dumps({k: [u, r] for k, (u, r, _) in best.items()}, ensure_ascii=False).encode()))
    # the full Atom entry of each tender (documents and all), for the AI extraction (tools/bi_extract.py)
    if LIGHT and RAW_AI:
        best = {k: v for k, v in best.items() if ai_candidate(v[1])}
    elif LIGHT:
        return
    Path(out.replace("m-", "e-", 1)).write_bytes(gzip.compress(json.dumps({k: [u, x] for k, (u, _, x) in best.items()}, ensure_ascii=False).encode()))


COLS = {}


def merge(src, outdir):
    best = {}
    raw = {}
    for f in sorted(Path(src).rglob("e-*.json.gz")):
        for k, (u, x) in json.loads(gzip.decompress(f.read_bytes())).items():
            if u >= raw.get(k, ("", None))[0]:
                raw[k] = (u, x)
    if raw:
        (Path(outdir).parent / "entries").mkdir(parents=True, exist_ok=True)
        (Path(outdir).parent / "entries" / f"entries_{TAG}.json.gz").write_bytes(
            gzip.compress(json.dumps({k.rsplit("/", 1)[-1]: x for k, (u, x) in raw.items()}, ensure_ascii=False).encode()))
    for f in sorted(Path(src).rglob("m-*.json.gz")):
        for k, (u, r) in json.loads(gzip.decompress(f.read_bytes())).items():
            if u >= best.get(k, ("", None))[0]:
                best[k] = (u, r)
    out = Path(outdir)
    out.mkdir(parents=True, exist_ok=True)
    tables = {k: [] for k in ("licitacion", "lote", "resultado", "criterio", "documento", "aviso")}
    seen = set()
    for _, r in best.values():
        pid = r["licitacion"]["id"]
        if pid in seen:
            continue
        seen.add(pid)
        for k in tables:
            tables[k] += r[k] if isinstance(r[k], list) else [r[k]]
    dbf = out / f"licitaciones_{TAG}.sqlite"
    dbf.unlink(missing_ok=True)
    db = sqlite3.connect(dbf)
    (out / "csv").mkdir(exist_ok=True)
    import csv
    for k, rows in tables.items():
        cols = list(dict.fromkeys(c for r in rows for c in r)) or ["licitacion"]
        db.execute(f'CREATE TABLE {k} ({", ".join(f"[{c}]" for c in cols)})')
        db.executemany(f'INSERT INTO {k} VALUES ({",".join("?" * len(cols))})', [[r.get(c) for c in cols] for r in rows])
        if LIGHT:
            COLS[k] = cols
            continue
        with open(out / "csv" / f"{k}.csv", "w", newline="", encoding="utf-8-sig") as fh:
            w = csv.writer(fh)
            w.writerow(cols)
            w.writerows([[r.get(c) for c in cols] for r in rows])
        COLS[k] = cols
    for idx in ("lote(licitacion)", "resultado(licitacion)", "resultado(ganador_id)", "criterio(licitacion)",
                "documento(licitacion)", "aviso(licitacion)"):
        name = re.sub(r"\W", "_", idx)
        db.execute(f"CREATE INDEX i_{name} ON {idx}")
    db.commit()
    try:
        if LIGHT:
            raise ImportError
        from openpyxl import Workbook
        wb = Workbook(write_only=True)
        for k, rows in tables.items():
            ws = wb.create_sheet(k)
            ws.append(COLS[k])
            for r in rows:
                ws.append([r.get(c) for c in COLS[k]])
        wb.save(out / f"licitaciones_{TAG}.xlsx")
    except ImportError:
        print("openpyxl missing: no xlsx")
    L, R = tables["licitacion"], tables["resultado"]
    awarded = [r for r in R if r["importe_sin_iva"]]
    wins = Counter()
    money = Counter()
    for r in awarded:
        if r["ganador"]:
            wins[r["ganador"]] += 1
            money[r["ganador"]] += r["importe_sin_iva"]
    summ = {
        "licitaciones": len(L), "lotes": len(tables["lote"]), "resultados": len(R), "documentos": len(tables["documento"]),
        "presupuesto_total_sin_iva": round(sum(l["presupuesto_sin_iva"] or 0 for l in L)),
        "adjudicado_total_sin_iva": round(sum(r["importe_sin_iva"] for r in awarded)),
        "por_estado": Counter(l["estado"] for l in L).most_common(),
        "por_mes": sorted(Counter(l["fecha_publicacion"][:7] for l in L).items()),
        "por_comunidad": Counter(l["comunidad"] or "?" for l in L).most_common(),
        "por_familia_ti": Counter(f for l in L for f in (l["ti_familias"] or "?").split(",")).most_common(),
        "por_senal_ti": Counter(l["ti_senal"] for l in L).most_common(),
        "con_ofertas_conocidas": sum(1 for r in R if r["num_ofertas"]),
        "oferta_unica": sum(1 for r in R if r["num_ofertas"] == 1),
        "top_ganadores_por_importe": [[k, round(v), wins[k]] for k, v in money.most_common(30)],
    }
    (out / "resumen.json").write_text(json.dumps(summ, ensure_ascii=False, indent=1))
    print(json.dumps({k: v for k, v in summ.items() if not isinstance(v, list)}, ensure_ascii=False))


if __name__ == "__main__":
    if sys.argv[1] == "month":
        month(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        merge(sys.argv[2], sys.argv[3])
