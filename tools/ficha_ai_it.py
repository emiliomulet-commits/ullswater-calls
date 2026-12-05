"""AI factsheets for Italian IT tenders (V-Valley logic): same model, prompt and checks as tools/ficha_ai.py, Italian sources.

Three steps (the workflow .github/workflows/fichas-it.yml runs them in order):
  IT_STEP=jobs   python tools/ficha_ai_it.py   picks open IT tenders from site-tenders/data/it/italy.json (IT_N, IT_IDS),
                                               saves the official notice (ANAC + TED API) as text in IT_WORK/<id>/ and
                                               writes IT_WORK/jobs.json with the platform pages to open
  node tools/it_docs.js IT_WORK/jobs.json IT_WORK   downloads the public documents from each platform (real browser)
  IT_STEP=fichas python tools/ficha_ai_it.py   reads everything (PDF, .p7m signed files, zip, docx) and writes tenders/fichas_it/<id>/

Rules: only documents anyone can open without an account (no login, no registration, no captcha). When the platform gives
nothing, the ficha is written from the official notice (ANAC + TED) and says so. Official documents are not stored in the repo.
Ficha in Spanish (our readers are Spanish companies and V-Valley partners), Italian law (d.lgs. 36/2023). No diagnosis rules yet:
the Spanish «¿puedes ganar?» calculator is built on LCSP rules.
"""
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
os.environ.setdefault("FICHA_TI", "1")
os.environ.setdefault("FICHA_OUT", "tenders/fichas_it")
sys.path.insert(0, str(ROOT / "tools"))
import ficha_ai as A  # noqa: E402  (model calls, prices, document reading, checks)
import ficha_render as R  # noqa: E402

WORK = Path(os.environ.get("IT_WORK", "/tmp/itdocs"))
FICHAS = ROOT / os.environ["FICHA_OUT"]
DATA = ROOT / "site-tenders" / "data" / "it" / "italy.json"
UA = "Mozilla/5.0 (compatible; UllswaterTendersBot/1.0; +https://tenders.ullswaterinvestments.com/es/italia/)"
PVL = "https://pubblicitalegale.anticorruzione.it"
TED_FIELDS = ["notice-title", "title-proc", "description-proc", "title-lot", "description-lot", "estimated-value-lot", "estimated-value-proc",
              "document-url-lot", "submission-url-lot", "selection-criterion-name-lot", "selection-criterion-description-lot",
              "award-criterion-type-lot", "award-criterion-name-lot", "award-criterion-description-lot", "award-criterion-number-weight-lot",
              "duration-period-value-lot", "duration-period-unit-lot", "renewal-description-lot", "option-description-lot",
              "deadline-receipt-tender-date-lot", "deadline-receipt-tender-time-lot", "deadline-receipt-answers-date-lot",
              "guarantee-required-description-lot", "contract-conditions-description-lot", "subcontracting-allowed-lot", "lots-max-allowed-proc",
              "lots-max-awarded-proc", "review-deadline-description-lot", "duration-additional-information-lot"]
LEVEL_ES = {"nacional": "Estatales", "autonomico": "Regionales y sanidad", "diputacion": "Provincias y ciudades metropolitanas",
            "comarca": "Uniones de municipios", "ayuntamiento": "Municipios", "otros": "Otros organismos"}
DOC_CODE = [(r"disciplinar", "DISC"), (r"capitolat|specifiche|requisiti tecnici|relazione tecnica|progett", "CAP"),
            (r"lettera.{0,4}invito|\bbando\b|avviso", "BANDO"), (r"schema.{0,4}(di )?contratt|accordo quadro|contratto", "CONTR")]


def get_json(url, data=None, retries=3):
    for a in range(retries):
        try:
            req = urllib.request.Request(url, data=json.dumps(data).encode() if data else None,
                                         headers={"User-Agent": UA, "Accept": "application/json", "Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=60) as r:
                return json.load(r)
        except Exception:  # noqa: BLE001
            if a == retries - 1:
                raise
            time.sleep(5 * (a + 1))


def flat(x, pre=""):
    """Nested JSON → «clave: valor» lines (the ANAC notice and the TED fields, readable by the model)."""
    out = []
    if isinstance(x, dict):
        for k, v in x.items():
            out += flat(v, f"{pre}{k} · " if pre or k not in ("template", "sections", "fields", "items") else pre)
    elif isinstance(x, list):
        for v in x:
            out += flat(v, pre)
    elif x not in (None, "", [], {}):
        out.append(f"{pre.rstrip(' ·')}: {x}")
    return out


def ted_number(rec):
    m = re.search(r"NOTICE:(\d+-\d{4})", rec.get("ted") or "")
    return m.group(1) if m else None


# ---------- step 1: which tenders, official notice, platform pages ----------

def jobs():
    if DATA.exists():
        recs = json.loads(DATA.read_text(encoding="utf-8"))
    else:  # on GitHub Actions: the list published on the site (fetch_italy.py, twice a day)
        recs = get_json("https://tenders.ullswaterinvestments.com/data/it/italy.json")
    today = date.today().isoformat()
    ids = [x.strip() for x in os.environ.get("IT_IDS", "").split(",") if x.strip()]
    if ids:
        pick = [r for r in recs if r["id"] in ids]
    else:
        pick = [r for r in recs if r.get("ti") and (r.get("deadline") or "") >= today
                and not (FICHAS / r["id"] / "ficha.json").exists()]
        pick.sort(key=lambda r: -(r.get("value") or 0))
        pick = pick[:int(os.environ.get("IT_N", "5"))]
    WORK.mkdir(parents=True, exist_ok=True)
    out = []
    for r in pick:
        d = WORK / r["id"]
        d.mkdir(parents=True, exist_ok=True)
        urls = [r.get("docs")]
        try:
            det = get_json(f"{PVL}/api/v0/avvisi/{r['id']}")
            (d / "anac.txt").write_text("\n".join(flat(det.get("templates") or det)), encoding="utf-8")
            urls += re.findall(r'"documenti_di_gara_link": "([^"]+)"', json.dumps(det, ensure_ascii=False))
        except Exception as e:  # noqa: BLE001
            print(r["id"], "anac detail failed", e, flush=True)
        n = ted_number(r)
        if n:
            try:
                t = get_json("https://api.ted.europa.eu/v3/notices/search", {"query": f"publication-number={n}", "fields": TED_FIELDS, "limit": 1})
                notice = (t.get("notices") or [{}])[0]
                notice.pop("links", None)
                (d / "ted.txt").write_text("\n".join(flat(notice)), encoding="utf-8")
                for k in ("document-url-lot",):
                    v = notice.get(k)
                    urls += v if isinstance(v, list) else [v] if v else []
            except Exception as e:  # noqa: BLE001
                print(r["id"], "ted api failed", e, flush=True)
        (d / "record.json").write_text(json.dumps(r, ensure_ascii=False), encoding="utf-8")
        urls = [u for u in dict.fromkeys(u.strip() for u in urls if u and u.startswith("http"))]
        out.append({"id": r["id"], "urls": urls[:4]})
        print(r["id"], r["title"][:70], urls[:4], flush=True)
    (WORK / "jobs.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    print(len(out), "jobs", flush=True)


# ---------- step 3: read and write ----------

def p7m(body):
    """Signed file (CAdES .p7m, DER or base64): the document inside. No signature check, only the content."""
    with tempfile.TemporaryDirectory() as t:
        src, dst = Path(t) / "in.p7m", Path(t) / "out"
        for data, form in ((body, "DER"), (body, "PEM")):
            src.write_bytes(data)
            for cmd in (["openssl", "cms", "-verify", "-noverify", "-inform", form, "-in", str(src), "-out", str(dst)],
                        ["openssl", "smime", "-verify", "-noverify", "-inform", form, "-in", str(src), "-out", str(dst)]):
                if subprocess.run(cmd, capture_output=True).returncode == 0 and dst.exists() and dst.stat().st_size:
                    return dst.read_bytes()
    i = body.find(b"%PDF")  # last resort: an embedded PDF stored in one piece
    j = body.rfind(b"%%EOF")
    return body[i:j + 5] if i >= 0 and j > i else None


def read_any(body):
    if body[:4] != b"%PDF" and body[:2] != b"PK":
        inner = p7m(body)
        if inner:
            if inner[:4] != b"%PDF" and inner[:2] != b"PK":  # signed twice
                inner = p7m(inner) or inner
            body = inner
    return A.read_doc(body)


def code_for(name, counters):
    base = next((c for rx, c in DOC_CODE if re.search(rx, name, re.I)), "ANX")
    counters[base] = counters.get(base, 0) + 1
    return base if counters[base] == 1 else f"{base}{counters[base]}"


def gather(eid):
    d = WORK / eid
    rec = json.loads((d / "record.json").read_text(encoding="utf-8"))
    man = json.loads((d / "manifest.json").read_text(encoding="utf-8")) if (d / "manifest.json").exists() else {"files": [], "pages": []}
    idx = {"id": eid, "title": rec["title"], "buyer": rec.get("buyer"), "link": rec.get("docs") or rec["url"], "docs": [], "platform_pages": man.get("pages")}
    parts, counters = [], {}
    for name, code, label in (("anac.txt", "ANU", "Anuncio oficial en ANAC (Pubblicità Legale)"), ("ted.txt", "TED", "Anuncio en TED (Diario Oficial de la UE)")):
        if (d / name).exists() and (d / name).stat().st_size > 50:
            parts.append({"code": code, "file": name, "name": label, "pages": [(d / name).read_text(encoding="utf-8")]})
            idx["docs"].append({"file": name, "name": label, "uri": rec["url"] if code == "ANU" else rec.get("ted"), "type": "HTML", "codes": [code]})
    pg = (d / "page.txt").read_text(encoding="utf-8") if (d / "page.txt").exists() else ""
    if len(pg) > 400:
        parts.append({"code": "PIAT", "file": "page.txt", "name": "Página de la licitación en la plataforma", "pages": [pg[:150000]]})
    for x in man.get("files", []):
        body = (d / x["file"]).read_bytes()
        name = x.get("name") or x.get("label") or x["file"]
        doc = {"file": x["file"], "name": name, "uri": x["url"], "bytes": len(body), "type": "PDF firmado (.p7m)" if x["kind"] == "p7m" else x["kind"].upper()}
        for sub, pages in read_any(body):
            if not any(p.strip() for p in pages):
                continue
            code = code_for(name + " " + sub, counters)
            parts.append({"code": code, "file": x["file"], "name": name + (f" › {sub}" if sub else ""), "pages": pages})
            doc.setdefault("codes", []).append(code)
            if not sub:
                doc["pages"] = len(pages)
        idx["docs"].append(doc)
    return rec, idx, parts


IT_PROMPT = """

ESTA TANDA ES DE LICITACIONES DE ITALIA (no de España). Cambia lo siguiente respecto a lo anterior:
- La ley aplicable es el Codice dei contratti pubblici (d.lgs. 36/2023, con el correttivo d.lgs. 209/2024). No cites la LCSP. Usa los nombres italianos
  entre paréntesis la primera vez: disciplinare di gara (pliego de condiciones), capitolato (pliego técnico), offerta economicamente più vantaggiosa (OEPV),
  soccorso istruttorio, avvalimento, RTI (UTE), garanzia provvisoria/definitiva, DGUE, FVOE (expediente del operador en ANAC), MePA, CIG, RUP, ricorso al TAR.
- Los documentos están en italiano. La ficha se escribe en español de España, para empresas españolas y partners TI que miran Italia. title_official es el título literal italiano.
- Códigos de documento que verás en las marcas: ANU (anuncio ANAC), TED (anuncio europeo), PIAT (página de la plataforma), DISC (disciplinare), CAP (capitolato),
  BANDO, CONTR (esquema de contrato), ANX (otros). Cita con esos códigos y la página (ej. «DISC 12 · CAP 3»). ANU, TED y PIAT van sin página (ej. «ANU»).
- Si solo tienes el anuncio (no hay disciplinare ni capitolato), escribe la ficha con lo que dice el anuncio, deja claro en summary y en errors.advice que
  los pliegos están en la plataforma de la licitación y que hay que leerlos antes de ofertar, y no rellenes con suposiciones: «El anuncio no lo indica».
- crumbs: «Licitaciones › Italia › <nivel> › <Región>». place: «Ciudad (Región)». tags.level y tags.where en español. tags.funds: PNRR si lo hay.
- Si hay registro previo en la plataforma, alta en MePA o en un albo fornitori, dilo en «can» y en «faq».
- Recurso: ricorso al TAR (30 días) en lugar del recurso especial español.
- NO escribas «reglas»: responde solo {"ficha": {...}} (la calculadora de diagnóstico aún no existe para Italia).
"""


def system_prompt():
    s = A.system_prompt()
    s = s.replace("contratación pública española (LCSP 9/2017)", "contratación pública italiana (d.lgs. 36/2023) y española")
    a, b = s.find("ESTRUCTURA DE LAS REGLAS"), s.find("=== EJEMPLO: ficha.json")
    if a > 0 and b > a:
        s = s[:a] + s[b:]
    a, b = s.find("=== EJEMPLO: reglas.json"), s.find("SECCIÓN EXTRA «ti»")
    if a > 0 and b > a:
        s = s[:a] + s[b:]
    s = s.replace('{"ficha": {...}, "reglas": {...}}', '{"ficha": {...}}')
    s = s.replace("2) la «hoja de reglas del diagnóstico» que usa nuestra calculadora gratuita «¿puedes ganar esta licitación?».", "")
    return s + IT_PROMPT


def finish(f, eid, rec, idx, parts, cut):
    f["id"] = eid
    f["country"] = "it"
    f["reviewed"] = date.today().isoformat()
    f["official_url"] = rec["url"]
    f["platform_url"] = rec.get("docs")
    f["updated"] = rec.get("published")
    for k in ("published", "deadline"):
        try:
            date.fromisoformat(f.get(k) or "")
        except ValueError:
            f[k] = rec.get(k)
    f["deadline_time"] = f.get("deadline_time") or "12:00"
    file_of = {p["code"]: p for p in parts}
    docs = {}
    for k, v in (f.get("docs") or {}).items():
        if k in file_of:
            docs[k] = {"label": v.get("label", k) if isinstance(v, dict) else str(v), "file": file_of[k]["file"], "pages": len(file_of[k]["pages"])}
    for k, p in file_of.items():
        docs.setdefault(k, {"label": p["name"] or k, "file": p["file"], "pages": len(p["pages"])})
    f["docs"] = docs
    f["files"] = [{"name": x.get("name") or x["file"], "file": x["file"], "type": x.get("type", ""), "pages": x.get("pages"), "bytes": x.get("bytes") or 6000}
                  for x in idx["docs"]]
    f["only_notice"] = not any(p["code"] not in ("ANU", "TED", "PIAT") for p in parts)
    if cut:
        f["not_read"] = cut
    if isinstance(f.get("ti"), dict):
        A.ti_rules.adjust(f["ti"], rec["title"], rec.get("cpv") or [], rec.get("value"))
    return f


BI_PROMPT = ROOT / "tenders" / "bi" / "prompt_extract.md"  # same data schema as the IT panel of Spain (thread «panel BI»)
BI_OUT = ROOT / "tenders" / "bi" / "extract"
BI_IT_NOTE = """
CONTEXTO ITALIA: esta licitación es italiana (d.lgs. 36/2023, Codice dei contratti pubblici). Los documentos están en italiano:
disciplinare = pliego administrativo, capitolato = pliego técnico, CIG/CUP = códigos del contrato y del proyecto, MePA/Consip =
mercado electrónico estatal. Devuelve los valores en español y los nombres (productos, perfiles, criterios) tal como aparecen.
Los códigos de documento de las citas son los de este mensaje (ANU, TED, PIAT, DISC, CAP, BANDO, CONTR, ANX…).
"""


def bi_extract(client, system, msgs, out, eid, rec, parts, cut, usage_f):
    """Same conversation as the ficha, so the documents come from the model's cache (Emilio 30-11: one reading for
    the ficha and for the BI data): datos for the BI database, the full AI answer and the text read."""
    if os.environ.get("IT_BI", "yes") != "yes" or not BI_PROMPT.exists():
        return
    usage, t0 = {"model": A.MODEL}, time.time()
    ask = msgs[:1] + [{"role": "assistant", "content": out},
                      {"role": "user", "content": "Ahora, con LOS MISMOS DOCUMENTOS OFICIALES de arriba, olvida el formato de ficha y "
                       "sigue estas instrucciones nuevas:\n\n" + BI_PROMPT.read_text(encoding="utf-8") + BI_IT_NOTE + "\nDevuelve ahora el JSON."}]
    r = {"id": "it-" + eid, "pais": "IT", "id_origen": eid, "cig": rec.get("ref"), "titulo": rec.get("title"), "organismo": rec.get("buyer"),
         "docs": [{"code": p["code"], "name": p["name"], "pages": len(p["pages"])} for p in parts], "no_incluido": cut}
    try:
        raw, stop = A.call(client, system, ask, usage)
        t = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
        a, b = t.find("{"), t.rfind("}")
        try:
            d = json.loads(t[a:b + 1])
        except json.JSONDecodeError:
            import json_repair
            d = json_repair.loads(t[a:b + 1])
            r["reparado"] = True
        if isinstance(d, list):
            d = next((x for x in d if isinstance(x, dict)), {})
        r.update(datos=d, respuesta_bruta=raw, uso=dict(usage, usd=A.price(usage), segundos=round(time.time() - t0)))
    except Exception as e:  # noqa: BLE001
        r["error"] = f"{type(e).__name__}: {str(e)[:300]}"
    BI_OUT.mkdir(parents=True, exist_ok=True)
    (BI_OUT / f"it-{eid}.json").write_text(json.dumps(r, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    import gzip  # full text read, for the database (run artifact, not in git)
    tx = WORK / "bi_textos"
    tx.mkdir(exist_ok=True)
    (tx / f"it-{eid}.json.gz").write_bytes(gzip.compress(json.dumps(
        {"id": "it-" + eid, "pais": "IT", "docs": [{"code": p["code"], "name": p["name"], "pages": p["pages"]} for p in parts]}, ensure_ascii=False).encode()))
    usage_f["bi_usd"] = (r.get("uso") or {}).get("usd")
    print(eid, "BI", r.get("error") or "ok", usage_f["bi_usd"], "$", flush=True)


def process(client, system, eid):
    t0 = time.time()
    usage = {"model": A.MODEL, "effort": A.EFFORT}
    d = FICHAS / eid
    try:
        rec, idx, parts = gather(eid)
        if not parts:
            return {"id": eid, "status": "sin documentos ni anuncio"}
        text, cut, _ = A.doc_block(parts)
        usage.update(doc_chars=len(text), doc_pages=sum(len(p["pages"]) for p in parts), docs=len([x for x in idx["docs"] if x["file"] not in ("anac.txt", "ted.txt")]))
        meta = (f"Licitación italiana, anuncio ANAC {eid} (CIG {rec.get('ref')}). Título oficial: {rec['title']}. Órgano: {rec.get('buyer')}. "
                f"Nivel: {LEVEL_ES.get(rec.get('level'), 'Otros organismos')}. Región: {rec.get('region') or 'sin indicar'}. Ciudad: {rec.get('city') or ''}. "
                f"Plazo: {rec.get('deadline')}. Publicada: {rec.get('published')}. Importe: {rec.get('value')} €. Lotes: {rec.get('lots')}. "
                f"CPV: {', '.join(rec.get('cpv') or [])} ({'; '.join(rec.get('cpv_it') or [])}). Procedimiento: {rec.get('procedure')}. "
                f"Plataforma: {rec.get('docs')}. Fecha de hoy: {date.today().isoformat()}.")
        user = [{"type": "text", "text": "DOCUMENTOS OFICIALES:" + text, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": meta + "\nEscribe ahora el JSON {\"ficha\": …} de esta licitación."}]
        msgs = [{"role": "user", "content": user}]
        out, stop = A.call(client, system, msgs, usage)
        f, problems = None, []
        for rnd in range(2):
            try:
                try:
                    f = A.parse(out)["ficha"]
                except (ValueError, KeyError):  # DeepSeek sometimes drops a comma in long answers: mend it before asking again
                    import json_repair
                    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", out.strip())
                    j = json_repair.loads(t[t.find("{"):t.rfind("}") + 1])
                    j = next((x for x in j if isinstance(x, dict)), {}) if isinstance(j, list) else j
                    f = j["ficha"] if isinstance(j, dict) and "ficha" in j else j
                f = finish(f, eid, rec, idx, parts, cut)
                problems = A.check_ficha(f, idx)
            except Exception as e:  # noqa: BLE001
                f, problems = None, [f"el JSON no es válido ({e}; stop={stop})"]
            if not problems or rnd == 1:
                break
            print(eid, "repair:", problems, flush=True)
            msgs = msgs[:1] + [{"role": "assistant", "content": out},
                               {"role": "user", "content": "Corrige estos problemas y devuelve el JSON completo otra vez, igual de detallado:\n- " + "\n- ".join(problems)}]
            out, stop = A.call(client, system, msgs, usage)
        status = "ok" if f is not None and not problems else "error: " + "; ".join(problems)[:300]
        bi_extract(client, system, msgs[:1], out, eid, rec, parts, cut, usage)
        if status == "ok":
            d.mkdir(parents=True, exist_ok=True)
            (d / "ficha.json").write_text(json.dumps(f, ensure_ascii=False, indent=1), encoding="utf-8")
            (d / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
            R.main(d)
            (d / "ficha.html").unlink(missing_ok=True)
            if f.get("only_notice"):
                status = "ok (solo anuncio)"
        usage.update(cost_usd=round(A.price(usage) + (usage.get("bi_usd") or 0), 4), seconds=round(time.time() - t0), status=status, problems=problems, not_read=cut)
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
            per_m = lambda v: (lambda x: x if x >= 1e-3 else x * 1e6)(float(v or 0))  # noqa: E731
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
    client = client_for_model()
    system = system_prompt()
    with ThreadPoolExecutor(int(os.environ.get("FICHA_WORKERS", "4"))) as ex:
        res = list(ex.map(lambda i: process(client, system, i), ids))
    # Fluence limits how many requests the whole account runs at once (other jobs share it): 429 «protection_capacity».
    # Those tenders are tried again one by one, waiting between rounds, instead of being lost.
    busy = lambda r: any(k in str(r.get("status", "")) for k in ("429", "protection", "capacity"))  # noqa: E731
    for rnd in range(int(os.environ.get("IT_BUSY_ROUNDS", "6"))):
        again = [i for i, r in enumerate(res) if busy(r)]
        if not again:
            break
        print(f"Fluence busy: {len(again)} tenders again in 5 min (round {rnd + 1})", flush=True)
        time.sleep(300)
        for i in again:
            res[i] = process(client, system, ids[i])
    tot = sum(r.get("cost_usd") or 0 for r in res)
    ok = [r for r in res if str(r.get("status", "")).startswith("ok")]
    rep = {"date": date.today().isoformat(), "country": "it", "model": A.MODEL, "batch": A.BATCH, "tenders": len(res), "ok": len(ok),
           "only_notice": sum(1 for r in ok if "solo anuncio" in r["status"]), "cost_eur": round(tot * A.EUR_PER_USD, 2),
           "avg_cost_eur_per_ok": round(tot * A.EUR_PER_USD / max(len(ok), 1), 3), "results": res}
    out = ROOT / "tenders" / "fichas_batches"
    out.mkdir(exist_ok=True)
    (out / f"{date.today().isoformat()}_italia_{re.sub(r"[^A-Za-z0-9.-]+", "-", A.MODEL)}_{int(time.time())}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"## Fichas IA Italia: {len(ok)} de {len(res)} hechas ({rep['only_notice']} solo con el anuncio) · {A.MODEL}", "",
             f"Coste total: **{rep['cost_eur']} €** · media por ficha: **{rep['avg_cost_eur_per_ok']} €**", "",
             "| id | órgano | docs | págs. | € | estado |", "|---|---|---|---|---|---|"]
    for r in res:
        lines.append(f"| {r.get('id')} | {(r.get('buyer') or '')[:50]} | {r.get('docs', '')} | {r.get('doc_pages', '')} | "
                     f"{round((r.get('cost_usd') or 0) * A.EUR_PER_USD, 3)} | {r.get('status')} |")
    md = "\n".join(lines)
    print(md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(md + "\n")


if __name__ == "__main__":
    {"jobs": jobs, "fichas": fichas}[os.environ.get("IT_STEP", "jobs")]()
