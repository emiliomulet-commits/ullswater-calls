#!/usr/bin/env python3
"""BI of IT tenders 2026: detailed data of each tender read by the AI (DeepSeek via Fluence) from its official documents.

No ficha: one JSON per tender with technologies (product by product), services, profiles and rates, SLA, criteria,
solvency and, when the resolution / minutes are published, every bidder with its scores (prompt: tenders/bi/prompt_extract.md).

  python tools/bi_extract.py pick <db.sqlite> <n> <out ids.json>      varied sample from the official 2026 database
  python tools/bi_extract.py run <entries.json.gz> <ids.json> <shard> <shards>
  python tools/bi_extract.py pickall <db.sqlite> <out ids.json>   all 2026 tenders, awarded first, then by amount

Full run guards (env): BI_MAX_MINUTES (stop cleanly before the job limit), BI_BUDGET_USD (spend cap for this shard),
BI_COMMIT_EVERY (commit and push the results every N tenders, so a cancelled job loses little),
BI_CAP_EUR (hard cap on the TOTAL spend of the whole job, all rounds and shards, in euros; Emilio's rule for the
history reading: stop at 120 EUR). The $ to EUR conversion uses BI_EUR_USD (default 1.04, deliberately low so the
cap in $ is never above the cap in EUR). Each shard gets an equal slice of what is left, so all shards together
can never pass the cap; when it is reached the shard writes tenders/bi/tope_alcanzado.json and stops.

Writes tenders/bi/extract/<id>.json ({"datos": …, "uso": tokens and $, "docs": what was read, "checks": automatic checks}).
Reuses tools/ficha_ai.py for the document download (PLACSP WAF-proof), text by page and the Fluence call.
"""
import gzip
import json
import os
import subprocess
import random
import shutil
import re
import sqlite3
import sys
import time
import traceback
import xml.etree.ElementTree as ET
from pathlib import Path

os.environ.setdefault("FICHA_MODEL", "fluence:deepseek/deepseek-v4.1-flash")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import ficha_ai as FA  # noqa: E402
S = FA.S
_read_doc = FA.read_doc


def read_doc_html(body):
    """Some notices only carry GeneralDocument links that answer with an HTML page (the announcement itself, or a page
    from a regional platform): keep its visible text, so these tenders are not left as "no readable documents"."""
    r = _read_doc(body)
    if r or b"<html" not in body[:2000].lower():
        return r
    import html as H
    t = body.decode("utf-8", "replace")
    t = re.sub(r"(?is)<(script|style|head)\b.*?</\1>", " ", t)
    t = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", t)
    t = H.unescape(re.sub(r"<[^>]+>", " ", t))
    t = "\n".join(x.strip() for x in t.splitlines() if x.strip())
    return [("", [t])] if len(t) > 800 else []


FA.read_doc = read_doc_html
_pdf_pages = FA.pdf_pages


def pdf_pages_ocr(data):
    """Scanned PDFs (pages as images, no text layer): read them with OCR (tesseract, Spanish), first 40 pages."""
    pages = _pdf_pages(data)
    if sum(len(p.strip()) for p in pages) >= 60 * max(1, len(pages)) or not shutil.which("tesseract"):
        return pages
    import tempfile
    with tempfile.TemporaryDirectory() as t:
        (Path(t) / "d.pdf").write_bytes(data)
        subprocess.run(["pdftoppm", "-r", "200", "-l", "40", "-gray", "-png", str(Path(t) / "d.pdf"), str(Path(t) / "p")], capture_output=True)
        out = []
        for img in sorted(Path(t).glob("p-*.png")):
            r = subprocess.run(["tesseract", str(img), "-", "-l", "spa+cat+eng"], capture_output=True)
            out.append(r.stdout.decode("utf-8", "replace"))
    print("OCR:", len(out), "pages", sum(len(x) for x in out), "chars", flush=True)
    return out if sum(len(x.strip()) for x in out) > sum(len(x.strip()) for x in pages) else pages


FA.pdf_pages = pdf_pages_ocr
_get = S.get
_shown = []


def get_follow(url, *a, **k):
    """Many GeneralDocument links answer with a tiny HTML page (~244 bytes) that only redirects to the real file:
    follow meta refresh / JavaScript location / single link, up to 2 hops."""
    from urllib.parse import urljoin
    import html as H
    body, ctype, disp = _get(url, *a, **k)
    for _ in range(2):
        if len(body) > 4000 or b"<" not in body[:200] or body[:4] == b"%PDF":
            break
        txt = body.decode("utf-8", "replace")
        if "Request Rejected" in txt:  # PLACSP's firewall refuses the document: nothing to follow
            raise RuntimeError("PLACSP rechaza el documento")
        if len(_shown) < 3:
            _shown.append(1)
            print("short html:", url[-90:], "->", txt[:300].replace("\n", " "), flush=True)
        m = (re.search(r"(?i)url\s*=\s*['\"]?([^'\" >]+)", txt) or re.search(r"(?i)location(?:\.href)?\s*=\s*['\"]([^'\"]+)", txt)
             or re.search(r"(?i)href\s*=\s*['\"]([^'\"#]+)", txt))
        if not m:
            break
        nxt = urljoin(url, H.unescape(m.group(1)))
        if nxt == url:
            break
        url = nxt
        body, ctype, disp = _get(url, *a, **k)
    return body, ctype, disp


S.get = get_follow

OUT = ROOT / os.environ.get("BI_OUT", "tenders/bi/extract")  # BI_OUT=tenders/bi/extract_hist for the 2019-2025 history
PROMPT = (ROOT / "tenders" / "bi" / "prompt_extract.md").read_text(encoding="utf-8")
DOC_CHARS = int(os.environ.get("BI_DOC_CHARS", "230000"))  # ~100k tokens of documents
RES_CHARS = int(os.environ.get("BI_RES_CHARS", "70000"))    # of which results documents first
REGIONAL = ROOT / "tenders" / "bi" / "regional"  # page text + documents of tenders published on a regional platform (tools/bi_regional)
TEXTS = ROOT / "tenders" / "bi" / "textos"  # full text of every document read (gz, not in git: uploaded as a run artifact, then to Azure)
RX_TOC = re.compile(r"(\.{4,}|…{2,}|_{4,})\s*\d{1,3}\s*$")  # table of contents line: "3. Objeto ........ 12"
RX_PAGE = re.compile(r"^(p[aá]g(ina)?\.?\s*)?\d{1,4}(\s*(de|/)\s*\d{1,4})?$", re.I)
RX_RES = re.compile(r"acta|resoluci|adjudicaci|valoraci|evaluaci|informe t[eé]cnico|puntuaci|mesa de contrataci|formaliz|propuesta de adj|"
                    r"requerimiento|clasificaci[oó]n de (las )?ofertas", re.I)


def pick(db, n, out):
    """Varied sample: mostly tenders with a result (to test the winners' part), some open or in evaluation, all IT
    families, small and large, every region."""
    c = sqlite3.connect(db)
    rows = c.execute("SELECT id, estado_codigo, ti_familias, ti_senal, presupuesto_sin_iva, comunidad FROM licitacion").fetchall()
    rnd = random.Random(2026)
    rnd.shuffle(rows)
    want = {"RES": int(n * .35), "ADJ": int(n * .25), "EV": int(n * .15), "PUB": int(n * .15)}
    pickd, fam = [], {}
    for r in sorted(rows, key=lambda r: (r[3] != 3, rnd.random())):  # main IT CPV first
        if len(pickd) >= n:
            break
        st = r[1]
        f = (r[2] or "?").split(",")[0]
        if want.get(st, 0) > 0 and fam.get(f, 0) < n // 6:
            want[st] -= 1; fam[f] = fam.get(f, 0) + 1; pickd.append(r)
    for r in rows:  # top up: title-only signal (tech inside other contracts) and anything else
        if len(pickd) >= n:
            break
        if r not in pickd and (r[3] == 1 or len(pickd) >= n - 5):
            pickd.append(r)
    Path(out).write_text(json.dumps([r[0] for r in pickd]))
    print(f"{len(pickd)} picked:", {k: sum(1 for r in pickd if r[1] == k) for k in ("PUB", "EV", "ADJ", "RES", "ANUL", "PRE")})


def pickall(db, out):
    c = sqlite3.connect(db)
    rows = c.execute("SELECT id, estado_codigo, coalesce(presupuesto_sin_iva, valor_estimado, 0) FROM licitacion").fetchall()
    order = {"RES": 0, "ADJ": 0, "EV": 1, "PUB": 2}
    rows.sort(key=lambda r: (order.get(r[1], 3), -(r[2] or 0)))
    Path(out).write_text(json.dumps([r[0] for r in rows]))
    print(len(rows), "ids")


def prephist(months, out_entries, out_ids):
    """History reading: join the raw entries kept by bi-hist-raw.yml (e-*.json.gz, only AI candidates) into one entries file
    and list their ids, awarded first, then by amount (so if the spending cap stops the reading, the most useful are done)."""
    raw, meta = {}, {}
    for f in sorted(Path(months).rglob("e-*.json.gz")):
        for k, (u, x) in json.loads(gzip.decompress(f.read_bytes())).items():
            if u >= raw.get(k, ("", None))[0]:
                raw[k] = (u, x)
    for f in sorted(Path(months).rglob("m-*.json.gz")):
        for k, (u, r) in json.loads(gzip.decompress(f.read_bytes())).items():
            if k in raw and u >= meta.get(k, ("", None))[0]:
                lic = r["licitacion"]
                meta[k] = (u, lic.get("estado_codigo"), max(lic.get("presupuesto_sin_iva") or 0, lic.get("valor_estimado") or 0))
    order = {"RES": 0, "ADJ": 0, "EV": 1, "PUB": 2}
    keys = sorted(raw, key=lambda k: (order.get((meta.get(k) or ("", "", 0))[1], 3), -((meta.get(k) or ("", "", 0))[2] or 0)))
    Path(out_entries).write_bytes(gzip.compress(json.dumps({k.rsplit("/", 1)[-1]: raw[k][1] for k in keys}, ensure_ascii=False).encode()))
    Path(out_ids).write_text(json.dumps([k.rsplit("/", 1)[-1] for k in keys]))
    print(len(keys), "tenders for the AI reading")


def commit(msg):
    """Commit and push tenders/bi/extract (GitHub Actions), retrying on concurrent pushes."""
    cmds = 'git add %s; git add tenders/bi/tope_alcanzado.json tenders/bi/fluence_sin_saldo.json 2>/dev/null; (git commit -qm "%s" || true) && for i in 1 2 3 4 5 6; do git pull -q --rebase origin "$GITHUB_REF_NAME" && git push -q && break; sleep $((RANDOM %% 20 + 5)); done' % (OUT.relative_to(ROOT), msg)
    subprocess.run(["bash", "-c", cmds], cwd=ROOT, check=False)


def trim(pages):
    """Drop what repeats word for word on most pages (headers, footers, logos), page numbers and table of contents lines:
    no data, many tokens. Lines that differ in any number are kept, so table rows and amounts are never dropped."""
    rep = set()
    if len(pages) >= 4:
        from collections import Counter
        seen = Counter(ln for t in pages for ln in {x.strip() for x in t.splitlines() if len(x.strip()) >= 6})
        rep = {k for k, v in seen.items() if v >= max(3, 0.4 * len(pages))}
    return ["\n".join(x for x in t.splitlines()
                      if not (x.strip() and (x.strip() in rep or RX_TOC.search(x.strip()) or RX_PAGE.match(x.strip()))))
            for t in pages]


def block(parts):
    """Document text page by page: results documents first (short and the key to the winners), then PCAP, PPT, annexes."""
    def grp(p):
        if RX_RES.search(p["name"] or ""):
            return 0
        return 1 if p["code"].startswith("PCAP") else 2 if p["code"].startswith("PPT") else 3 if p["code"].startswith("ANX") else 4
    out, left, cut, res_left = [], DOC_CHARS, [], RES_CHARS
    for p in sorted(parts, key=grp):
        g = grp(p)
        out.append(f'\n\n===== DOCUMENTO {p["code"]}: {p["name"]} ({len(p["pages"])} páginas) =====\n')
        for i, t in enumerate(trim(p["pages"]), 1):
            t = re.sub(r"[ \t]{2,}", " ", t).strip()
            if not t:
                continue
            if len(t) > left or (g == 0 and len(t) > res_left):
                cut.append(f'{p["code"]} desde p.{i} de {len(p["pages"])}')
                out.append(f"\n[… resto de {p['code']} no incluido por tamaño …]\n")
                break
            out.append(f"\n--- [{p['code']} p.{i}] ---\n{t}")
            left -= len(t) + 20
            if g == 0:
                res_left -= len(t) + 20
    return "".join(out), cut, sum(1 for p in parts if grp(p) == 0)


def checks(d, official):
    """Automatic checks against the official data; never change the AI data, only flag."""
    out = []
    crit = [c for c in d.get("criterios") or [] if isinstance(c, dict) and isinstance(c.get("peso"), (int, float))]
    by_lot = {}
    for c in crit:
        by_lot.setdefault(c.get("lote") or "", 0)
        by_lot[c.get("lote") or ""] += c["peso"]
    for lot, s in by_lot.items():
        if abs(s - 100) > 1.5:
            out.append(f"pesos de criterios suman {s:g} (lote {lot or 'único'})")
    for k in ("tecnologias", "perfiles", "criterios"):
        sin = sum(1 for x in d.get(k) or [] if isinstance(x, dict) and not (x.get("cita") or {}).get("pag"))
        if sin:
            out.append(f"{sin} de {len(d.get(k) or [])} {k} sin cita")
    for p in d.get("perfiles") or []:
        t = p.get("tarifa_max_hora") if isinstance(p, dict) else None
        if isinstance(t, (int, float)) and not 8 <= t <= 250:
            out.append(f"tarifa extraña: {p.get('perfil')} {t} €/h")
    lic = official.get("licitadores_oficial")
    n_ai = len({(x.get("empresa") or "").lower() for x in (d.get("resultado") or {}).get("licitadores") or [] if isinstance(x, dict)})
    if lic and n_ai and n_ai > lic + 1:
        out.append(f"la IA ve {n_ai} licitadores; la Plataforma dice {lic} ofertas")
    return out


def official_of(cfs):
    tot = 0
    for r in [e for e in cfs if S.local(e.tag) == "TenderResult"]:
        try:
            tot = max(tot, int(float(S.first(r, "ReceivedTenderQuantity") or 0)))
        except ValueError:
            pass
    return {"licitadores_oficial": tot or None}


def one(eid, xml):
    entry = ET.fromstring(xml)
    cfs = next(e for e in entry if S.local(e.tag) == "ContractFolderStatus")
    ds = S.docs_of(cfs)
    t0 = time.time()
    reg = REGIONAL / f"{eid}.json.gz"
    pc = reg.exists() and json.loads(gzip.decompress(reg.read_bytes())).get("origen", "").startswith("PC")
    if pc:  # PLACSP rejects these from the cloud: the documents were downloaded from Emilio's PC (tools/bi_bloqueadas.py)
        pp = next((e for e in cfs if S.local(e.tag) == "ProcurementProject"), cfs)
        idx, parts = {"id": eid, "title": S.first(pp, "Name"), "buyer": S.buyer_of(cfs), "docs": []}, []
    else:
        idx, parts = FA.fetch(eid, entry, cfs, ds)
    if not parts and reg.exists():  # no documents on PLACSP: the regional platform's page and documents, read beforehand
        parts = json.loads(gzip.decompress(reg.read_bytes()))["docs"]
        idx["docs"] = [{"kind": "Regional", "name": p["name"], "file": None, "pages": len(p["pages"]), "codes": [p["code"]]} for p in parts]
        print(eid, "regional platform:", len(parts), "parts", flush=True)
    if parts:  # keep everything that was read, so nothing has to be downloaded or read again
        TEXTS.mkdir(parents=True, exist_ok=True)
        (TEXTS / f"{eid}.json.gz").write_bytes(gzip.compress(json.dumps(
            {"id": eid, "docs": [{"code": p["code"], "name": p["name"], "pages": p["pages"]} for p in parts]}, ensure_ascii=False).encode()))
    text, cut, nres = block(parts)
    usage = {}
    rec = {"id": eid, "docs": [{k: d.get(k) for k in ("kind", "name", "file", "pages", "codes", "error")} for d in idx["docs"]],
           "docs_resultado": nres, "no_incluido": cut, "caracteres": len(text),
           "caracteres_originales": sum(len(t) for p in parts for t in p["pages"])}
    if not parts:
        rec["error"] = ("documentos rechazados por PLACSP" if idx["docs"] and all(d.get("error") for d in idx["docs"])
                        else "sin documentos legibles")
        return rec
    head = f"LICITACIÓN {eid}: {idx['title']}\nORGANISMO: {idx['buyer']}\n"
    msgs = [{"role": "user", "content": head + text + "\n\nDevuelve ahora el JSON."}]
    raw, stop = FA.call(None, PROMPT, msgs, usage)
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    a, b = t.find("{"), t.rfind("}")
    try:
        d = json.loads(t[a:b + 1])
    except json.JSONDecodeError:
        import json_repair
        d = json_repair.loads(t[a:b + 1])
        rec["reparado"] = True
        rec["respuesta_bruta"] = raw
    if isinstance(d, list):  # json_repair sometimes wraps the object in a list
        d = next((x for x in d if isinstance(x, dict)), {})
    rec["datos"] = d
    rec["uso"] = dict(usage, usd=FA.price(usage), segundos=round(time.time() - t0))
    rec["checks"] = checks(d, official_of(cfs)) if isinstance(d, dict) else ["respuesta no es un objeto JSON"]
    return rec


def spent_total(ids_file):
    """$ already spent on the tenders of this list (every round and shard), from the saved results."""
    tot = 0.0
    for eid in json.loads(Path(ids_file).read_text()):
        f = OUT / f"{eid}.json"
        if f.exists():
            try:
                tot += (json.loads(f.read_text()).get("uso") or {}).get("usd") or 0
            except Exception:  # noqa: BLE001
                pass
    return tot


def stop_flag(cap_eur, total):
    f = ROOT / "tenders" / "bi" / "tope_alcanzado.json"
    f.write_text(json.dumps({"tope_eur": cap_eur, "gastado_usd": round(total, 3),
                             "fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())}))


def run(entries, ids_file, shard, shards):
    E = json.loads(gzip.decompress(Path(entries).read_bytes()))
    ids = [i for k, i in enumerate(json.loads(Path(ids_file).read_text())) if k % shards == shard]
    OUT.mkdir(parents=True, exist_ok=True)
    pace = int(os.environ.get("BI_PACE_SECONDS", "60"))
    stop_at = time.time() + 60 * float(os.environ.get("BI_MAX_MINUTES", "100000"))
    budget = float(os.environ.get("BI_BUDGET_USD", "1e9"))
    every = int(os.environ.get("BI_COMMIT_EVERY", "0"))
    cap_eur = float(os.environ.get("BI_CAP_EUR", "0") or 0)
    if cap_eur:
        cap_usd = cap_eur * float(os.environ.get("BI_EUR_USD", "1.04"))
        total = spent_total(ids_file)
        left = cap_usd - total
        budget = min(budget, max(0.0, left) / shards)
        print(f"tope total {cap_eur:.0f} EUR = {cap_usd:.2f} $; gastado hasta ahora {total:.3f} $; "
              f"queda {left:.3f} $; esta parte puede gastar {budget:.3f} $", flush=True)
        if left <= 0:
            stop_flag(cap_eur, total)
            return
    spent, done, worst = 0.0, 0, 0.05
    for n, eid in enumerate(ids, 1):
        f = OUT / f"{eid}.json"
        if f.exists():
            continue
        if cap_eur and spent + worst > budget:  # the next tender could pass the slice: stop before, never after
            stop_flag(cap_eur, spent_total(ids_file))
            print(f"stop: tope de gasto, spent {spent:.3f} $ on {done} tenders", flush=True)
            break
        if time.time() > stop_at or spent >= budget:
            print(f"stop: {'time' if time.time() > stop_at else 'budget'} reached, spent {spent:.3f} $ on {done} tenders", flush=True)
            break
        t0 = time.time()
        rec = None
        for attempt in range(3):  # Fluence's security check fails under load (protection_unavailable): wait and try again
            try:
                rec = one(eid, E[eid]) if eid in E else {"id": eid, "error": "entrada no encontrada"}
                break
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                rec = {"id": eid, "error": f"{type(e).__name__}: {str(e)[:300]}"}
                if attempt < 2:
                    time.sleep(180 * (attempt + 1))
        if rec.get("error") and ("insufficient_balance" in rec["error"] or "fluence 402" in rec["error"]):
            (ROOT / "tenders" / "bi" / "fluence_sin_saldo.json").write_text(json.dumps(
                {"fecha": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "error": rec["error"][:300]}))
            print(f"{eid}: Fluence sin saldo; se para y no se lanzan más rondas hasta recargar", flush=True)
            break
        if rec.get("error") and any(k in rec["error"] for k in ("protection_unavailable", "protection_capacity", " 429", " 502", " 503", "concurrency")):
            print(f"{eid}: Fluence did not answer, left for the next run", flush=True)
            continue
        f.write_text(json.dumps(rec, ensure_ascii=False, separators=(",", ":")))
        cost = (rec.get("uso") or {}).get("usd") or 0
        spent += cost
        worst = max(worst, cost)
        done += 1
        if every and done % every == 0:
            commit(f"BI: extracción IA, parte {shard} ({done})")
        d = rec.get("datos") if isinstance(rec.get("datos"), dict) else {}
        print(f"[{n}/{len(ids)}] {eid}: {rec.get('error') or 'ok'} tec={len(d.get('tecnologias') or [])} "
              f"perf={len(d.get('perfiles') or [])} lic={len((d.get('resultado') or {}).get('licitadores') or [])} "
              f"usd={(rec.get('uso') or {}).get('usd')} checks={rec.get('checks')}", flush=True)
        time.sleep(max(0, pace - (time.time() - t0)))


if __name__ == "__main__":
    if sys.argv[1] == "pick":
        pick(sys.argv[2], int(sys.argv[3]), sys.argv[4])
    elif sys.argv[1] == "pickall":
        pickall(sys.argv[2], sys.argv[3])
    elif sys.argv[1] == "prephist":
        prephist(sys.argv[2], sys.argv[3], sys.argv[4])
    else:
        run(sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]))
