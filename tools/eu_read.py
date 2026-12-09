#!/usr/bin/env python3
"""EU IT tenders: read the documents of each tender with DeepSeek (via Fluence) following the 10 reading guides.

  python tools/eu_read.py run tenders/eu/muestra50.json tenders/eu/lecturas      read every tender of the list
  EU_DRY=1 python tools/eu_read.py run …                                         only triage + text, no AI (token count)

Guides: tenders/eu/prompt_eu.md (system prompt, the same for every tender, so Fluence bills it at cache price).
Triage (Guide 3): forms, declarations, general contract conditions, health and safety, drawings… are never downloaded;
boilerplate sections of the tender specifications are cut by their heading; at most EU_MAX_TOKENS tokens per tender.
Spend cap: EU_CAP_USD in real dollars: tokens × EU_PRICES "in,out" ($ per million) × EU_COST_FACTOR, the ratio between what
Fluence charged and the list estimate measured on its usage panel (≈ 1.7 on 9-12-2026; Fluence does not return the cost).
Failed readings are not saved as readings: they are retried at the end of the run and, if they fail again, written to
<out>/_errores/<n>.json, so the next run tries them again.
Writes <out>/<n>.json: {"datos": AI answer, "uso": tokens and $, "docs": what was read or skipped, "checks": automatic checks}.
"""
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://ec.europa.eu/info/funding-tenders/opportunities/portal/screen/opportunities/tender-details/docs/"
MAX_TOK = int(os.environ.get("EU_MAX_TOKENS", "45000"))
RESERVE = 8000  # kept for price lists and inventories (Guide 11), read after the specifications
CAP = float(os.environ.get("EU_CAP_USD", "2"))
PIN, POUT = (float(x) for x in os.environ.get("EU_PRICES", "0.02,0.1581").split(","))
FACTOR = float(os.environ.get("EU_COST_FACTOR", "1"))  # real Fluence bill / list estimate (9-12 report, defect 2)
DRY = os.environ.get("EU_DRY") == "1"
VERSION = "v2.5.1"  # method version (tenders/eu/METODO.md); every reading records it

# Guide 3: documents never read (by F&T type or file name)
SKIP = re.compile(r"declaration|declaraci|honou?r|power of attorney|health and safety|house rul|holiday|letter of intent|checklist|"
                  r"check list|legal entit|financial identification|\bfif\b|\blef\b|guarantee|e-?submission|cover page|"
                  r"identification of the tenderer|standard contractual|general conditions|tender submission|subcontractor|"
                  r"joint tender|commitment|references? template|cv template|administrative data|tender form|"
                  r"overview of experience|data protection|privacy statement|non-disclosure|identification sheet|acceptance sheet|"
                  r"order form|statistical reporting|policy on coi|conflict of interest|safety (contractual )?clauses|environmental (clauses|management)|"
                  r"waste management|rules relating to access|access to (the )?site|radioprot|temporary deposit|regulation \d{3}|"
                  r"ingresso personale|varco doganale|duvri|clausole|sicurezza|d[ée]claration sur l.honneur|sant[ée] et s[ée]curit[ée]|"
                  r"arbeitsschutz|sicherheitsvorschriften|minutes information meeting", re.I)
NOEXT = re.compile(r"\.(dwg|db|jpg|jpeg|png|gif|7z|pc3|exe|msg)$", re.I)
CONTRACT = re.compile(r"draft (framework )?contract|draft service|model contract|contract annex|service level", re.I)
SPECIAL = re.compile(r"special conditions|part b special", re.I)
TECH_ANNEX = re.compile(r"annex|anexo|guideline|architecture|inventory|standard|policy|manual|glossary|baseline", re.I)


def priority(d):
    """Reading order of Guide 3 by file name and title; the F&T type only when the name says nothing (F&T often labels
    every file of a tender «Tender specifications»)."""
    name = (d["f"] + " " + (d.get("titulo") or "")).lower()
    p = _priority(name)
    if p < 5:
        return p
    t = _priority((d.get("tipo") or "").lower())
    return t if t in (2, 3) and "annex" not in name else 5


def _priority(n):
    n = re.sub(r"(after|following)\s+corrigendum\s*(no\.?|n°|nr\.?)?\s*\d*", " ", n)  # a new version of a document is not a corrigendum
    if re.search(r"corrigend|q&a|question(?!naire)|clarification|faq", n):
        return 0
    if re.search(r"invitation|letter", n):
        return 1
    if re.search(r"tender spec|specification|part a\b|terms of reference|\bt?tor\b|technical spec|cahier|statement of work", n):
        return 2
    if re.search(r"participation conditions|selection criteria|award criteria|statement of compliance|administrative[ _-]+(annex|part)|"
                 r"adm\.? ?part|part[ _-]?1\b|capitolato|cahier des clauses administratives", n):
        return 2.5
    if re.search(r"price|financial offer|costing|budget breakdown|list of assets|inventory|bill of (materials|quantities)|equipment list|"
                 r"technical requirements|requirements table|technical offer|financial table", n):
        return 3
    if re.search(r"evaluation grid|part c", n):
        return 3
    if SPECIAL.search(n):
        return 4
    return 5


def triage(docs):
    keep, skipped = [], []
    for d in docs:
        n = d["f"] + " " + (d.get("tipo") or "") + " " + (d.get("titulo") or "")
        if d.get("obsoleto"):
            skipped.append((d["f"], "obsoleto"))
        elif NOEXT.search(d["f"]) or SKIP.search(n) or (d.get("tipo") or "").lower().startswith("declaration"):
            skipped.append((d["f"], "plantilla"))
        elif CONTRACT.search(n) and not SPECIAL.search(n):
            skipped.append((d["f"], "contrato_tipo"))
        else:
            keep.append(d)
    keep.sort(key=priority)
    return keep, skipped


def fetch(ft_id, fname):
    url = BASE + (f"etender/{ft_id}/" if ft_id.isdigit() else f"{ft_id}/") + urllib.parse.quote(fname)
    for attempt in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"}), timeout=120) as r:
                return r.read()
        except Exception as e:  # noqa: BLE001
            print("  descarga fallida", attempt, fname[:60], type(e).__name__, flush=True)
            time.sleep(5)
    return None


def to_text(fname, data):
    ext = fname.lower().rsplit(".", 1)[-1]
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / ("f." + ext)
        p.write_bytes(data)
        try:
            if ext == "pdf":
                return subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True, text=True, timeout=180).stdout
            if ext == "docx":
                import docx
                d = docx.Document(str(p))
                out = [x.text for x in d.paragraphs]
                for tb in d.tables:
                    for row in tb.rows:
                        out.append(" | ".join(c.text.strip() for c in row.cells))
                return "\n".join(out)
            if ext in ("xlsx", "xlsm"):
                import openpyxl
                wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
                out = []
                for ws in wb.worksheets:
                    out.append(f"## {ws.title}")
                    for row in ws.iter_rows(values_only=True):
                        if any(c not in (None, "") for c in row):
                            out.append(" | ".join("" if c is None else str(c) for c in row))
                return "\n".join(out)
            if ext in ("doc", "rtf") and not shutil.which("soffice") and shutil.which("catdoc"):
                return subprocess.run(["catdoc", "-w", str(p)], capture_output=True, text=True, timeout=180).stdout
            if ext == "xls" and not shutil.which("soffice") and shutil.which("xls2csv"):
                return subprocess.run(["xls2csv", str(p)], capture_output=True, text=True, timeout=180).stdout
            if ext in ("doc", "rtf", "odt", "xls", "ods"):
                subprocess.run(["soffice", "--headless", "--convert-to", "txt:Text", "--outdir", t, str(p)], capture_output=True, timeout=180)
                q = Path(t) / "f.txt"
                return q.read_text(errors="ignore") if q.exists() else ""
        except Exception as e:  # noqa: BLE001
            print("  texto fallido", fname[:60], type(e).__name__, flush=True)
    return ""


HEAD = re.compile(r"^\s*((\d{1,2}(\.\d{1,2}){0,3})\.?|[IVX]{1,4}\.|annex \w+)\s+(\S.{2,90})$", re.I)
BOIL = re.compile(r"exclusion|legal and regulatory|joint tender|form and content|verification of non|data protection|personal data|"
                  r"how to submit|submission of tender|e-?submission|opening of tenders|contacts? between|confidentiality|"
                  r"code of conduct|conflict of interest|tidiness|asbestos|first aid|accident|protective|safety rules|"
                  r"general information on tendering|agreements on public procurement|liability|insurance|guarantee|"
                  r"anti-fraud|checks and audit|termination|force majeure|applicable law|invoic|payment|visibility|"
                  r"intellectual property|documents to be provided|structure and content|content of the tender|"
                  r"site visit|indicative timetable|timetable of the procedure|evidence", re.I)


def cut(text):
    """Drop the boilerplate sections of the EU model tender specifications by their heading (Guide 3)."""
    out, keep = [], True
    for line in text.splitlines():
        m = HEAD.match(line)
        if m and len(line.strip()) < 100 and not re.search(r"\.{5,}", line):
            keep = not BOIL.search(m.group(4))
        if keep:
            out.append(line)
    t = "\n".join(out)
    t = re.sub(r"[ \t]{2,}", " ", t)
    return re.sub(r"\n{3,}", "\n\n", t)


KEYSEC = re.compile(r"selection|economic and financial|technical and professional|award|evaluation|value|volume|budget|duration|"
                    r"lots?\b|subject|scope|purpose|profiles?|technical specification|requirements|price|deliverables|place of", re.I)


def smart_cut(text, cap_tokens):
    """Over the cap: keep the key sections first (selection, award, value, duration, lots, scope, profiles, requirements),
    then the rest in reading order, so a long specification never loses its selection criteria at the end."""
    if len(text) <= cap_tokens * 4:
        return text
    secs, cur, head = [], [], ""
    for line in text.splitlines():
        m = HEAD.match(line)
        if m and len(line.strip()) < 100 and not re.search(r"\.{5,}", line):
            secs.append((head, "\n".join(cur)))
            cur, head = [], m.group(4)
        cur.append(line)
    secs.append((head, "\n".join(cur)))
    order = [i for i, (h, _) in enumerate(secs) if KEYSEC.search(h)] + [i for i, (h, _) in enumerate(secs) if not KEYSEC.search(h)]
    keep, size = set(), 0
    for i in order:
        L = len(secs[i][1])
        if size + L > cap_tokens * 4:
            continue
        keep.add(i)
        size += L
    return "\n".join(secs[i][1] for i in sorted(keep))


def tokens(s):
    return len(s) // 4


def expand(entry, d):
    """A document of the list: (name, bytes) pairs; a ZIP is opened and its members go through the same triage."""
    data = fetch(entry["ft_id"], d["f"])
    if not data:
        return None
    if d["f"].lower().endswith(".zip"):
        import io
        import zipfile
        try:
            z = zipfile.ZipFile(io.BytesIO(data))
        except zipfile.BadZipFile:
            return []
        out = []
        for m in z.namelist():
            if m.endswith("/") or NOEXT.search(m) or SKIP.search(m) or (CONTRACT.search(m) and not SPECIAL.search(m)):
                continue
            out.append((m.split("/")[-1], z.read(m)))
        out.sort(key=lambda x: priority({"f": x[0]}))
        return out
    return [(d["f"], data)]


def latest_versions(keep, skipped):
    """«Tender Specifications after corrigendum no 5» replaces nos 1-4 and the original: keep only the newest version."""
    def base(f):
        k = re.sub(r"^\d+_\d+_", "", f.lower())
        k = re.sub(r"[_\s-]*(after|following)?\s*corrigendum\s*(no\.?|n°|nr\.?)?\s*\d*|[_\s-]*(clean|updated|revised|final)\b|_v\d+|\.\w+$", "", k)
        return re.sub(r"[^a-z0-9]+", " ", k).strip()
    def num(f):
        m = re.search(r"corrigendum\s*(?:no\.?|n°|nr\.?)?\s*(\d+)", f, re.I)
        return int(m.group(1)) if m else 0
    best = {}
    for d in keep:
        if re.search(r"^(\d+_\d+_)?(EN-)?corrigendum|clarification|q&a|question", d["f"], re.I):
            continue  # corrigenda and clarifications are each their own document
        k = base(d["f"])
        if k not in best or num(d["f"]) > num(best[k]["f"]):
            best[k] = d
    out = []
    for d in keep:
        k = base(d["f"])
        if k in best and best[k] is not d:
            skipped.append((d["f"], "version_antigua"))
        else:
            out.append(d)
    return out


def lang_dupes(keep):
    """Same document published in several languages (EN-…, FR-…, _ENG_ / _FRA_): keep the English one."""
    def key(f):
        k = re.sub(r"^\d+_\d+_", "", f)
        k = re.sub(r"^(EN|FR|DE|IT|ES)-", "", k)
        return re.sub(r"_(ENG|FRA|DEU|ITA|SPA)_V\d+|\.\w+$", "", k).lower()
    seen, out = {}, []
    for d in keep:
        k = key(d["f"])
        en = bool(re.search(r"^(\d+_\d+_)?EN-|_ENG_", d["f"]))
        if k in seen:
            if en and not seen[k][1]:
                out[seen[k][0]] = d
                seen[k] = (seen[k][0], True)
            continue
        seen[k] = (len(out), en)
        out.append(d)
    return out


CAP_INVITATION = 1500  # v2: invitations yield 5 cited data per 10,000 tokens, half the specifications: read the start only
CAP_ANNEX = 1500       # v2: other annexes, table of contents and first pages
STAGE1_TOK = 2000      # v2: what the cheap classification reads
SCOPE = re.compile(r"subject|scope|purpose|object|description|background|context|introduction|overview|lots?\b", re.I)


def build(entry):
    keep, skipped = triage(entry["docs"])
    keep = lang_dupes(latest_versions(keep, skipped))
    parts, used, budget, hashes, scope_txt, all_txt = [], [], MAX_TOK, set(), [], []
    reserve = RESERVE if any(priority(d) == 3 for d in keep) else 0
    for d in keep:
        if priority(d) >= 3:
            reserve = 0
        if budget < 800:
            skipped.append((d["f"], "tope_tokens"))
            continue
        files = expand(entry, d)
        if files is None:
            skipped.append((d["f"], "no_descarga"))
            continue
        for fname, data in files:
            if budget - reserve < 800:
                skipped.append((fname, "tope_tokens"))
                continue
            txt = cut(to_text(fname, data))
            h = hash(re.sub(r"\s+", "", txt[:3000]))
            if len(txt.strip()) < 200:
                skipped.append((fname, "sin_texto"))
                continue
            if h in hashes:
                skipped.append((fname, "duplicado"))
                continue
            hashes.add(h)
            cap = budget - reserve
            pr = priority({"f": fname, "tipo": d.get("tipo")})
            if pr == 1:
                cap = min(cap, CAP_INVITATION)
            if pr >= 5 and TECH_ANNEX.search(fname) and not fname.lower().endswith((".xlsx", ".xls")):
                cap = min(cap, 2500)  # v2.1: technical annexes held 162 of the product rows with specs in v1.4; 1,500 cut them
            if pr in (2, 2.5):
                cap = min(cap, 20000)
            if pr == 3:
                cap = min(budget, 8000)  # price lists and inventories: whole, up to 8,000 tokens
            if pr in (1, 2):
                scope_txt.append(txt)
            all_txt.append(txt)
            t = smart_cut(txt, cap)
            code = f"D{len(used) + 1}"
            parts.append(f"=== {code} · {fname} · tipo F&T: {d.get('tipo')} ===\n{t}")
            used.append({"doc": code, "fichero": fname, "tipo": d.get("tipo"), "tokens": tokens(t), "recortado": len(t) < len(txt)})
            budget -= tokens(t)
    meta = {k: entry.get(k) for k in ("titulo", "comprador", "fecha", "cpv", "url", "valor_ted", "sistema_contratacion_ft")}  # TED numbers look like phone numbers to Fluence's privacy filter
    h = hints(all_txt)
    user = ("METADATOS (TED y portal F&T):\n" + json.dumps(meta, ensure_ascii=False) +
            ("\n\nPISTAS (frases encontradas por reglas en todos los documentos; compruébalas en los DOCUMENTOS):\n" +
             json.dumps(h, ensure_ascii=False) if h else "") +
            "\n\nDOCUMENTOS:\n\n" + "\n\n".join(parts) + "\n\nDevuelve el JSON.")
    return user, used, skipped, stage1_input(entry, scope_txt, all_txt), "\n".join(all_txt).lower()


ITSIG = re.compile(r"\b(web ?site|web platform|online platform|portal|database|data ?base|software|application development|"
                   r"it system|information system|helpdesk|service desk|hosting|cloud|server|network equipment|licen[cs]es?|"
                   r"cybersecurity|dashboard|mobile app|digital tool|e-learning platform|crm|erp)\b", re.I)


def it_signals(texts):
    """Rule-based IT signals over ALL the documents read, with one short context each, for the stage-1 classification."""
    seen, out = collections.Counter(), []
    for t in texts:
        for m in ITSIG.finditer(t):
            k = m.group(1).lower()
            seen[k] += 1
            if seen[k] == 1 and len(out) < 12:
                a = max(0, m.start() - 90)
                out.append(re.sub(r"\s+", " ", t[a:m.end() + 90]))
    return seen, out


HINTS = {
    "facturacion": re.compile(r"turnover[^.\n]{0,160}?(?:eur|€)\s?[\d][\d .,]*(?:\s?(?:million|m))?", re.I),
    "forma": re.compile(r"(?:framework contract|fwc)[^.\n]{0,120}(?:cascade|re-?opening of competition|mini-competition|single (?:contractor|economic operator)|one (?:contractor|economic operator)|several|multiple)[^.\n]{0,60}", re.I),
    "programa": re.compile(r"(?:horizon europe|digital europe|connecting europe|eu4health|erasmus\+|space programme|copernicus|galileo|european defence fund|ndici|global europe|ipa ?iii|instrument for pre-accession|life programme|single market programme|cosme|horizon 2020|isa2|fiscalis|customs programme)[^.\n]{0,80}", re.I),
}


def hints(texts):
    """Deterministic pointers found by rules in ALL documents (also those cut out of the reading), a few hundred tokens."""
    out = {}
    for k, rx in HINTS.items():
        seen = []
        for t in texts:
            for m in rx.finditer(re.sub(r"\s+", " ", t)):
                x = m.group(0).strip()
                if x not in seen:
                    seen.append(x)
                if len(seen) >= 4:
                    break
        if seen:
            out[k] = seen[:4]
    return out


def stage1_input(entry, texts, all_texts=()):
    """Title, F&T description and the scope sections of the invitation and specifications, about 2,000 tokens."""
    out, size = [], 0
    for t in texts:
        secs, cur, head = [], [], ""
        for line in t.splitlines():
            m = HEAD.match(line)
            if m and len(line.strip()) < 100 and not re.search(r"\.{5,}", line):
                secs.append((head, "\n".join(cur)))
                cur, head = [], m.group(4)
            cur.append(line)
        secs.append((head, "\n".join(cur)))
        for h, body in secs:
            if SCOPE.search(h) and size < STAGE1_TOK * 4:
                out.append(body[: STAGE1_TOK * 4 - size])
                size += len(out[-1])
    if size < 2000 and texts:
        out.append(texts[0][: STAGE1_TOK * 4 - size])
    meta = {k: entry.get(k) for k in ("titulo", "comprador", "cpv")}
    seen, ctx = it_signals(all_texts)
    sig = ", ".join(f"{k} ({v})" for k, v in seen.most_common(15)) or "ninguna"
    return (json.dumps(meta, ensure_ascii=False) + "\n\nDESCRIPCIÓN (portal F&T): " + (entry.get("descripcion_ft") or "-") +
            "\n\nINICIO DEL PLIEGO:\n" + "\n".join(out) + "\n\nSEÑALES TI EN TODOS LOS DOCUMENTOS (palabra y veces): " + sig +
            "\nCONTEXTOS:\n- " + "\n- ".join(ctx))


def conforms(d):
    """v2 answer: an object block with its summary (other blocks may be absent when the documents say nothing)."""
    return isinstance(d, dict) and isinstance(d.get("objeto"), dict) and bool(d["objeto"].get("es"))


def normalise(d):
    """Weights given in points (e.g. 220 quality + 100 price) are turned into percentages; 0 for unknown is dropped."""
    adj = (d or {}).get("adjudicacion") if isinstance(d, dict) else None
    if isinstance(adj, dict):
        pq, pp = adj.get("calidad"), adj.get("precio")
        if pq == 0 and pp in (0, None) or pp == 0 and pq is None:
            adj.pop("calidad", None)
            adj.pop("precio", None)
        elif isinstance(pq, (int, float)) and isinstance(pp, (int, float)) and pq + pp > 0 and abs(pq + pp - 100) > 0.5:
            adj["pesos_en_puntos"] = [pq, pp]
            adj["calidad"], adj["precio"] = round(100 * pq / (pq + pp), 1), round(100 * pp / (pq + pp), 1)


def checks(d):
    c = []
    if not isinstance(d, dict):
        return ["json_no_valido"]
    if (d.get("alcance") or {}).get("clase_ti") not in ("ti_nucleo", "ti_parcial", "estudio_digital", "no_ti"):
        c.append("clase_ti_invalida")
    adj = d.get("adjudicacion") or {}
    pq, pp = adj.get("calidad"), adj.get("precio")
    if isinstance(pq, (int, float)) and isinstance(pp, (int, float)) and abs(pq + pp - 100) > 0.5:
        c.append(f"pesos_no_suman_100 ({pq}+{pp})")
    v = d.get("valor") or {}
    if v.get("importe") and not v.get("c"):
        c.append("valor_sin_cita")
    for k in ("perfiles", "productos"):
        for x in d.get(k) or []:
            if isinstance(x, dict) and not x.get("c"):
                c.append(f"{k}_sin_cita")
                break
    return c


GENERIC = set("nas hdd ssd rack server servers servidor laptop notebook desktop monitor screen switch switches router firewall storage "
              "backup cable printer scanner tablet phone smartphone workstation licence license software platform system cloud "
              "database network wifi access point camera projector display microphone speaker headset docking station".split())


def guard_products(d, low):
    """Deterministic check of every product row against the documents: a brand that is not written is marked as inferred;
    a row whose brand and product are both absent is dropped (logged in "descartados")."""
    def present(w):
        w = re.sub(r"\s*\(.*?\)", "", str(w or "")).lower().strip()
        return len(w) < 3 or w in low or w.replace(" ", "") in low.replace(" ", "")
    keep, drop = [], []
    for p in d.get("productos") or []:
        if not isinstance(p, dict):
            continue
        fab, prod = p.get("fabricante"), str(p.get("producto") or "")
        parts_ok = any(present(x) for x in re.split(r"[,/]| - ", prod) if len(x.strip()) > 2) or (bool(p.get("modelo")) and present(p.get("modelo")))
        if fab and not present(fab):
            distinctive = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9+.-]{2,}", prod + " " + str(p.get("modelo") or ""))
                           if (any(c.isupper() for c in w[1:]) or w[0].isupper()) and w.lower() not in GENERIC and present(w)]
            if distinctive:
                p["inferido"] = True  # the product names the brand (SharePoint → Microsoft)
            elif parts_ok:
                p.pop("fabricante", None)  # generic product (a NAS, a server): the brand was guessed
                d.setdefault("descartados_por_control", []).append(f"marca {fab} quitada de {prod}")
            else:
                drop.append(f"{fab} / {prod}")
                continue
        if fab and str(fab).lower() == "microsoft" and re.fullmatch(r"(microsoft )?teams", prod.lower().strip()) and "microsoft teams" not in low and "ms teams" not in low:
            drop.append(f"{fab} / {prod}")
            continue
        keep.append(p)
    if drop:
        d["productos"] = keep
        d.setdefault("descartados_por_control", []).extend(drop)


def ask(FA, repair_json, system, user, usage):
    text, stop = FA.call(None, system, [{"role": "user", "content": user}], usage)
    try:
        return json.loads(text), stop, text
    except Exception:  # noqa: BLE001
        return json.loads(repair_json(text)), stop, text


VOTES = int(os.environ.get("EU_VOTES", "1"))
TIME_BUDGET_MIN = float(os.environ.get("EU_TIME_BUDGET_MIN", "100000"))


def run(list_path, out_dir, shard=0, shards=1):
    entries = [e for i, e in enumerate(json.load(open(list_path))) if i % shards == shard]
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    system = (ROOT / "tenders/eu/prompt_eu.md").read_text()
    system1 = (ROOT / "tenders/eu/prompt_eu_triaje.md").read_text()
    (out / "_errores").mkdir(exist_ok=True)

    def real_usd(u):  # readings before v2.5.1 kept only the list estimate: bring them to real dollars
        return u.get("usd", 0) if "factor_coste" in u else u.get("usd", 0) * FACTOR

    spent = sum(real_usd(json.load(open(p)).get("uso", {})) for p in out.glob("*.json")) / max(1, shards)  # each shard gets its share of the cap
    spent += sum(json.load(open(p)).get("uso", {}).get("usd", 0) for p in (out / "_errores").glob("*.json")) / max(1, shards)
    if not DRY:
        os.environ.setdefault("FICHA_MODEL", "fluence:deepseek/deepseek-v4.1-flash")
        sys.path.insert(0, str(ROOT / "tools"))
        import ficha_ai as FA
        from json_repair import repair_json
    t_start = time.time()
    queue, tries = list(entries), collections.Counter()
    while queue:
        e = queue.pop(0)
        if time.time() - t_start > TIME_BUDGET_MIN * 60:
            print(f"Tiempo agotado ({TIME_BUDGET_MIN} min): paro; la siguiente ejecución sigue donde quedó.", flush=True)
            break
        dest = out / f"{e['n']}.json"
        if dest.exists() and not DRY:
            continue
        if spent >= CAP / shards:
            print(f"Tope de gasto alcanzado ({spent:.3f} $ de {CAP} $): paro.", flush=True)
            break
        print(e["n"], (e.get("titulo") or "")[:80], flush=True)
        user, used, skipped, user1, low = build(e)
        rec = {"n": e["n"], "version_metodo": VERSION, "ft_id": e["ft_id"], "titulo": e.get("titulo"), "docs": used, "saltados": skipped,
               "tokens_entrada_est": tokens(system) + tokens(user), "tokens_etapa1_est": tokens(system1) + tokens(user1)}
        if DRY:
            print("  docs leídos", len(used), "saltados", len(skipped), "tokens", rec["tokens_entrada_est"], "etapa 1", rec["tokens_etapa1_est"], flush=True)
            (out / f"{e['n']}.dry.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1))
            continue
        usage1, usage2 = {}, {}
        t0 = time.time()
        try:
            votes = []
            for _ in range(VOTES):  # v2.4 tried three votes: no gain in stability (16 vs 15 of 100), so v2.5 goes back to one (EU_VOTES)
                a1, _, _ = ask(FA, repair_json, system1, user1, usage1)
                votes.append(a1 if isinstance(a1, dict) else {})  # ficha_ai adds each call's tokens to usage1
            classes = [str(v.get("clase_ti")) for v in votes]
            top, n = collections.Counter(classes).most_common(1)[0]
            ti_votes = sum(c in ("ti_nucleo", "ti_parcial", "dudoso") for c in classes)
            alcance = next(v for v in votes if str(v.get("clase_ti")) == top)
            alcance["votos"] = classes
            if 0 < ti_votes < len(classes):
                alcance["clase_ti"] = "dudoso"
            sig = len(re.findall(r"\b(web ?site|online platform|platform|database|software|information system|application)\b", low))
            if alcance.get("clase_ti") in ("no_ti", "estudio_digital") and sig >= 15:
                alcance["clase_etapa1"] = alcance["clase_ti"]
                alcance["clase_ti"] = "dudoso"  # v2.3: strong IT signals in the documents → read fully before discarding
            datos = {"alcance": alcance}
            stop = "etapa1"
            if alcance.get("clase_ti") in ("ti_nucleo", "ti_parcial", "dudoso"):
                if alcance.get("clase_ti") == "dudoso":
                    user = user.replace("METADATOS (TED y portal F&T):\n", 'METADATOS (TED y portal F&T):\n{"clase_dudosa": true}\n', 1)
                d2, stop, text = ask(FA, repair_json, system, user, usage2)
                if not conforms(d2):
                    usage2["reintento_esquema"] = 1
                    d2, stop, text = ask(FA, repair_json, system, user + "\n\nRespeta la PLANTILLA: claves y anidamiento exactos; "
                                         "objeto.es es obligatorio.", usage2)
                normalise(d2)
                if isinstance(d2, dict) and isinstance(d2.get("clase_ti"), dict):  # v2.1 bug: class answered as {"ti_nucleo": false, ...}
                    d2["clase_ti"] = next((k for k, v in d2["clase_ti"].items() if v is True), None)
                if isinstance(d2, dict) and alcance.get("clase_ti") == "dudoso":  # stage 2 settles the doubtful class with the full reading
                    alcance["clase_ti"] = d2.pop("clase_ti", None) or "ti_parcial"
                    alcance["resuelto_en_etapa2"] = True
                    alcance["frontera"] = True  # borderline: the class may change between readings; the extracted data still stands
                if isinstance(d2, dict):
                    guard_products(d2, low)
                    if alcance.get("clase_ti") not in ("ti_nucleo", "ti_parcial"):
                        d2.pop("perfiles", None)  # profiles only for IT tenders
                datos.update(d2 if isinstance(d2, dict) else {"error": "respuesta no es un objeto"})
        except Exception as ex:  # noqa: BLE001
            datos, stop = {"error": f"{type(ex).__name__}: {str(ex)[:300]}"}, "error"
        tin = usage1.get("input_tokens", 0) + usage2.get("input_tokens", 0)
        tout = usage1.get("output_tokens", 0) + usage2.get("output_tokens", 0)
        usd_list = tin / 1e6 * PIN + tout / 1e6 * POUT
        usd = usd_list * FACTOR
        spent += usd
        rec.update({"datos": datos, "checks": checks(datos), "uso": {"input_tokens": tin, "output_tokens": tout, "usd": round(usd, 5),
                    "usd_lista": round(usd_list, 5), "factor_coste": FACTOR, "reintentos_fluence": usage1.get("protection_retries", 0) + usage2.get("protection_retries", 0),
                    "razonamiento_chars": usage1.get("reasoning_chars", 0) + usage2.get("reasoning_chars", 0),
                    "etapa1": {"in": usage1.get("input_tokens", 0), "out": usage1.get("output_tokens", 0)},
                    "usd_fluence": round(usage1.get("usd_reported", 0) + usage2.get("usd_reported", 0), 6),
                    "cache_tokens": usage1.get("cache_read_input_tokens", 0) + usage2.get("cache_read_input_tokens", 0),
                    "segundos": round(time.time() - t0), "stop": stop, "modelo": os.environ.get("FICHA_MODEL")}})
        if stop == "error":  # defect 1: a failed reading is not a reading
            tries[e["n"]] += 1
            err = str(datos.get("error"))
            if " 402" in err or "insufficient" in err.lower() or "balance" in err.lower():
                (out / "_errores" / f"{e['n']}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1))
                print(f"  sin saldo en Fluence: paro ({err[:120]})", flush=True)
                break
            if tries[e["n"]] < 2:
                queue.append(e)  # try again at the end of this run
                print(f"  error, se reintenta al final: {err[:160]}", flush=True)
                continue
            (out / "_errores" / f"{e['n']}.json").write_text(json.dumps(rec, ensure_ascii=False, indent=1))
            print(f"  error otra vez: queda en _errores para la próxima ejecución", flush=True)
            continue
        (out / "_errores" / f"{e['n']}.json").unlink(missing_ok=True)
        dest.write_text(json.dumps(rec, ensure_ascii=False, indent=1))
        print(f"  {datos.get('alcance', {}).get('clase_ti')} in {tin} out {tout} {usd:.4f} $ · acumulado {spent:.3f} $ · checks {rec['checks']}", flush=True)
    print(f"Gasto real estimado de esta parte: {spent:.4f} $ (factor {FACTOR})", flush=True)


if __name__ == "__main__":
    if len(sys.argv) >= 4 and sys.argv[1] == "run":
        run(sys.argv[2], sys.argv[3], *(int(x) for x in sys.argv[4:6]))
    else:
        print(__doc__)
