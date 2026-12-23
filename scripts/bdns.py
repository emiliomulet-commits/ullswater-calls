#!/usr/bin/env python3
"""Spanish national and regional calls for companies from the BDNS
(Base de Datos Nacional de Subvenciones, public API of infosubvenciones.es).

Keeps only competitive calls (concurrencia competitiva) from State and regional
administrations, with purpose R&D&I, industry & energy, business & economy, trade/tourism/SMEs,
agri-food or employment, open or opening soon, for companies or legal entities. Writes site/data/spain.json.
Source: Sistema Nacional de Publicidad de Subvenciones y Ayudas Públicas (IGAE).
"""
import json
import re
import sys
import time
import urllib.parse
import urllib.request
from datetime import date, datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
API = "https://www.infosubvenciones.es/bdnstrans/api"
CACHE = ROOT / ".cache" / "bdns" / "details.json"
OUT = ROOT / "site" / "data" / "spain.json"
EXTRACTED = ROOT / "site" / "data" / "spain_x.json"
CLOSED = ROOT / "site" / "data" / "spain_closed.json"
FINALIDADES = {17: "R&D&I", 13: "Industry & energy",
               # Regional and State aid for companies that the BDNS files under other purposes (e.g. circular-economy
               # or SME competitiveness programmes registered as "otras actuaciones de carácter económico")
               18: "Business & economy", 14: "Trade, tourism & SMEs", 12: "Agri-food & fisheries", 6: "Employment"}
REFRESH_DAYS = 3  # re-read the details of a still-open call every 3 days
LOOKBACK = {17: 240, 13: 240, 18: 180, 14: 180, 12: 150, 6: 150}  # days back in the BDNS listing, per purpose
MAX_NEW_DETAILS = int(__import__("os").environ.get("BDNS_MAX_DETAILS", "1200"))  # detail requests per run (the first run fills the cache over a couple of days)
UA = {"User-Agent": "UllswaterCallsBot/1.0 (+https://calls.ullswaterinvestments.com)", "Accept": "application/json"}
LOOKBACK_DAYS = 240


def get(path, **params):
    url = f"{API}/{path}?{urllib.parse.urlencode(params)}"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=60) as r:
                return json.load(r)
        except Exception as e:
            if attempt == 3:
                raise
            time.sleep(4 * (attempt + 1))


def detail(d):
    """Extra official fields of a BDNS call for the PDF factsheet (empty values dropped)."""
    def clean(s):
        return re.sub(r"\s+", " ", str(s or "")).strip() if s not in (None, "None") else ""
    out = {
        "titleCo": clean(d.get("descripcionLeng")),
        "type": clean(d.get("tipoConvocatoria")),
        "instrument": "; ".join(clean(i.get("descripcion")) for i in (d.get("instrumentos") or [])).capitalize(),
        "finalidad": clean(d.get("descripcionFinalidad")),
        "sectors": [clean(s.get("descripcion")) for s in (d.get("sectores") or [])][:6],
        "regions": [clean(r.get("descripcion")) for r in (d.get("regiones") or [])][:6],
        "stateAid": clean(d.get("ayudaEstado")),
        "regulation": clean((d.get("reglamento") or {}).get("descripcion")),
        "objectives": [clean(o.get("descripcion")).capitalize() for o in (d.get("objetivos") or [])][:3],
        "basesTitle": clean(d.get("descripcionBasesReguladoras")),
        "basesUrl": clean(d.get("urlBasesReguladoras")),
        "startText": clean(d.get("textInicio")),
        "docs": [{"id": x.get("id"), "desc": clean(x.get("descripcion")), "name": clean(x.get("nombreFic")), "date": clean(x.get("datPublicacion"))}
                 for x in (d.get("documentos") or []) if x.get("id")][:8],
        "announcements": [{"url": clean(a.get("url")), "diario": clean(a.get("desDiarioOficial")).split(".")[0], "date": clean(a.get("datPublicacion"))}
                          for a in (d.get("anuncios") or []) if a.get("url")][:3],
    }
    return {k: v for k, v in out.items() if v}


MESES = {m: i % 12 + 1 for i, m in enumerate("enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre "
                                             "gener febrer març abril maig juny juliol agost setembre octubre novembre desembre".split())}


def pdate(s):
    if not s or s == "None":
        return None
    # free text of the BDNS form: "30.09.2026", "hasta el 9 de octubre de 2026 o hasta agotar el crédito"
    m = re.fullmatch(r"\s*(\d{1,2})[.-](\d{1,2})[.-](20\d\d)\.?\s*", s)
    if not m:
        w = re.findall(r"\b(\d{1,2}) (?:de |d')(\w+) (?:de |del )(20\d\d)\b", s.lower())
        if len(w) == 1 and w[0][1] in MESES:
            m = re.match(r"(\d+)-(\d+)-(\d+)", f"{w[0][0]}-{MESES[w[0][1]]}-{w[0][2]}")
    if m:
        try:
            return date(int(m[3]), int(m[2]), int(m[1]))
        except ValueError:
            return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y"):
        try:
            return datetime.strptime(s[:10], fmt).date()
        except ValueError:
            pass
    return None


def clean_url(s):
    """The BDNS form takes free text as the address of the electronic office ("PROCESA www.procesa.es", "INDUSTRIA.CAIB.ES",
    "Oficina Virtual de Tràmits"). Return a working https address, or None when there is none."""
    s = re.sub(r"\s+", " ", str(s or "")).strip()
    m = re.search(r"https?://[^\s,;]+", s, re.I)
    if m:
        return m.group(0)
    m = re.search(r"(?<![@\w.])((?:[a-z0-9-]+\.)+(?:es|eus|cat|gal|com|org|net|eu|info))(/[^\s,;]*)?(?![\w@])", s, re.I)
    return f"https://{m.group(1).lower()}{m.group(2) or ''}" if m else None


def clean_title(s):
    """Some bodies register the title before the order has a number and a date: "Resolución EMT/ /, de de , por la que se
    aprueba la convocatoria…". Drop that empty heading and start at what is being called."""
    s = re.sub(r"\s+", " ", s or "").strip()
    head = re.match(r"(?:resoluci[oó]n|orden|acuerdo|decreto)\b.{0,60}?,?\s*por (?:la|el) que se (?:aprueban?|abren?|convocan?|publican?|establecen?)\s+(?:(?:la|las|el|los)\s+)?", s, re.I)
    if head and re.search(r"/\s*[/,…]|…|\bde de\b|\bde/del\b", head.group(0)) and len(s) - head.end() > 20:
        rest = s[head.end():]
        return rest[:1].upper() + rest[1:]
    return s


def closed_by_text(listing, cache, today):
    """Calls without a closing date in the BDNS whose official text gives a deadline that has already passed.
    Without this they stayed "open" for months next to their own past deadline. The decision is kept in spain_closed.json
    with the document it was read from: if the body publishes a new text (an extension), the call comes back."""
    from bdns_extract import pick_doc, shape
    known = json.loads(CLOSED.read_text(encoding="utf-8")) if CLOSED.exists() else {}
    xs = json.loads(EXTRACTED.read_text(encoding="utf-8")) if EXTRACTED.exists() else {}
    out = {}
    for num in listing:
        d = cache.get(num)
        if not d or pdate(d.get("fechaFinSolicitud")) or pdate(d.get("textFin")):
            continue
        doc = (pick_doc(detail(d).get("docs")) or {}).get("id")
        x = xs.get(num) or {}
        plazos = (shape(x.get("data")) or {}).get("plazos") or {}
        end = pdate(plazos.get("solicitud_fin"))
        if doc and x.get("doc") == doc and end:
            # guard against a misread year: the deadline cannot be earlier than the call itself
            first = min([v for v in (pdate(d.get("fechaRecepcion")), pdate(d.get("fechaInicioSolicitud"))) if v] or [end])
            if first - timedelta(days=31) <= end < today:
                out[num] = {"end": end.isoformat(), "doc": doc}
        elif doc and known.get(num, {}).get("doc") == doc:
            out[num] = known[num]
    CLOSED.write_text(json.dumps(out, indent=0, sort_keys=True), encoding="utf-8")
    return out


def main():
    today = date.today()
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    listing = {}
    for fid in FINALIDADES:
        since = (today - timedelta(days=LOOKBACK.get(fid, LOOKBACK_DAYS))).strftime("%d/%m/%Y")
        page = 0
        while True:
            d = get("convocatorias/busqueda", page=page, pageSize=200, order="fechaRecepcion", direccion="desc",
                    finalidad=fid, fechaDesde=since, vpd="GE")
            for c in d.get("content", []):
                if c.get("nivel1") in ("ESTADO", "AUTONOMICA") and c["numeroConvocatoria"] not in listing:
                    listing[c["numeroConvocatoria"]] = (c, fid)
            if d.get("last", True) or page > 40:
                break
            page += 1
            time.sleep(0.5)
    print(f"Listing: {len(listing)} State/regional calls ({', '.join(FINALIDADES.values())})")

    fetched = 0
    # New calls first; known open calls are refreshed every few days (dates and documents can change)
    order = sorted(listing, key=lambda n: (n in cache, (cache.get(n) or {}).get("_fetched", "")))
    for num in order:
        cached = cache.get(num)
        if cached and (cached.get("_final") or cached.get("_fetched", "") >= (today - timedelta(days=REFRESH_DAYS)).isoformat()):
            continue
        if fetched >= MAX_NEW_DETAILS:
            break
        try:
            det = get("convocatorias", numConv=num, vpd="GE")
        except Exception as e:
            print(f"  detail {num} failed: {e}", file=sys.stderr)
            continue
        det["_fetched"] = today.isoformat()
        end = pdate(det.get("fechaFinSolicitud")) or pdate(det.get("textFin"))
        det["_final"] = bool(end and end < today)
        cache[num] = det
        fetched += 1
        time.sleep(0.35)
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    print(f"Fetched {fetched} new/updated details (cache {len(cache)})")

    closed = closed_by_text(listing, cache, today)
    out = []
    for num, (c, fid) in listing.items():
        d = cache.get(num)
        if not d or num in closed:
            continue
        tipo = (d.get("tipoConvocatoria") or "").lower()
        if "concurrencia competitiva" not in tipo:
            continue
        bens = " ".join(b.get("descripcion", "") for b in (d.get("tiposBeneficiarios") or [])).upper()
        if not re.search(r"PYME|PERSONAS JUR[IÍ]DICAS|EMPRESA|ENTIDADES", bens):
            continue  # skip calls only for individuals
        start = pdate(d.get("fechaInicioSolicitud")) or pdate(d.get("textInicio"))
        end = pdate(d.get("fechaFinSolicitud")) or pdate(d.get("textFin"))
        if end and end < today:
            continue
        is_open = d.get("abierto") in (True, "true", "True") or bool(start and start <= today and (not end or end >= today))
        if not is_open and not (start and start > today) and not end:
            continue
        org = d.get("organo") or {}
        try:
            budget = int(float(d.get("presupuestoTotal") or 0)) or None
        except (TypeError, ValueError):
            budget = None
        out.append({
            "id": num, "title": clean_title(d.get("descripcion") or c.get("descripcion")),
            "level": "State" if org.get("nivel1") == "ESTADO" else "Regional",
            "region": org.get("nivel2", "").title() if org.get("nivel1") != "ESTADO" else "Spain",
            "body": (org.get("nivel3") or org.get("nivel2") or "").title(),
            "purpose": FINALIDADES[fid], "open": is_open,
            "start": start.isoformat() if start else None, "end": end.isoformat() if end else None,
            "budget": budget, "beneficiaries": [b.get("descripcion", "").capitalize() for b in (d.get("tiposBeneficiarios") or [])][:3],
            "funds": [f.get("descripcion", "") for f in (d.get("fondos") or [])][:2], "mrr": d.get("mrr") in (True, "true", "True"),
            "url": clean_url(d.get("sedeElectronica")),
            "bdns": f"https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/{num}",
            "published": c.get("fechaRecepcion"),
            "detail": detail(d),  # used by scripts/fichas.py for the downloadable PDF factsheet
        })
    out.sort(key=lambda x: (not x["open"], x["end"] or "9999"))
    OUT.write_text(json.dumps({"updated": today.isoformat(), "calls": out,
                               "source": "Sistema Nacional de Publicidad de Subvenciones y Ayudas Públicas (BDNS), IGAE"}, ensure_ascii=False), encoding="utf-8")
    print(f"  closed by the deadline of their official text: {len(closed)}")
    print(f"Spain: {len(out)} competitive calls open or upcoming ({sum(1 for x in out if x['open'])} open)")


if __name__ == "__main__":
    main()
