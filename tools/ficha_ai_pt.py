"""AI factsheets for Portuguese IT tenders (V-Valley logic): same prompt and checks as tools/ficha_ai.py, Portuguese sources.

Two steps (.github/workflows/fichas-pt.yml runs them in order):
  PT_STEP=jobs   python tools/ficha_ai_pt.py   picks open IT tenders from site-tenders/data/pt/portugal.json (PT_N, PT_IDS) and
                                               downloads into PT_WORK/<id>/: the notice in the Diário da República (PDF, always public)
                                               and the procedure documents when the e-procurement platform serves them without login
                                               (acinGov: one zip with every piece; other platforms: only the notice for now)
  PT_STEP=fichas python tools/ficha_ai_pt.py   reads everything and writes tenders/fichas_pt/<id>/ (ficha.json, index.json, PDF)

Model: any of tools/ficha_ai.py. Emilio (30-11-2026): DeepSeek through Fluence, i.e. FICHA_MODEL=fluence:deepseek/deepseek-v4.1-flash
with FICHA_RICH=yes (top-quality example in the prompt). Ficha in Spanish (Spanish companies and V-Valley partners), Portuguese law
(Código dos Contratos Públicos, DL 18/2008). Official documents are not stored in the repo. No diagnosis rules (the calculator is LCSP).
"""
import json
import os
import re
import sys
import time
import traceback
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("FICHA_TI", "1")
os.environ.setdefault("FICHA_OUT", "tenders/fichas_pt")
sys.path.insert(0, str(ROOT / "tools"))
import ficha_ai as A  # noqa: E402  (model calls, prices, document reading, checks)
import ficha_ai_it as I  # noqa: E402  (signed files, finish)
import ficha_render as R  # noqa: E402

WORK = Path(os.environ.get("PT_WORK", "/tmp/ptdocs"))
FICHAS = ROOT / os.environ["FICHA_OUT"]
DATA = ROOT / "site-tenders" / "data" / "pt" / "portugal.json"
UA = "Mozilla/5.0 (compatible; UllswaterTendersBot/1.0; +https://tenders.ullswaterinvestments.com/es/portugal/)"
BASE_URL = "https://www.base.gov.pt/Base4/pt/resultados/"
MAX_DOWNLOAD = 80_000_000
LEVEL_ES = {"nacional": "Estatales", "autonomico": "Azores y Madeira", "diputacion": "Intermunicipales", "comarca": "Freguesias",
            "ayuntamiento": "Municipios", "otros": "Otros organismos"}
DOC_CODE = [(r"programa", "PP"), (r"caderno|encargos|especifica[cç]|t[eé]cnic", "CE"), (r"convite", "CONV"),
            (r"an[uú]ncio", "ANU2"), (r"minuta|contrato", "CONTR")]


def get(url, data=None, headers=None, timeout=120):
    for a in range(3):
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": UA, **(headers or {})})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                ct = r.headers.get("Content-Type", "")
                body = r.read(MAX_DOWNLOAD + 1)
                return body, ct
        except Exception as e:  # noqa: BLE001
            if a == 2 or getattr(e, "code", None) in (403, 404, 999):
                raise
            time.sleep(5 * (a + 1))


def base_detail(eid):
    body, _ = get(BASE_URL, urllib.parse.urlencode({"type": "detail_anuncios", "version": "133.0", "id": eid}).encode(),
                  {"Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "X-Requested-With": "XMLHttpRequest"}, 60)
    return json.loads(body.decode("utf-8"))


# ---------- step 1: which tenders, official notice, documents ----------

def jobs():
    if DATA.exists():
        recs = json.loads(DATA.read_text(encoding="utf-8"))
    else:  # on GitHub Actions: the list published on the site (fetch_portugal.py, twice a day)
        recs = json.loads(get("https://tenders.ullswaterinvestments.com/data/pt/portugal.json")[0])
    today = date.today().isoformat()
    ids = [x.strip() for x in os.environ.get("PT_IDS", "").split(",") if x.strip()]
    if ids:
        pick = [r for r in recs if r["id"] in ids]
    else:
        pick = [r for r in recs if r.get("ti") and (r.get("deadline") or "") >= today and not (FICHAS / r["id"] / "ficha.json").exists()]
        pick.sort(key=lambda r: -(r.get("value") or 0))
        pick = pick[:int(os.environ.get("PT_N", "5"))]
    WORK.mkdir(parents=True, exist_ok=True)
    out = []
    for r in pick:
        d = WORK / r["id"]
        d.mkdir(parents=True, exist_ok=True)
        files = []
        if not r.get("dr") or not r.get("docs"):
            try:
                det = base_detail(r["id"])
                r.setdefault("dr", det.get("reference") or "")
                r.setdefault("docs", det.get("contractingProcedureUrl") or "")
            except Exception as e:  # noqa: BLE001
                print(r["id"], "BASE detail failed", e, flush=True)
        if r.get("dr"):
            try:
                body, _ = get(r["dr"])
                if body[:4] == b"%PDF":
                    (d / "dr.pdf").write_bytes(body)
                    files.append({"file": "dr.pdf", "name": "Anuncio en el Diário da República", "url": r["dr"], "kind": "dr"})
            except Exception as e:  # noqa: BLE001
                print(r["id"], "DR download failed", e, flush=True)
        u = r.get("docs") or ""
        if "acingov.pt" in u and "donwloadProcedurePiece" in u:  # acinGov serves every piece of the procedure as one zip, no login
            try:
                body, ct = get(u, timeout=300)
                if len(body) <= MAX_DOWNLOAD and body[:2] == b"PK":
                    (d / "pecas.zip").write_bytes(body)
                    files.append({"file": "pecas.zip", "name": "Peças do procedimento (acinGov)", "url": u, "kind": "zip"})
                else:
                    print(r["id"], "acinGov: not a zip or too big", ct, len(body), flush=True)
            except Exception as e:  # noqa: BLE001
                print(r["id"], "acinGov download failed", e, flush=True)
        (d / "record.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        (d / "manifest.json").write_text(json.dumps({"files": files}, ensure_ascii=False), encoding="utf-8")
        out.append({"id": r["id"], "files": [f["file"] for f in files]})
        print(r["id"], r["title"][:70], [f["file"] for f in files], flush=True)
    (WORK / "jobs.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(out), "jobs", flush=True)


# ---------- step 2: read and write ----------

def code_for(name, counters):
    base = next((c for rx, c in DOC_CODE if re.search(rx, name, re.I)), "ANX")
    counters[base] = counters.get(base, 0) + 1
    return base if counters[base] == 1 else f"{base}{counters[base]}"


def base_text(r):
    keys = [("title", "Designação do contrato"), ("buyer", "Entidade adjudicante"), ("ref", "Número do anúncio (Diário da República)"),
            ("procedure", "Tipo de procedimento"), ("nature", "Tipo de contrato"), ("value", "Preço base (EUR, sem IVA)"),
            ("deadline", "Prazo para apresentação de propostas"), ("published", "Data de publicação"), ("cpv", "CPV"),
            ("city", "Município"), ("region", "Distrito"), ("docs", "Plataforma eletrónica (peças do procedimento)"), ("dr", "Anúncio no Diário da República")]
    return "\n".join(f"{lab}: {', '.join(r[k]) if isinstance(r.get(k), list) else r[k]}" for k, lab in keys if r.get(k))


def gather(eid):
    d = WORK / eid
    rec = json.loads((d / "record.json").read_text(encoding="utf-8"))
    man = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
    idx = {"id": eid, "title": rec["title"], "buyer": rec.get("buyer"), "link": rec.get("docs") or rec["url"], "docs": []}
    parts, counters = [{"code": "BASE", "file": "base.txt", "name": "Anuncio en el Portal BASE", "pages": [base_text(rec)]}], {}
    idx["docs"].append({"file": "base.txt", "name": "Anuncio en el Portal BASE", "uri": rec["url"], "type": "HTML", "codes": ["BASE"]})
    for x in man.get("files", []):
        body = (d / x["file"]).read_bytes()
        doc = {"file": x["file"], "name": x["name"], "uri": x["url"], "bytes": len(body), "type": "PDF" if x["kind"] == "dr" else "ZIP"}
        for sub, pages in I.read_any(body):
            if not any(p.strip() for p in pages):
                continue
            code = "ANU" if x["kind"] == "dr" else code_for(sub or x["name"], counters)
            parts.append({"code": code, "file": x["file"], "name": x["name"] + (f" › {sub}" if sub else ""), "pages": pages})
            doc.setdefault("codes", []).append(code)
            if not sub:
                doc["pages"] = len(pages)
        idx["docs"].append(doc)
    return rec, idx, parts


PT_PROMPT = """

ESTA TANDA ES DE LICITACIONES DE PORTUGAL (no de España). Cambia lo siguiente respecto a lo anterior:
- La ley aplicable es el Código dos Contratos Públicos (CCP, Decreto-Lei 18/2008, con sus reformas). No cites la LCSP. Usa los nombres portugueses
  entre paréntesis la primera vez: programa do procedimento (pliego de condiciones), caderno de encargos (pliego técnico y cláusulas del contrato),
  preço base, critério de adjudicação (proposta economicamente mais vantajosa: multifator o solo preço), DEUCP (DEUC europeo), caução (garantía),
  esclarecimentos (aclaraciones), lista de erros e omissões, concurso público, concurso limitado por prévia qualificação, consulta prévia, ajuste direto,
  plataforma eletrónica de contratação (acinGov, Vortal, anoGov, Saphety, espap), habilitação (documentos que entrega solo el adjudicatario).
- Los documentos están en portugués. La ficha se escribe en español de España, para empresas españolas y partners TI que miran Portugal. title_official es el título literal portugués.
- Códigos de documento que verás en las marcas: BASE (datos del Portal BASE), ANU (anuncio en el Diário da República), PP (programa do procedimento),
  CE (caderno de encargos), CONV (convite), CONTR (minuta del contrato), ANX (otros). Cita con esos códigos y la página (ej. «PP 12 · CE 3»). BASE va sin página.
- Si solo tienes el anuncio (no hay programa do procedimento ni caderno de encargos), escribe la ficha con lo que dice el anuncio, deja claro en summary
  y en errors.advice que las peças do procedimento están en la plataforma electrónica de la licitación y que hay que leerlas antes de ofertar,
  y no rellenes con suposiciones: «El anuncio no lo indica».
- Para presentar oferta hay que registrarse en la plataforma electrónica que indica el anuncio (normalmente con certificado digital cualificado,
  y la oferta va firmada electrónicamente). Dilo en «can» y en «faq». Una empresa española puede presentarse; las ofertas y documentos van en portugués
  salvo que el programa do procedimento admita otra lengua.
- crumbs: «Licitaciones › Portugal › <nivel> › <Distrito>». place: «Municipio (Distrito)». tags.level y tags.where en español. tags.funds: PRR o Portugal 2030 si lo hay.
- Recurso: impugnação administrativa / acción en los tribunales administrativos (ação de contencioso pré-contratual, 1 mes) en lugar del recurso especial español.
- NO escribas «reglas»: responde solo {"ficha": {...}} (la calculadora de diagnóstico aún no existe para Portugal).
"""


def system_prompt():
    s = I.system_prompt().replace(I.IT_PROMPT, "")
    s = s.replace("contratación pública italiana (d.lgs. 36/2023) y española", "contratación pública portuguesa (Código dos Contratos Públicos) y española")
    a = s.find("\n\n=== SUS REGLAS")  # the rich example ends with its diagnosis rules: not used here
    if a > 0:
        s = s[:a]
    return s + PT_PROMPT


def finish(f, eid, rec, idx, parts, cut):
    f = I.finish(f, eid, rec, idx, parts, cut)
    f["country"] = "pt"
    if not f.get("crumbs"):
        f["crumbs"] = f"Licitaciones › Portugal › {LEVEL_ES.get(rec.get('level'), 'Otros organismos')}" + (f" › {rec['region']}" if rec.get("region") else "")
    f["only_notice"] = not any(p["code"] not in ("BASE", "ANU") for p in parts)
    return f


def process(client, system, eid):
    t0 = time.time()
    usage = {"model": A.MODEL, "effort": A.EFFORT}
    d = FICHAS / eid
    try:
        rec, idx, parts = gather(eid)
        text, cut, _ = A.doc_block(parts)
        usage.update(doc_chars=len(text), doc_pages=sum(len(p["pages"]) for p in parts), docs=len([x for x in idx["docs"] if x["file"] != "base.txt"]))
        meta = (f"Licitación portuguesa, anuncio BASE {eid} (anuncio DR {rec.get('ref')}). Título oficial: {rec['title']}. Órgano: {rec.get('buyer')}. "
                f"Nivel: {LEVEL_ES.get(rec.get('level'), 'Otros organismos')}. Distrito: {rec.get('region') or 'sin indicar'}. Municipio: {rec.get('city') or ''}. "
                f"Plazo: {rec.get('deadline')}. Publicada: {rec.get('published')}. Preço base: {rec.get('value')} €. "
                f"CPV: {', '.join(rec.get('cpv') or [])}. Procedimiento: {rec.get('procedure')}. "
                f"Plataforma: {rec.get('docs')}. Fecha de hoy: {date.today().isoformat()}.")
        user = [{"type": "text", "text": "DOCUMENTOS OFICIALES:" + text, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": meta + "\nEscribe ahora el JSON {\"ficha\": …} de esta licitación."}]
        msgs = [{"role": "user", "content": user}]
        out, stop = A.call(client, system, msgs, usage)
        f, problems = None, []
        for rnd in range(2):
            try:
                f = A.parse(out)["ficha"]
                f = finish(f, eid, rec, idx, parts, cut)
                problems = A.check_ficha(f, idx) + [f"falta {k}" for k in ("headline", "headline_em", "lede") if not f.get(k)]
            except Exception as e:  # noqa: BLE001
                f, problems = None, [f"el JSON no es válido ({e}; stop={stop})"]
            if not problems or rnd == 1:
                break
            print(eid, "repair:", problems, flush=True)
            msgs = msgs[:1] + [{"role": "assistant", "content": out},
                               {"role": "user", "content": "Corrige estos problemas y devuelve el JSON completo otra vez, igual de detallado:\n- " + "\n- ".join(problems)}]
            out, stop = A.call(client, system, msgs, usage)
        status = "ok" if f is not None and not problems else "error: " + "; ".join(problems)[:300]
        if status == "ok":
            d.mkdir(parents=True, exist_ok=True)
            (d / "ficha.json").write_text(json.dumps(f, ensure_ascii=False, indent=1), encoding="utf-8")
            (d / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
            R.main(d)
            (d / "ficha.html").unlink(missing_ok=True)
            if f.get("only_notice"):
                status = "ok (solo anuncio)"
        usage.update(cost_usd=A.price(usage), seconds=round(time.time() - t0), status=status, problems=problems, not_read=cut)
        usage["cost_eur"] = round(usage["cost_usd"] * A.EUR_PER_USD, 4)
        if d.exists():
            (d / "ai_usage.json").write_text(json.dumps(usage, ensure_ascii=False, indent=1), encoding="utf-8")
        print(eid, status, usage["cost_eur"], "EUR", flush=True)
        return dict(usage, id=eid, title=rec["title"], buyer=rec.get("buyer"))
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        usage.update(status=f"error: {type(e).__name__}: {str(e)[:200]}", id=eid)
        if usage.get("calls"):
            usage["cost_usd"] = A.price(usage)
        return usage


def client_for_model():
    """Same checks as tools/ficha_ai.py main, for the three kinds of model id."""
    if A.FLUENCE:
        if not os.environ.get("FLUENCE_API_KEY", "").strip():
            sys.exit("FLUENCE_API_KEY is empty: add it in GitHub › Settings › Secrets › Actions")
        _, key, base, model_id, _ = A.oa_conf()
        req = urllib.request.Request(base + "/models", headers={"Authorization": "Bearer " + key})
        data = json.load(urllib.request.urlopen(req, timeout=60)).get("data", [])
        entry = next((m for m in data if m.get("id") == model_id), None)
        if not entry:
            sys.exit(f"Fluence does not list {model_id} for this key")
        pr = entry.get("pricing") or {}
        if pr and not os.environ.get("FLUENCE_PRICES"):
            f = 1e6 if 0 < float(pr.get("prompt") or pr.get("input") or 0) < 1e-5 else 1  # one unit per entry (see ficha_ai.py, 30-11)
            per_m = lambda v: float(v or 0) * f  # noqa: E731
            pin, pout = per_m(pr.get("prompt") or pr.get("input")), per_m(pr.get("completion") or pr.get("output"))
            os.environ["FLUENCE_PRICES"] = f"{pin},{pout},{per_m(pr.get('input_cache_read') or pr.get('cache_read')) or pin}"
        print("fluence:", model_id, "prices $/M", os.environ.get("FLUENCE_PRICES"), flush=True)
        A.MAX_CHARS = min(A.MAX_CHARS, int(os.environ.get("FICHA_FLUENCE_MAX_CHARS", "520000")))
        return None
    if A.BEDROCK_EU:  # Claude on Bedrock, EU geo profile (data stays in the EU)
        return A.bedrock_client()
    import anthropic
    if A.FLUENCE_A:
        return anthropic.Anthropic(api_key=os.environ["FLUENCE_API_KEY"].strip(), base_url=os.environ.get("FLUENCE_BASE_URL", "https://api.fluence.cloud"),
                                   max_retries=4, timeout=1800)
    key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
    if not key:
        sys.exit("ANTHROPIC_API_KEY is empty")
    return anthropic.Anthropic(api_key=key, max_retries=4, timeout=1800)


def fichas():
    ids = [j["id"] for j in json.loads((WORK / "jobs.json").read_text(encoding="utf-8"))]
    if not ids:  # daily run with no new IT tender: nothing to write
        print("no new tenders")
        return
    client = client_for_model()
    system = system_prompt()
    with ThreadPoolExecutor(int(os.environ.get("FICHA_WORKERS", "4"))) as ex:
        res = list(ex.map(lambda i: process(client, system, i), ids))
    tot = sum(r.get("cost_usd") or 0 for r in res)
    ok = [r for r in res if str(r.get("status", "")).startswith("ok")]
    rep = {"date": date.today().isoformat(), "country": "pt", "model": A.MODEL, "tenders": len(res), "ok": len(ok),
           "only_notice": sum(1 for r in ok if "solo anuncio" in r["status"]), "cost_eur": round(tot * A.EUR_PER_USD, 3),
           "avg_cost_eur_per_ok": round(tot * A.EUR_PER_USD / max(len(ok), 1), 4), "results": res}
    out = ROOT / "tenders" / "fichas_batches"
    out.mkdir(exist_ok=True)
    (out / f"{date.today().isoformat()}_portugal_{A.MODEL.replace('/', '-').replace(':', '-')}_{int(time.time())}.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"## Fichas IA Portugal: {len(ok)} de {len(res)} hechas ({rep['only_notice']} solo con el anuncio) · {A.MODEL}", "",
             f"Coste total: **{rep['cost_eur']} €** · media por ficha: **{rep['avg_cost_eur_per_ok']} €**", "",
             "| id | órgano | docs | págs. | € | estado |", "|---|---|---|---|---|---|"]
    for r in res:
        lines.append(f"| {r.get('id')} | {(r.get('buyer') or '')[:50]} | {r.get('docs', '')} | {r.get('doc_pages', '')} | "
                     f"{round((r.get('cost_usd') or 0) * A.EUR_PER_USD, 4)} | {r.get('status')} |")
    md = "\n".join(lines)
    print(md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(md + "\n")


if __name__ == "__main__":
    {"jobs": jobs, "fichas": fichas}[os.environ.get("PT_STEP", "jobs")]()
