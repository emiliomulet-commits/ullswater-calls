"""Spain section of tenders.ullswaterinvestments.com: public tenders by level of government (data: fetch_spain.py, PLACSP).

Pages (EN + ES):
  /es/espana/  and /spain/                    promo block (same layout as «Ayudas España» on www), levels, regions and the finder
  /es/espana/<nivel>/  and /spain/<level>/    one page per level: Estado, comunidades autónomas, diputaciones, comarcas, ayuntamientos
  /es/espana/<comunidad>/ and /spain/<region>/ one page per autonomous community (regional and local buyers)
Also spain_band(lang): the promo block for the home of this site. Tender titles stay in Spanish (official text).
"""
import json
import re
import shutil
import sys
import unicodedata
from datetime import date, timedelta
from html import escape
from pathlib import Path

FICHAS_DIR = Path(__file__).resolve().parent / "fichas"
FICHAS = sorted(d.name for d in FICHAS_DIR.glob("*") if (d / "ficha.json").exists() and (d / "ficha.pdf").exists()) if FICHAS_DIR.exists() else []
# temporary side-by-side tests asked by Emilio: the same tenders written by another AI model, at /es/espana/licitacion/<id>-<model>/
COMPARE_ROOT = FICHAS_DIR.parent / "fichas_compare"
COMPARE_SHOW = {}  # only these comparison folders become pages
COMPARE = sorted((d.name + "-" + m, d) for m in COMPARE_SHOW for d in (COMPARE_ROOT / m).glob("*") if (d / "ficha.json").exists())
FICHA_LBL = {"en": "Ullswater factsheet (ES)", "es": "Ficha Ullswater"}
EXT = {".zip": None, ".bin": ".xml"}  # PLACSP serves .odt annexes as zip and the DEUC as octet-stream


def ficha_path(i):
    return f"/es/espana/licitacion/{i}/"


FICHAS_HUB = "/es/espana/fichas/"
ORG_ID = "https://www.ullswaterinvestments.com/#org"
ORG = {"@type": "Organization", "@id": ORG_ID, "name": "Ullswater Investments", "url": "https://www.ullswaterinvestments.com/"}


def _eur(v):
    return f"{v:,.0f} €".replace(",", ".")


def ficha_meta(i, f=None):
    """Short facts of a ficha for the hub page, related links, JSON-LD and llms.txt."""
    f = f or json.loads((FICHAS_DIR / i / "ficha.json").read_text(encoding="utf-8"))
    secs = {x["key"]: x for x in f.get("sections", [])}
    lots = (secs.get("lots") or {}).get("lots") or []
    value = sum(x.get("fee") or 0 for x in lots) or None
    crit = (secs.get("win") or {}).get("criteria") or []
    closed = f.get("deadline", "9999") < date.today().isoformat()
    return dict(id=i, f=f, title=f["title"], headline=f.get("headline") or f["title"], lede=f.get("lede") or (f.get("summary") or [""])[0],
                buyer=f.get("buyer", ""), place=f.get("place", ""), deadline=f.get("deadline"), deadline_time=f.get("deadline_time"),
                published=f.get("published"), reviewed=f.get("reviewed") or f.get("updated"), value=value, lots=len(lots), tags=f.get("tags") or {},
                verdict=f.get("verdict") or {}, crit=crit, closed=closed, secs=secs, official=f.get("official_url"))


MES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def _fd(iso):
    try:
        d = date.fromisoformat(iso)
        return f"{d.day} de {MES[d.month - 1]} de {d.year}"
    except (TypeError, ValueError):
        return iso or ""


def _cut(s, n):
    s = _plain(s)
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def ficha_titles(metas):
    """Audit items 45 and 54: Google shows about 65 characters of a <title> and two fichas should not share one.
    The headline written for each ficha (median 60 characters) goes first, with «· Ficha de licitación» when it fits;
    if two fichas end up with the same title, the buyer is added. The h1 keeps the whole text."""
    def one(t, extra=""):
        t = _plain(t)
        if not extra and len(t) + 22 <= 65:
            return t + " · Ficha de licitación"
        room = 65 - len(extra)
        return (t if len(t) <= room else _cut(t, room - 1)) + extra
    out = {m["id"]: one(m["headline"]) for m in metas}
    seen = {}
    for k, t in out.items():
        seen.setdefault(t, []).append(k)
    by_id = {m["id"]: m for m in metas}
    for t, ks in seen.items():
        if len(ks) > 1:
            for k in ks:
                who = _cut(by_id[k]["buyer"], 28) or k
                out[k] = one(by_id[k]["headline"], " · " + who)
    return out

def _plain(s):
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", str(s or ""))).strip()


def ficha_faq(m):
    """Questions a company asks about a tender, answered with the text shown on the ficha (FAQPage for search engines and AI assistants)."""
    f, secs = m["f"], m["secs"]
    qa = []
    for x in f.get("faq") or []:  # AI fichas with FICHA_TI: questions written from the pliegos
        if isinstance(x, dict) and x.get("q") and x.get("a"):
            qa.append((_plain(x["q"]), _plain(x["a"])))
    if qa:
        return {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": "es",
                "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a[:1200]}} for q, a in qa]}
    if f.get("summary"):
        qa.append((f"¿Qué contrata {m['buyer']}?", " ".join(f["summary"][:2])))
    if m["value"]:
        qa.append(("¿Cuánto dinero tiene la licitación?", f"{_eur(m['value'])} sin IVA" + (f", en {m['lots']} lotes." if m["lots"] > 1 else ", lote único.")))
    if m["deadline"]:
        qa.append(("¿Hasta cuándo se pueden presentar ofertas?", f"Hasta el {_fd(m['deadline'])}" + (f" a las {m['deadline_time']} h" if m.get("deadline_time") else "") + "."
                   + (" El plazo ya ha terminado." if m["closed"] else "")))
    can = (secs.get("can") or {}).get("items") or []
    if can:
        qa.append(("¿Qué solvencia piden para presentarse?", " ".join(f"{_plain(x[0])}: {_plain(x[1])}" for x in can[:4])))
    if m["crit"]:
        qa.append(("¿Cómo se reparten los puntos?", "; ".join(f"{_plain(c['name'])}: {c['pts']:g} puntos ({_plain(c.get('kind'))})" for c in m["crit"]) + "."))
    v = m["verdict"]
    if v.get("text"):
        qa.append(("¿Merece la pena presentarse?", f"Oportunidad {v.get('opportunity')}, dificultad {v.get('difficulty')}. {_plain(v['text'])}"))
    return {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": "es",
            "mainEntity": [{"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a[:1200]}} for q, a in qa]}


def ficha_ld(m, base, diag_url=None):
    url = base + ficha_path(m["id"])
    pdf = base + f"/docs/es/{m['id']}/ficha-ullswater-{m['id']}.pdf"
    demand = {"@type": "Demand", "name": m["title"], "description": _plain(m["lede"]), "url": m["official"],
              "areaServed": {"@type": "Place", "name": m["place"]} if m["place"] else None,
              "availabilityStarts": m["published"], "availabilityEnds": m["deadline"], "validThrough": m["deadline"],
              "businessFunction": "http://purl.org/goodrelations/v1#Buy",
              "priceSpecification": {"@type": "PriceSpecification", "price": round(m["value"], 2), "priceCurrency": "EUR", "valueAddedTaxIncluded": False} if m["value"] else None,
              "category": m["tags"].get("sector")}
    buyer = {"@type": "GovernmentOrganization", "name": m["buyer"], "address": {"@type": "PostalAddress", "addressLocality": m["place"], "addressCountry": "ES"}}
    art = {"@context": "https://schema.org", "@type": "Article", "@id": url + "#ficha", "headline": m["headline"][:110], "name": m["title"],
           "alternativeHeadline": m["f"].get("title_official"), "description": _plain(m["lede"]), "inLanguage": "es", "url": url, "mainEntityOfPage": url,
           "datePublished": m["reviewed"], "dateModified": m["f"].get("updated") or m["reviewed"], "author": ORG, "publisher": ORG,
           "isBasedOn": m["official"], "about": [{k: v for k, v in demand.items() if v}, buyer],
           "keywords": ", ".join(x for x in ["licitación pública", m["tags"].get("contract"), m["tags"].get("sector"), m["tags"].get("level"), m["place"]] if x),
           "isAccessibleForFree": True, "image": "https://www.ullswaterinvestments.com/assets/og.png",
           "associatedMedia": {"@type": "MediaObject", "name": "Ficha en PDF", "contentUrl": pdf, "encodingFormat": "application/pdf"}}
    if diag_url:
        art["potentialAction"] = {"@type": "AssessAction", "name": "Diagnóstico gratuito: ¿puedes ganar esta licitación?", "target": base + diag_url}
    crumbs = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Licitaciones", "item": base + "/es/"},
        {"@type": "ListItem", "position": 2, "name": "España", "item": base + "/es/espana/"},
        {"@type": "ListItem", "position": 3, "name": "Fichas de licitaciones", "item": base + FICHAS_HUB},
        {"@type": "ListItem", "position": 4, "name": m["headline"], "item": url}]}
    return [art, crumbs, ficha_faq(m)]


DIAG = {}  # ficha id -> True when its free diagnosis page is published (rule sheet present and passes check.js)


def diag_ok(i):
    if i not in DIAG:
        sys.path.insert(0, str(FICHAS_DIR.parent / "diagnostico"))
        import diag_build as D
        DIAG[i] = bool(D.has_rules(FICHAS_DIR, i) and D.check(i, FICHAS_DIR))
    return DIAG[i]


def hub_card(m):
    v = m["verdict"]
    st = (f'<span class="fh-x">Cerrada el {_fd(m["deadline"])}</span>' if m["closed"] else f'<span class="fh-d">Cierra el {_fd(m["deadline"])}</span>')
    return (f'<article class="fh-c"><p class="fh-k">{escape(m["tags"].get("level") or "")} · {escape(m["place"])}</p>'
            f'<h3><a href="{ficha_path(m["id"])}">{escape(m["headline"])}</a></h3><p class="fh-l">{escape(_cut(m["lede"], 240))}</p>'
            f'<p class="fh-m">{st}' + (f' · <b>{_eur(m["value"])}</b> sin IVA' if m["value"] else "")
            + (f' · Oportunidad {escape(v.get("opportunity", ""))}' if v.get("opportunity") else "") + "</p>"
            f'<p class="fh-a"><a href="{ficha_path(m["id"])}">Ver ficha</a> · <a href="/docs/es/{m["id"]}/ficha-ullswater-{m["id"]}.pdf">PDF</a>'
            + ("" if m["closed"] or not diag_ok(m["id"]) else f' · <a href="{ficha_path(m["id"])}diagnostico/">Diagnóstico gratuito</a>') + "</p></article>")


HUB_CSS = (".fh-g{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:16px;margin:18px 0 30px}.fh-c{border:1px solid #e5e7eb;border-radius:12px;padding:16px 18px;background:#fff}"
           ".fh-c h3{margin:4px 0 8px;font-size:18px;line-height:1.3}.fh-c h3 a{color:#233567;text-decoration:none}.fh-c h3 a:hover{text-decoration:underline}"
           ".fh-k{margin:0;font-size:13px;color:#6b7280;text-transform:uppercase;letter-spacing:.03em}.fh-l{margin:0 0 10px;color:#374151;font-size:15px}"
           ".fh-m{margin:0 0 8px;font-size:14px;color:#374151}.fh-d{color:#0f766e;font-weight:600}.fh-x{color:#9ca3af;font-weight:600}.fh-a{margin:0;font-size:14px}"
           ".fx-closed{background:#f3f4f6;border-bottom:1px solid #d1d5db;padding:12px 16px;text-align:center;font-size:15px}"
           ".fx-rel{max-width:1100px;margin:0 auto;padding:10px 20px 34px}.fx-rel h2{font-size:20px}")


def related(m, metas, n=6):
    """Other fichas, open first, same sector or level first: internal links between fichas."""
    def score(o):
        return ((o["tags"].get("sector") == m["tags"].get("sector")) * 2 + (o["tags"].get("level") == m["tags"].get("level")) + (o["place"].split(",")[-1] == m["place"].split(",")[-1]), not o["closed"])
    others = sorted((o for o in metas if o["id"] != m["id"]), key=lambda o: (not o["closed"], score(o)), reverse=True)[:n]
    if not others:
        return ""
    return (f'<section class="fx-rel"><h2>Otras licitaciones analizadas por Ullswater</h2><div class="fh-g">' + "".join(hub_card(o) for o in others)
            + f'</div><p><a class="btn ghost" href="{FICHAS_HUB}">Ver todas las fichas de licitaciones</a></p></section>')


def fichas_llms(base):
    """Section of llms.txt listing every ficha (Spanish)."""
    if not FICHAS:
        return ""
    ms = sorted((ficha_meta(i) for i in FICHAS), key=lambda m: (m["closed"], m["deadline"] or ""))
    out = [f"\n## Fichas de licitaciones de España analizadas por Ullswater (en español)\n",
           f"Ullswater lee todos los pliegos oficiales (PCAP, PPT, anexos) de cada licitación y publica una ficha con lo que se contrata, cuánto vale, "
           f"qué solvencia piden, cómo se reparten los puntos, plazos, riesgos e incoherencias de los pliegos, citando documento y página. "
           f"Cada ficha tiene PDF, datos en JSON y un diagnóstico gratuito «¿puedes ganar esta licitación?».\n",
           f"- [Todas las fichas]({base}{FICHAS_HUB}) · [Texto completo de las fichas]({base}/llms-full.txt) · [Índice JSON]({base}/data/es/fichas/index.json)"]
    for m in ms:
        out.append(f"- [{m['headline']}]({base}{ficha_path(m['id'])}): {m['buyer']}, {m['place']}"
                   + (f", {_eur(m['value'])} sin IVA" if m["value"] else "") + f", {'cerrada' if m['closed'] else 'cierra'} el {m['deadline']}"
                   + f" · [Texto]({base}/docs/es/{m['id']}/ficha-ullswater-{m['id']}.md) · [JSON]({base}/data/es/fichas/{m['id']}.json) · [PDF]({base}/docs/es/{m['id']}/ficha-ullswater-{m['id']}.pdf)")
    return "\n".join(out) + "\n"


def fichas_llms_full(base, ids=None, full=False):
    """Plain-text version of the fichas, for AI assistants: short (facts, verdict, summary) for llms-full.txt,
    full (every section with citations) for the per-ficha .md file."""
    head = ("# Fichas de licitaciones públicas de España · Ullswater Investments\n\n"
            "> Fichas escritas por Ullswater Investments S.L. (asesores en financiación europea y licitaciones públicas, Madrid y Bruselas, "
            "https://www.ullswaterinvestments.com/) tras leer todos los documentos oficiales de cada licitación en la Plataforma de Contratación del Sector Público. "
            "Las referencias entre paréntesis citan documento y página del pliego. Orientativo: manda siempre el pliego oficial.\n")
    parts = [head] if not full else []
    for i in ids or FICHAS:
        m = ficha_meta(i)
        f = m["f"]
        t = [f"\n## {m['title']}\n", f"- Ficha: {base}{ficha_path(i)}", f"- Anuncio oficial: {m['official']}", f"- Órgano de contratación: {m['buyer']}" + (f" ({f.get('unit')})" if f.get("unit") else ""),
             f"- Lugar: {m['place']}", f"- Expediente: {f.get('ref')}", f"- Publicada: {m['published']} · Plazo de ofertas: {m['deadline']} {m.get('deadline_time') or ''}".rstrip()
             + (" (cerrada)" if m["closed"] else "")]
        if m["value"]:
            t.append(f"- Importe sin IVA: {_eur(m['value'])}" + (f" en {m['lots']} lotes" if m["lots"] > 1 else ""))
        t.append("- Etiquetas: " + "; ".join(f"{v}" for v in m["tags"].values() if v))
        v = m["verdict"]
        if v:
            t.append(f"\nValoración de Ullswater: oportunidad {v.get('opportunity')}, dificultad {v.get('difficulty')}. {_plain(v.get('text'))}")
        if f.get("summary"):
            t.append("\nResumen:\n" + "\n".join(f"- {_plain(x)}" for x in f["summary"]))
        if not full:
            t.append(f"\nFicha completa en texto: {base}/docs/es/{i}/ficha-ullswater-{i}.md")
        for sec in f.get("sections", []) if full else []:
            rows = []
            for it in sec.get("items") or []:
                rows.append(f"- {_plain(it[0])}: {_plain(it[1])}" + (f" ({_plain(it[2])})" if len(it) > 2 and it[2] else ""))
            for c in sec.get("criteria") or []:
                rows.append(f"- {_plain(c.get('name'))}: {c.get('pts', 0):g} puntos, {_plain(c.get('kind'))}. {_plain(c.get('how'))}")
            for lt in sec.get("lots") or []:
                rows.append(f"- Lote {lt.get('n')}: {_plain(lt.get('label'))}" + (f", {_eur(lt['fee'])}" if lt.get("fee") else ""))
            for g in sec.get("groups") or []:
                rows += [f"- {_plain(g.get('h'))} · {_plain(it[0])}: {_plain(it[1])}" for it in g.get("items") or []]
            if rows:
                t.append(f"\n### {sec.get('h')}\n" + "\n".join(rows))
        ti = f.get("ti") if full else None
        if isinstance(ti, dict):  # V-Valley: what a technology partner needs to know
            rows = [f"- Interés TI: {ti.get('score')}/100" + (f" (la IA dio {ti.get('score_ai')}; ajustada: {_plain(ti.get('score_note'))})" if ti.get("score_note") else ""),
                    f"- Categorías: {', '.join(ti.get('cats') or [])}", f"- Por qué: {_plain(ti.get('why'))}", f"- Parte TI: {_plain(ti.get('share'))}"]
            rows += [f"- Compra · {_plain(x[0])}: {_plain(x[1])}" + (f" ({_plain(x[2])})" if len(x) > 2 and x[2] else "") for x in ti.get("buys") or [] if isinstance(x, list) and len(x) >= 2]
            rows += [f"- Importe · {_plain(a.get('label'))}: " + (_eur(a["eur"]) if isinstance(a.get("eur"), (int, float)) else "sin cifra") + (" (estimación)" if a.get("estimate") else "")
                     + f". {_plain(a.get('text'))}" for a in ti.get("amounts") or [] if isinstance(a, dict)]
            if ti.get("brands_named"):
                rows.append("- Marcas que cita el pliego: " + ", ".join(map(_plain, ti["brands_named"])))
            if ti.get("brands_fit"):
                rows.append("- Fabricantes que podrían cumplir (orientativo): " + ", ".join(map(_plain, ti["brands_fit"])))
            rows += [f"- Requisito · {_plain(x[0])}: {_plain(x[1])}" + (f" ({_plain(x[2])})" if len(x) > 2 and x[2] else "") for x in ti.get("reqs") or [] if isinstance(x, list) and len(x) >= 2]
            rows += [f"- Cómo se gana la parte TI: {_plain(ti.get('win'))}", f"- Oportunidad para partners: {_plain(ti.get('partners'))}"]
            t.append("\n### Servicios TI, IA y digitales\n" + "\n".join(rows))
        if full and f.get("faq"):
            t.append("\n### Preguntas frecuentes\n" + "\n".join(f"\n**{_plain(x.get('q'))}**\n{_plain(x.get('a'))}" + (f" ({_plain(x.get('cite'))})" if x.get("cite") else "")
                                                         for x in f["faq"] if isinstance(x, dict) and x.get("q")))
        parts.append("\n".join(t) + "\n")
    return "".join(parts)

LEVELS = ["nacional", "autonomico", "diputacion", "comarca", "ayuntamiento", "otros"]
LV = {  # key: (EN label, ES label, EN slug, ES slug, EN short, ES short)
    "nacional": ("National (State administration)", "Estatales (Administración General del Estado)", "national", "estatales", "State", "Estatales"),
    "autonomico": ("Regional governments", "Autonómicas (comunidades autónomas)", "regional", "autonomicas", "Regional", "Autonómicas"),
    "diputacion": ("Provincial councils, cabildos and island councils", "Diputaciones, cabildos y consells insulars", "provincial", "diputaciones", "Provincial councils", "Diputaciones"),
    "comarca": ("County councils and associations of municipalities", "Consejos comarcales, comarcas y mancomunidades", "county", "comarcas", "County councils", "Comarcas"),
    "ayuntamiento": ("Town and city councils", "Ayuntamientos", "municipal", "ayuntamientos", "Town councils", "Ayuntamientos"),
    "otros": ("Other public bodies (universities, consortia, public companies)", "Otros organismos (universidades, consorcios, empresas públicas)", "other", "otros", "Other", "Otros"),
}
LV_LEAD = {
    "nacional": ("Ministries, State agencies, the Armed Forces, Adif, Aena, port authorities, river basin authorities and every other body of the State administration.",
                 "Ministerios, agencias estatales, Fuerzas Armadas, Adif, Aena, autoridades portuarias, confederaciones hidrográficas y el resto del sector público estatal."),
    "autonomico": ("Departments, health services, agencies and public companies of the 17 autonomous communities and of Ceuta and Melilla.",
                   "Consejerías, servicios de salud, agencias y empresas públicas de las 17 comunidades autónomas y de Ceuta y Melilla."),
    "diputacion": ("The 38 diputaciones provinciales and the 3 diputaciones forales, the cabildos of the Canary Islands and the consells insulars of the Balearic Islands.",
                   "Las diputaciones provinciales y forales, los cabildos insulares de Canarias y los consells insulars de Baleares, con sus organismos."),
    "comarca": ("Consells comarcals of Catalonia, comarcas of Aragón, mancomunidades and other groupings of municipalities.",
                "Consells comarcals de Cataluña, comarcas de Aragón, mancomunidades, cuadrillas y otras agrupaciones de municipios."),
    "ayuntamiento": ("Town and city councils and their municipal bodies and companies, in every province.",
                     "Ayuntamientos de toda España y sus organismos y empresas municipales."),
    "otros": ("Public universities, consortia, foundations and other public-sector bodies not attached to one level.",
              "Universidades públicas, consorcios, fundaciones y otras entidades del sector público."),
}
REGION_EN = {"Andalucía": "Andalusia", "Aragón": "Aragon", "Canarias": "Canary Islands", "Castilla y León": "Castile and León",
             "Castilla-La Mancha": "Castile-La Mancha", "Cataluña": "Catalonia", "Comunidad de Madrid": "Madrid", "Comunitat Valenciana": "Valencian Community",
             "Illes Balears": "Balearic Islands", "Navarra": "Navarre", "País Vasco": "Basque Country", "Región de Murcia": "Murcia"}
NAT = {"works": ("Works", "Obras"), "supplies": ("Supplies", "Suministros"), "services": ("Services", "Servicios"), "other": ("Other", "Otros")}
STATIC_CAP = 300
# The 10 tags every tender carries (level and place sit in the meta line; the rest in the tag row).
SIZE = [("s", 100_000), ("m", 1_000_000), ("l", 5_000_000), ("xl", None)]
TAG = {
    "size": {"s": ("Small (< €100k)", "Pequeño (< 100.000 €)"), "m": ("Medium (€100k–1M)", "Mediano (100.000 € – 1 M€)"),
             "l": ("Large (€1–5M)", "Grande (1–5 M€)"), "xl": ("Very large (> €5M)", "Muy grande (> 5 M€)")},
    "dl": {"7": ("Closes within 7 days", "Cierra en 7 días"), "15": ("Closes within 15 days", "Cierra en 15 días"),
           "30": ("Closes within 30 days", "Cierra en 30 días"), "later": ("Closes in over 30 days", "Cierra en más de 30 días")},
    "funds": {"ngeu": ("Next Generation EU", "Next Generation EU"), "eu": ("EU funds", "Fondos europeos"), "none": ("No EU funds", "Sin fondos europeos")},
    "lots": {"y": ("Split into lots", "Dividida en lotes"), "n": ("Single lot", "Lote único")},
    "award": {"price": ("Award: price only", "Adjudica solo por precio"), "quality": ("Award: price and quality", "Adjudica por precio y calidad")},
    "conc": ("Concession", "Concesión"),
}
FLAB = {"en": dict(f_size="Size", f_all_size="Any size", f_proc="Procedure", f_all_proc="Any procedure", f_funds="EU funds", f_all_funds="With or without",
                   f_lots="Lots", f_all_lots="With or without", f_award="Award", f_all_award="Any criteria", lots_n="{n} lots"),
        "es": dict(f_size="Tamaño", f_all_size="Cualquier tamaño", f_proc="Procedimiento", f_all_proc="Cualquier procedimiento", f_funds="Fondos UE", f_all_funds="Con o sin",
                   f_lots="Lotes", f_all_lots="Con o sin", f_award="Adjudicación", f_all_award="Cualquier criterio", lots_n="{n} lotes")}


def size_of(v):
    if not v:
        return ""
    return next(k for k, lim in SIZE if lim is None or v < lim)


def dl_band(iso):
    n = (date.fromisoformat(iso) - date.today()).days
    return "7" if n <= 7 else "15" if n <= 15 else "30" if n <= 30 else "later"


def tag_list(x, lang, money, cpv_label):
    """[(css, text)] for the tag row: value, size, contract, concession, sector, deadline, procedure, EU funds, lots, award."""
    i, t, out = (1 if lang == "es" else 0), S[lang], []
    if x.get("value"):
        out.append(("v", f'{t["value"]} <b>{money(x["value"])}</b>'))
        out.append(("sz", TAG["size"][size_of(x["value"])][i]))
    if x.get("nature"):
        out.append(("", NAT.get(x["nature"], ("", ""))[i]))
    if x.get("concession"):
        out.append(("", TAG["conc"][i]))
    cp = (x.get("cpv") or [""])[0]
    if cp and cpv_label(cp, lang):
        out.append(("", escape(cpv_label(cp, lang))))
    b = dl_band(x["deadline"])
    out.append(("dl" if b == "7" else "", TAG["dl"][b][i]))
    if x.get("procedure"):
        out.append(("", escape(x["procedure"])))
    if x.get("funds"):
        out.append(("eu" if x["funds"] != "none" else "", TAG["funds"][x["funds"]][i]))
    if "lots" in x:
        out.append(("", FLAB[lang]["lots_n"].format(n=x["lots"]) if x["lots"] > 1 else TAG["lots"]["n"][i]))
    if x.get("award"):
        out.append(("", TAG["award"][x["award"]][i]))
    return out

S = {
    "en": dict(
        home="/spain/", other="/es/espana/", tenders_home="/", crumbs="All tenders", h_short="Spain",
        kicker="Public tenders in Spain", new="New",
        h1="Every open public tender in Spain, from the State to your town council",
        lead=("Every day we read the Public Sector Procurement Platform (PLACSP), which also gathers the regional platforms of Catalonia, the Basque Country, "
              "Madrid, Galicia, Andalusia, Navarre and La Rioja, and publish every tender open for bids: State, regional governments, provincial councils, "
              "county councils and town councils, with deadline, buyer, value and a direct link to the official notice. Free."),
        s_open="tenders open today", s_nat="State tenders", s_aut="regional", s_loc="local (diputaciones, comarcas, ayuntamientos)", s_soon="closing in the next 7 days",
        cta="See the {n} open tenders →", cta2="By level of government", src="Source: Plataforma de Contratación del Sector Público (Ministry of Finance), incl. aggregated regional platforms · updated {d}",
        levels_h="Tenders by level of government", regions_h="Regional and local tenders by autonomous community", open_n="open",
        f_lvl="Level", f_all_lvl="All levels", f_reg="Region", f_all_reg="All of Spain", f_q="Search", f_qph="Keyword, buyer, town, CPV code, e.g. limpieza, software, Zaragoza…",
        f_nat="Contract", f_all_nat="All contracts", f_cpv="Sector (CPV)", f_all_cpv="All sectors", f_dl="Deadline", f_any="Any deadline",
        f_d=["Within 7 days", "Within 15 days", "Within 30 days"], f_val="Value", f_any_val="Any value",
        count="tenders match your filters", reset="Reset filters", more="Show more", loading="Loading tenders…",
        empty="No tenders match these filters. Try a broader keyword or another region.",
        deadline="Deadline", value="Value (excl. VAT)", portal="Official notice ↗", help="Bid with our support",
        lvl_h1="{l}: open public tenders in Spain", lvl_lead="{n} open tenders. {x} The ones closing first are listed below; use the finder for every filter.",
        reg_h1="Public tenders in {r}", reg_lead="{n} open tenders of the regional government and the local entities of {r} (diputaciones, comarcas and town councils). State tenders are listed apart.",
        open_finder="Open in the finder →", in_region="in", band_more="Every level of government",
        about_h="About this list",
        about=("Data from the open syndication service of the Plataforma de Contratación del Sector Público (Ministerio de Hacienda), which includes the contracting "
               "profiles hosted on the platform and the regional platforms that aggregate into it. Minor contracts are not included. Only tenders open for bids "
               "(status «en plazo») with a deadline still ahead are shown; the list is refreshed twice a day. The level of government is inferred from the "
               "buyer and its place in the platform's tree of contracting bodies. Always read the official notice and tender documents before bidding."),
        why_h="Bidding for Spanish public contracts with Ullswater",
        why=["<b>Bid / no-bid in 48 h.</b> We read the pliegos and tell you if it is worth bidding, what solvency you need and the risks.",
             "<b>Offer writing.</b> Technical proposal, award-criteria strategy, economic offer and the administrative envelope (DEUC, declarations).",
             "<b>UTE and subcontracting.</b> We find partners to reach the required solvency and set up joint bids."],
        title="Public tenders in Spain: {n} open tenders by level of government | Ullswater Investments",
        ask_ph="Ask the AI about Spanish public tenders, e.g. cleaning tenders of town councils in Aragón…",
        ask_q=["IT tenders of the State closing this month", "Cleaning tenders of town councils in Catalonia", "Works tenders of diputaciones above €1M", "How do I bid for a Spanish public tender?"],
    ),
    "es": dict(
        home="/es/espana/", other="/spain/", tenders_home="/es/", crumbs="Todas las licitaciones", h_short="España",
        kicker="Licitaciones públicas en España", new="Nuevo",
        h1="Todas las licitaciones públicas abiertas en España, del Estado a tu ayuntamiento",
        lead=("Cada día revisamos la Plataforma de Contratación del Sector Público (PLACSP), que agrega también las plataformas autonómicas de Cataluña, "
              "País Vasco, Madrid, Galicia, Andalucía, Navarra y La Rioja, y publicamos todas las licitaciones en plazo: Estado, comunidades autónomas, "
              "diputaciones, consejos comarcales y ayuntamientos, con plazo, órgano de contratación, importe y enlace directo al anuncio oficial. Gratis y en español."),
        s_open="licitaciones abiertas hoy", s_nat="licitaciones estatales", s_aut="autonómicas", s_loc="locales (diputaciones, comarcas, ayuntamientos)", s_soon="cierran en los próximos 7 días",
        cta="Ver las {n} licitaciones abiertas →", cta2="Por nivel de administración", src="Fuente: Plataforma de Contratación del Sector Público (Ministerio de Hacienda), con las plataformas autonómicas agregadas · actualizado el {d}",
        levels_h="Licitaciones por nivel de administración", regions_h="Licitaciones autonómicas y locales por comunidad autónoma", open_n="abiertas",
        f_lvl="Nivel", f_all_lvl="Todos los niveles", f_reg="Comunidad", f_all_reg="Toda España", f_q="Buscar", f_qph="Palabra clave, organismo, municipio, código CPV, p. ej. limpieza, software, Zaragoza…",
        f_nat="Contrato", f_all_nat="Todos los contratos", f_cpv="Sector (CPV)", f_all_cpv="Todos los sectores", f_dl="Plazo", f_any="Cualquier plazo",
        f_d=["En 7 días", "En 15 días", "En 30 días"], f_val="Importe", f_any_val="Cualquier importe",
        count="licitaciones con estos filtros", reset="Quitar filtros", more="Ver más", loading="Cargando licitaciones…",
        empty="Ninguna licitación con estos filtros. Prueba otra palabra u otra comunidad.",
        deadline="Plazo", value="Importe (sin IVA)", portal="Anuncio oficial ↗", help="Preséntate con nuestro apoyo",
        lvl_h1="Licitaciones {l}", lvl_lead="{n} licitaciones abiertas. {x} Abajo, las que cierran antes; usa el buscador para filtrar.",
        reg_h1="Licitaciones públicas en {r}", reg_lead="{n} licitaciones abiertas del gobierno autonómico y de las entidades locales de {r} (diputaciones, comarcas y ayuntamientos). Las del Estado se listan aparte.",
        open_finder="Abrir en el buscador →", in_region="en", band_more="Todos los niveles de la administración",
        about_h="Sobre este listado",
        about=("Datos del servicio abierto de sindicación de la Plataforma de Contratación del Sector Público (Ministerio de Hacienda), que incluye los perfiles "
               "de contratante alojados en la plataforma y las plataformas autonómicas que agregan sus datos en ella. No se incluyen contratos menores. Solo se "
               "muestran licitaciones en plazo con fecha límite por llegar; el listado se actualiza dos veces al día. El nivel de administración se deduce del "
               "órgano de contratación y de su lugar en el árbol de órganos de la plataforma. Lee siempre el anuncio oficial y los pliegos antes de presentarte."),
        why_h="Cómo te ayuda Ullswater a ganar contratos públicos en España",
        why=["<b>Decisión de presentarse en 48 h.</b> Leemos los pliegos y te decimos si merece la pena, qué solvencia necesitas y qué riesgos hay.",
             "<b>Redacción de la oferta.</b> Memoria técnica, estrategia ante los criterios de adjudicación, oferta económica y sobre administrativo (DEUC, declaraciones).",
             "<b>UTE y subcontratación.</b> Buscamos socios para alcanzar la solvencia exigida y montamos ofertas conjuntas."],
        title="Licitaciones públicas en España: {n} abiertas por nivel de administración | Ullswater Investments",
        ask_ph="Pregunta a la IA por licitaciones en España, p. ej. limpieza en ayuntamientos de Aragón…",
        ask_q=["Licitaciones de informática del Estado que cierran este mes", "Licitaciones de limpieza de ayuntamientos en Cataluña", "Obras de diputaciones de más de 1 millón", "¿Cómo me presento a una licitación pública?"],
    ),
}
LVL_H1_ES = {"nacional": "estatales (Administración General del Estado)", "autonomico": "de las comunidades autónomas",
             "diputacion": "de diputaciones, cabildos y consells insulars", "comarca": "de consejos comarcales, comarcas y mancomunidades",
             "ayuntamiento": "de ayuntamientos", "otros": "de otros organismos públicos"}

TI_HUB = "/es/espana/tecnologia/"
OBRAS_HUB = "/es/espana/obras/"
OBRAS_HOST = "licitacionesdeobra.ullswaterinvestments.com"
BOOK = "https://outlook.office.com/bookwithme/user/e458fce3fc324c73bf552650547cf141@ullswaterinvestments.com/meetingtype/nBIRMB9DAUGZ7TZQg15B-A2?anonymous"


def ti_count():
    """IT tenders we have read in full (fichas with the «Servicios TI, IA y digitales» section)."""
    n = 0
    for i in FICHAS:
        try:
            if isinstance(json.loads((FICHAS_DIR / i / "ficha.json").read_text(encoding="utf-8")).get("ti"), dict):
                n += 1
        except (OSError, ValueError):
            pass
    return n


def ti_promo(n, cta=True):
    """Paid «Licitaciones TI» service (Spanish only). In trial: open to everyone, no payment yet."""
    if not n:
        return ""
    feats = [("search", "Búsqueda especial de tecnología", f"Cada día separamos las licitaciones de servicios tecnológicos y las que incluyen productos informáticos. Ya hay <b>{n} analizadas a fondo</b>."),
             ("chat", "Consultoría gratuita", "Un consultor de Ullswater resuelve tus dudas sobre cualquier licitación, sin coste añadido."),
             ("check", "Diagnóstico «¿puedes ganar?»", "Revisamos requisitos, reparto de puntos y precio, y te decimos tus opciones reales."),
             ("doc", "Ayuda para preparar la oferta", "Te acompañamos con la documentación, la propuesta técnica y la oferta económica.")]
    ico = {"search": '<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>',
           "chat": '<path d="M21 12a8 8 0 0 1-11.6 7.1L4 20l1-4.6A8 8 0 1 1 21 12z"/>',
           "check": '<path d="M9 12l2 2 4-4"/><circle cx="12" cy="12" r="9"/>',
           "doc": '<path d="M14 3H6v18h12V7z"/><path d="M14 3v4h4M9 13h6M9 17h6"/>'}
    li = "".join(f'<li><svg viewBox="0 0 24 24" aria-hidden="true">{ico[k]}</svg><div><b>{h}</b><span>{x}</span></div></li>' for k, h, x in feats)
    tags = "".join(f"<span>{x}</span>" for x in ("Software", "Ordenadores y equipos", "Redes y comunicaciones", "Ciberseguridad", "Nube", "Inteligencia artificial", "Mantenimiento informático"))
    btns = ((f'<a class="tip-b1" href="{TI_HUB}">Ver las licitaciones de tecnología →</a>' if cta else "")
            + f'<a class="tip-b2" href="{BOOK}" target="_blank" rel="noopener">Reserva una reunión</a>')
    return (f'<section class="tip" id="servicio-ti" aria-labelledby="tip-h"><div class="wrap"><div class="tip-in">'
            f'<div class="tip-l"><p class="tip-k"><span>Nuevo servicio</span>Licitaciones de tecnología e informática</p>'
            f'<h2 id="tip-h">¿Tu empresa vende tecnología? Te encontramos las licitaciones públicas que son para ti</h2>'
            f'<p class="tip-lead">Entre las más de 8.000 licitaciones abiertas en España, seleccionamos las que piden servicios tecnológicos o incluyen productos informáticos, '
            f'las leemos enteras y te ayudamos a ganarlas.</p><div class="tip-tags">{tags}</div><ul class="tip-f">{li}</ul></div>'
            f'<aside class="tip-p"><p class="tip-ribbon">En pruebas · acceso abierto a todos</p><p class="tip-pl">Suscripción</p>'
            f'<p class="tip-price"><strong>90 €</strong><span>/ mes</span></p><p class="tip-pn">Incluye búsqueda especial, consultoría gratuita, diagnóstico y ayuda con la oferta.</p>'
            f'<p class="tip-free">Mientras dure la prueba puedes usarlo <b>gratis</b>, sin registrarte.</p>{btns}</aside>'
            f'</div></div></section>')


TI_CAT_SHORT = {"cloud": "Nube", "hw": "Equipos y servidores", "net": "Redes", "sec": "Ciberseguridad", "data": "Datos e IA", "sw": "Software",
                "dev": "Desarrollo digital", "ops": "Soporte TI", "cctv": "Videovigilancia"}
TI_SHOW = {}  # filled by build_ti_hub: {"big": [...], "soon": [...], "open": n}


def _eur_short(v):
    if not v:
        return "Importe en la ficha"
    if v >= 1e6:
        return f"{v / 1e6:,.1f} M€".replace(",", "X").replace(".", ",").replace("X", ".").replace(",0 M€", " M€")
    return f"{v:,.0f} €".replace(",", ".")


def _show_card(m):
    cats = [TI_CAT_SHORT[c] for c in ((m["f"].get("ti") or {}).get("cats") or []) if c in TI_CAT_SHORT][:2]
    d = date.fromisoformat(m["deadline"][:10])
    days = (d - date.today()).days
    when = "Cierra hoy" if days <= 0 else ("Cierra mañana" if days == 1 else f"Cierra en {days} días")
    return (f'<article class="tis-c"><a class="tis-a" href="{ficha_path(m["id"])}"><p class="tis-v">{_eur_short(m["value"])}<small>{" sin IVA" if m["value"] else ""}</small></p>'
            + (f'<p class="tis-cat">{"".join(f"<span>{escape(c)}</span>" for c in cats)}</p>' if cats else "")
            + f'<h3>{escape(_cut(m["headline"], 95))}</h3><p class="tis-b">{escape(_cut(m["buyer"], 70))}' + (f' · {escape(_cut(m["place"], 40))}' if m["place"] else "") + "</p>"
            f'<p class="tis-d{" soon" if days <= 7 else ""}">{when} · {_fd(m["deadline"])}</p><span class="tis-go">Ver ficha →</span></a></article>')


def ti_showcase():
    """Home (/es/) showcase: the 6 largest and the 6 closing first among the IT tenders we have read in full."""
    if not TI_SHOW.get("big"):
        return ""
    n = TI_SHOW["open"]
    rows = "".join(
        f'<input type="radio" name="tis-t" id="tis-{k}"{" checked" if k == "big" else ""}><label for="tis-{k}">{lab}</label>'
        for k, lab in (("big", "Las más grandes"), ("soon", "Cierran antes")))
    tracks = "".join(f'<div class="tis-tr" data-k="{k}"><button class="tis-n tis-p" type="button" aria-label="Anteriores">‹</button><div class="tis-row">{"".join(_show_card(m) for m in TI_SHOW[k])}</div>'
                     f'<button class="tis-n tis-x" type="button" aria-label="Siguientes">›</button></div>' for k in ("big", "soon"))
    return (f'<section class="tis" id="tecnologia"><div class="wrap"><div class="tis-h"><div><p class="tis-k"><span>Tecnología</span>Escaparate de licitaciones TI</p>'
            f'<h2>Licitaciones públicas de tecnología e informática</h2><p class="tis-l">Software, equipos, redes, ciberseguridad, nube e inteligencia artificial. '
            f'Cada una leída entera por Ullswater, con ficha, PDF y diagnóstico gratuito.</p></div>'
            f'<a class="tis-all" href="{TI_HUB}">Ver las {n} →</a></div>'
            f'<div class="tis-tabs">{rows}{tracks}</div>'
            f'<p class="tis-f"><b>Nuevo servicio:</b> búsqueda especial de licitaciones TI, consultoría y ayuda con la oferta · 90 €/mes, ahora gratis en pruebas. '
            f'<a href="/es/espana/#servicio-ti">Más información</a></p></div>'
            '<script>document.querySelectorAll(".tis-tr").forEach(function(t){var r=t.querySelector(".tis-row");'
            't.querySelector(".tis-p").onclick=function(){r.scrollBy({left:-r.clientWidth*0.9,behavior:"smooth"})};'
            't.querySelector(".tis-x").onclick=function(){r.scrollBy({left:r.clientWidth*0.9,behavior:"smooth"})}})</script></section>')


TIS_CSS = """.tis{background:#fff;border-top:4px solid #c9a646;border-bottom:1px solid #efe6d2}.tis .wrap{padding:40px 20px 34px}
.tis-h{display:flex;justify-content:space-between;align-items:flex-end;gap:24px;flex-wrap:wrap;margin:0 0 18px}
.tis-k{display:flex;align-items:center;gap:10px;margin:0 0 10px;font-size:13px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:#86681f}
.tis-k span{background:#0b1f3a;color:#e2c46b;border-radius:4px;padding:4px 9px;letter-spacing:.08em}
.tis h2{font-size:32px;line-height:1.2;color:var(--navy);margin:0 0 8px}.tis-l{margin:0;color:var(--muted);font-size:17px;max-width:760px}
.tis-all{background:#c9a646;color:#0b1f3a;font-weight:800;font-size:18px;border-radius:10px;padding:14px 24px;text-decoration:none;white-space:nowrap}.tis-all:hover,.tis-all:focus-visible{background:#0b1f3a;color:#fff}
.tis-tabs>input{position:absolute;opacity:0;pointer-events:none}.tis-tabs>label{display:inline-block;margin:0 8px 14px 0;padding:8px 16px;border:1px solid var(--line);border-radius:999px;cursor:pointer;font-weight:700;color:var(--navy);font-size:15px;background:#fff}
#tis-big:checked+label,#tis-soon:checked+label{background:#0b1f3a;border-color:#0b1f3a;color:#fff}#tis-big:focus-visible+label,#tis-soon:focus-visible+label{outline:2px solid #c9a646}
.tis-tr{display:none;position:relative}#tis-big:checked~.tis-tr[data-k=big],#tis-soon:checked~.tis-tr[data-k=soon]{display:block}
.tis-row{display:grid;grid-auto-flow:column;grid-auto-columns:calc((100% - 48px)/4);gap:16px;overflow-x:auto;scroll-snap-type:x mandatory;padding:4px 2px 12px;scrollbar-width:thin}
.tis-c{scroll-snap-align:start}.tis-a{display:flex;flex-direction:column;height:100%;box-sizing:border-box;background:linear-gradient(160deg,#0b1f3a,#1a3466);color:#fff;border-radius:14px;padding:18px 18px 16px;text-decoration:none;border:1px solid #0b1f3a;transition:transform .15s,box-shadow .15s}
.tis-a:hover,.tis-a:focus-visible{transform:translateY(-3px);box-shadow:0 12px 26px rgba(11,31,58,.28);border-color:#c9a646}
.tis-v{margin:0 0 8px;font-size:30px;font-weight:800;color:#e2c46b;line-height:1.1}.tis-v small{font-size:13px;font-weight:600;color:#c9d2e3}
.tis-cat{margin:0 0 8px;display:flex;flex-wrap:wrap;gap:6px}.tis-cat span{font-size:12px;border:1px solid rgba(226,196,107,.55);color:#f3e3b0;border-radius:999px;padding:2px 9px}
.tis-a h3{margin:0 0 8px;font-size:17px;line-height:1.3;color:#fff}.tis-b{margin:0 0 10px;font-size:14px;color:#c9d2e3;flex:1}
.tis-d{margin:0 0 10px;font-size:14px;font-weight:700;color:#9fe0c8}.tis-d.soon{color:#ffb38a}.tis-go{font-weight:800;color:#e2c46b;font-size:15px}
.tis-n{position:absolute;top:42%;z-index:2;width:42px;height:42px;border-radius:50%;border:2px solid #c9a646;background:#fff;color:#0b1f3a;font-size:26px;line-height:1;cursor:pointer;box-shadow:0 4px 12px rgba(0,0,0,.18)}
.tis-p{left:-20px}.tis-x{right:-20px}.tis-n:hover{background:#c9a646}
.tis-f{margin:14px 0 0;font-size:15px;color:var(--muted)}.tis-f b{color:var(--navy)}
@media(max-width:1100px){.tis-row{grid-auto-columns:calc((100% - 32px)/3)}}@media(max-width:820px){.tis-row{grid-auto-columns:calc((100% - 16px)/2)}}
@media(max-width:560px){.tis-row{grid-auto-columns:82%}.tis h2{font-size:25px}.tis-n{display:none}.tis-all{width:100%;text-align:center}}
"""


TI_CSS = """.tip{background:linear-gradient(135deg,#0b1f3a 0%,#16305c 60%,#0b1f3a 100%);color:#fff;border-top:4px solid #c9a646;border-bottom:4px solid #c9a646;position:relative;overflow:hidden}
.tip::before{content:"";position:absolute;right:-120px;top:-120px;width:420px;height:420px;border-radius:50%;background:radial-gradient(circle,rgba(201,166,70,.22),rgba(201,166,70,0) 70%)}
.tip .wrap{padding:46px 20px;position:relative}.tip-in{display:grid;grid-template-columns:1.6fr 1fr;gap:40px;align-items:center}
.tip-k{display:flex;flex-wrap:wrap;align-items:center;gap:10px;margin:0 0 14px;font-size:13px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:#e2c46b}
.tip-k span{background:#c9a646;color:#0b1f3a;border-radius:4px;padding:4px 9px;letter-spacing:.08em}
.tip h2{color:#fff;font-size:34px;line-height:1.18;margin:0 0 14px}.tip-lead{font-size:18px;color:#d7deeb;margin:0 0 16px;max-width:720px}
.tip-tags{display:flex;flex-wrap:wrap;gap:8px;margin:0 0 22px}.tip-tags span{border:1px solid rgba(226,196,107,.55);color:#f3e3b0;border-radius:999px;padding:5px 12px;font-size:14px}
.tip-f{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:14px}
.tip-f li{display:flex;gap:12px;background:rgba(255,255,255,.06);border:1px solid rgba(255,255,255,.14);border-radius:12px;padding:14px 16px}
.tip-f svg{flex:0 0 26px;width:26px;height:26px;fill:none;stroke:#e2c46b;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}
.tip-f b{display:block;color:#fff;font-size:16px;margin-bottom:3px}.tip-f span{display:block;color:#c9d2e3;font-size:14px;line-height:1.45}.tip-f span b{display:inline;color:#e2c46b;font-size:inherit}
.tip-p{background:#fff;color:#0b1f3a;border-radius:16px;padding:26px 26px 24px;text-align:center;box-shadow:0 18px 40px rgba(0,0,0,.35);border:2px solid #c9a646;position:relative}
.tip-ribbon{display:inline-block;margin:-40px 0 12px;background:#c9a646;color:#0b1f3a;font-weight:800;font-size:13px;letter-spacing:.06em;text-transform:uppercase;border-radius:999px;padding:7px 16px;box-shadow:0 6px 14px rgba(0,0,0,.25)}
.tip-pl{margin:0;font-size:14px;font-weight:700;letter-spacing:.1em;text-transform:uppercase;color:#8a6d1f}
.tip-price{margin:2px 0 6px;display:flex;justify-content:center;align-items:baseline;gap:6px}.tip-price strong{font-size:58px;line-height:1;color:#0b1f3a}.tip-price span{font-size:18px;color:#4b5563}
.tip-pn{margin:0 0 12px;font-size:15px;color:#4b5563}.tip-free{margin:0 0 18px;font-size:15px;background:#fff8e1;border:1px dashed #c9a646;border-radius:10px;padding:10px 12px;color:#5b4710}
.tip-b1,.tip-b2{display:block;border-radius:10px;padding:14px 18px;font-weight:700;font-size:17px;text-decoration:none;margin-top:10px}
.tip-b1{background:#c9a646;color:#0b1f3a}.tip-b1:hover,.tip-b1:focus-visible{background:#0b1f3a;color:#fff}
.tip-b2{border:2px solid #0b1f3a;color:#0b1f3a;background:#fff}.tip-b2:hover,.tip-b2:focus-visible{background:#0b1f3a;color:#fff}
.tip-t{display:flex;align-items:center;gap:12px;flex-wrap:wrap;background:#0b1f3a;color:#fff;border:2px solid #c9a646;border-radius:12px;padding:10px 16px;margin:0 0 22px;text-decoration:none;font-size:16px;box-shadow:0 6px 18px rgba(11,31,58,.18)}
.tip-t b{background:#c9a646;color:#0b1f3a;border-radius:4px;padding:3px 8px;font-size:12px;letter-spacing:.08em;text-transform:uppercase}.tip-t span{flex:1;min-width:220px}.tip-t strong{color:#e2c46b}.tip-t i{font-style:normal;font-weight:700;color:#e2c46b;white-space:nowrap}.tip-t:hover,.tip-t:focus-visible{background:#16305c}
@media(max-width:900px){.tip-ribbon{font-size:11px;padding:6px 12px}.tip-in{grid-template-columns:1fr;gap:34px}.tip h2{font-size:27px}.tip-f{grid-template-columns:1fr}.tip .wrap{padding:36px 16px}}
"""


CSS = """.call.es .more.fch{background:#c9a227;color:#0b1f3a;padding:5px 14px;border-radius:999px;text-decoration:none;font-weight:700}.call.es .more.fch:hover{background:#0b1f3a;color:#fff}.esp{background:#fbf8f1;border-bottom:1px solid #efe6d2}.esp .wrap{padding:44px 20px 34px}
.esp-k{font-size:13px;font-weight:700;letter-spacing:.12em;text-transform:uppercase;color:#86681f;margin:0 0 14px;display:flex;align-items:center;gap:10px}
.esp-new{background:var(--navy);color:#fff;border-radius:4px;padding:4px 9px;letter-spacing:.08em}
.esp-g{display:grid;grid-template-columns:1.35fr 1fr;gap:40px;align-items:center}.esp h1,.esp h2{font-size:38px;line-height:1.18;color:var(--navy);margin:0 0 16px}
.esp .sub{font-size:18px;color:var(--muted);margin:0 0 22px}.esp-st{list-style:none;margin:0;padding:0;display:grid;grid-template-columns:1fr 1fr;gap:14px}
.esp-st li{background:#fff;border:1px solid var(--line);border-radius:12px;padding:0}.esp-st a{display:block;padding:18px 20px;text-decoration:none;color:var(--muted);font-size:15px;line-height:1.3}
.esp-st strong{display:block;font-size:36px;line-height:1.1;color:var(--navy);margin-bottom:4px}.esp-st li.hl{border-color:#c9a646;background:#fffdf6}.esp-st li.hl strong{color:#8a6d1f}
.esp-st a:hover{box-shadow:inset 0 0 0 1px var(--navy);border-radius:12px}
.esp .actions{display:flex;gap:12px;flex-wrap:wrap}.esp .btn{padding:14px 24px;font-size:17px}.esp .btn.ghost{background:#fff}
.esp-rg{display:flex;flex-wrap:wrap;gap:10px;margin:26px 0 0}.esp-rg a{background:#fff;border:1px solid var(--line);border-radius:999px;padding:8px 15px;text-decoration:none;color:var(--navy);font-size:15px}
.esp-rg a b{margin-left:6px;color:#8a6d1f}.esp-rg a:hover{border-color:#c9a646}
.hero .esp-rg a{background:rgba(255,255,255,.07);border-color:rgba(255,255,255,.3);color:#fff}.hero .esp-rg a b{color:#e2c46b}.hero .esp-rg a:hover,.hero .esp-rg a:focus-visible{background:rgba(255,255,255,.16);border-color:#c9a646}.esp-src{font-size:14px;color:var(--muted);margin:18px 0 0}
.esp-lv{display:grid;grid-template-columns:repeat(3,1fr);gap:14px;margin:6px 0 0}.esp-lv a{display:block;border:1px solid var(--line);border-radius:12px;padding:18px;background:#fff;text-decoration:none;color:var(--muted);font-size:14px}
.esp-lv a strong{display:block;font-size:30px;color:var(--navy);line-height:1.1}.esp-lv a b{display:block;color:var(--navy);font-size:16px;margin:4px 0}.esp-lv a:hover{border-color:#c9a646}
.esp-ask .ask{margin:0 0 4px}.esp-ask .achips{margin:12px 0 22px}.hero .esp-ask .achips{margin-bottom:4px}
.lvtag{display:inline-block;font-size:11px;font-weight:700;letter-spacing:.05em;text-transform:uppercase;border-radius:4px;padding:3px 8px;background:#fbf3dc;color:#7a5f17}
.filters.es7 .wrap{grid-template-columns:1fr 1fr 2fr repeat(4,1fr)}.call.es .facts{gap:6px;font-size:13px;align-items:flex-start}.call.es .facts span{white-space:nowrap;line-height:1.4;border:1px solid #dfe3ea;background:#f6f7f9;border-radius:999px;padding:3px 10px;color:#33415c}.facts .tg.eu{background:#e8eefb;color:#1d3f8f;border-color:#c7d4f3}.facts .tg.dl{background:#fdecea;color:#a1261b;border-color:#f5c6c1}.facts .tg.sz{background:#f4efe1;color:#6b5414;border-color:#e6d9b3}@media(max-width:1100px){.filters.es7 .wrap{grid-template-columns:1fr 1fr}.filters.es7 .q{grid-column:1/-1}}
@media(max-width:900px){.esp-g{grid-template-columns:1fr;gap:26px}.esp h1,.esp h2{font-size:29px}.esp-lv{grid-template-columns:1fr 1fr}}
@media(max-width:520px){.esp-st strong{font-size:28px}.esp-lv{grid-template-columns:1fr}.esp .btn{width:100%;text-align:center}}"""
CSS += TI_CSS + TIS_CSS


def fmt(n, lang):
    """8278 → '8,278' (EN) or '8.278' (ES)."""
    s = f"{n:,}"
    return s.replace(",", ".") if lang == "es" else s


def slug(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")


def rname(r, lang):
    return REGION_EN.get(r, r) if lang == "en" else r


def lvl_label(k, lang, short=False):
    v = LV[k]
    return v[4 if short else 0] if lang == "en" else v[5 if short else 1]


def lvl_path(k, lang):
    return S[lang]["home"] + LV[k][2 if lang == "en" else 3] + "/"


def reg_path(r, lang):
    return S[lang]["home"] + slug(rname(r, lang) if lang == "en" else r) + "/"


def load(data_dir):
    f, s = data_dir / "es" / "spain.json", data_dir / "es" / "stats.json"
    if not f.exists() or not s.exists():
        return None, None
    recs, st = json.loads(f.read_text(encoding="utf-8")), json.loads(s.read_text(encoding="utf-8"))
    from collections import Counter
    st["procedures"] = [p for p, _ in Counter(x.get("procedure") for x in recs if x.get("procedure")).most_common()]
    return recs, st


def hub_link(lang):
    if not FICHAS:
        return ""
    txt = (f"<b>{len(FICHAS)} tenders read in full by Ullswater</b>: factsheet, PDF and free «can you win?» diagnosis (Spanish) →" if lang == "en"
           else f"<b>{len(FICHAS)} licitaciones analizadas a fondo por Ullswater</b>: ficha, PDF y diagnóstico gratuito «¿puedes ganar?» →")
    return f'<p class="esp-fh" style="margin:16px 0 0;font-size:16px"><a href="{FICHAS_HUB}">{txt}</a></p>'


def spain_band(lang, st, fdate, h="h2", crumbs="", ask=""):
    """Promo block, same layout as «Ayudas para empresas en España» on the www home."""
    if not st or not st.get("total"):
        return ""
    t = S[lang]
    lv = st["levels"]
    local = lv.get("diputacion", 0) + lv.get("comarca", 0) + lv.get("ayuntamiento", 0)
    upd = fdate(st["updated"][:10], lang)
    chips = "".join(f'<a href="{reg_path(r, lang)}">{escape(rname(r, lang))}<b>{fmt(n, lang)}</b></a>' for r, n in sorted(st["regions"].items(), key=lambda kv: rname(kv[0], lang)))
    return f"""<section class="esp" id="espana"><div class="wrap">{crumbs}<p class="esp-k"><span class="esp-new">{t['new']}</span>{t['kicker']}</p>
<div class="esp-g"><div><{h}>{t['h1']}</{h}><p class="sub">{t['lead']}</p>{ask}
<div class="actions"><a class="btn" href="{t['home']}#finder">{t['cta'].format(n=f"{fmt(st['total'], lang)}")}</a><a class="btn ghost" href="{t['home']}#niveles">{t['cta2']}</a></div></div>
<ul class="esp-st"><li><a href="{t['home']}#finder"><strong>{fmt(st['total'], lang)}</strong>{t['s_open']}</a></li><li><a href="{lvl_path('nacional', lang)}"><strong>{fmt(lv.get('nacional', 0), lang)}</strong>{t['s_nat']}</a></li>
<li><a href="{lvl_path('autonomico', lang)}"><strong>{fmt(lv.get('autonomico', 0), lang)}</strong>{t['s_aut']}</a></li><li><a href="{t['home']}#niveles"><strong>{fmt(local, lang)}</strong>{t['s_loc']}</a></li>
<li class="hl" style="grid-column:1/-1"><a href="{t['home']}?closing=7#finder"><strong>{fmt(st['closingIn7Days'], lang)}</strong>{t['s_soon']}</a></li></ul></div>
<nav class="esp-rg" aria-label="{t['regions_h']}">{chips}</nav>{hub_link(lang)}<p class="esp-src">{t['src'].format(d=upd)}</p>{stale_note(st, lang, fdate)}</div></section>"""


def stale_note(st, lang, fdate):
    """Notice when a PLACSP feed has stopped publishing on the source side (stats «sourceStale», see fetch_spain.py)."""
    stale = (st or {}).get("sourceStale") or {}
    if not stale:
        return ""
    names = {"placsp": ("the national feed", "el feed nacional"), "agregadas": ("the regional platforms", "las plataformas autonómicas")}
    i = 0 if lang == "en" else 1
    parts = [(fdate(v[:10], lang) if v else "?", names.get(k, (k, k))[i]) for k, v in sorted(stale.items(), key=lambda kv: kv[1] or "")]
    if len(parts) == 1 or len({p[0] for p in parts}) == 1:
        d = parts[0][0]
    else:
        d = (" and " if lang == "en" else " y el ").join(f"{w} ({n})" for w, n in parts)
    txt = (f"Notice: the Public Sector Procurement Platform has not published new tenders since {d}. "
           "We keep showing the ones still open; new tenders will appear here as soon as the official source resumes."
           if lang == "en" else
           f"Aviso: la Plataforma de Contratación del Sector Público no publica licitaciones nuevas desde el {d}. "
           "Seguimos mostrando las que están en plazo; las nuevas aparecerán aquí en cuanto la fuente oficial se reanude.")
    return (f'<p class="esp-stale" role="status" style="margin:14px 0 0;padding:10px 14px;border-left:4px solid #b54708;'
            f'background:#fffaeb;color:#7a2e0e;font-size:15px;line-height:1.45">{txt}</p>')


def card(x, lang, T, MON, money, cpv_label, help_url):
    t = S[lang]
    d = date.fromisoformat(x["deadline"])
    dbox = f'<div class="date{" soon" if (d - date.today()).days <= 7 else ""}"><small>{t["deadline"]}</small><b>{d.day}</b><i>{MON[lang][d.month - 1]} {d.year}</i></div>'
    facts = [f'<span class="tg {c}">{v}</span>' if c else f"<span>{v}</span>" for c, v in tag_list(x, lang, money, cpv_label)]
    where = ", ".join(filter(None, [x.get("city"), x.get("province") if x.get("province") != x.get("city") else "", rname(x["region"], lang) if x.get("region") and x.get("region") != x.get("province") else ""]))
    url = escape(x.get("url") or "https://contrataciondelsectorpublico.gob.es/")
    return (f'<article class="call es">{dbox}<div><div class="meta"><span class="dl-live" data-deadline="{escape(x["deadline"][:10])}" hidden></span><span class="lvtag">{lvl_label(x["level"], lang, True)}</span>'
            + (f'<span class="src">{escape(where)}</span>' if where else "") + f'<span class="code">{escape(x.get("ref") or "")}</span></div>'
            f'<h3><a href="{url}" target="_blank" rel="noopener">{escape(x["title"])}</a></h3><p><b>{escape(x.get("buyer") or "")}</b></p>'
            + (f'<div class="facts">{"".join(facts)}</div>' if facts else "")
            + f'<div class="links">' + (f'<a class="more fch" href="{ficha_path(x["id"])}">{FICHA_LBL[lang]}</a>' if x["id"] in FICHAS else "")
            + f'<a class="more" href="{url}" target="_blank" rel="noopener">{t["portal"]}</a>'
            f'<a class="more ext" href="{escape(help_url(x.get("ref") or x["id"], t["home"]))}" target="_blank" rel="noopener">{t["help"]}</a></div></div></article>')


def finder(lang, st, CPV, money, level="", region=""):
    t = S[lang]
    lv = "".join(f'<option value="{k}"{" selected" if k == level else ""}>{lvl_label(k, lang, True)} ({fmt(st["levels"].get(k, 0), lang)})</option>' for k in LEVELS if st["levels"].get(k))
    rg = "".join(f'<option value="{escape(r)}"{" selected" if r == region else ""}>{escape(rname(r, lang))}</option>' for r in sorted(st["regions"], key=lambda r: rname(r, lang)))
    nat = "".join(f'<option value="{k}">{v[1 if lang == "es" else 0]}</option>' for k, v in NAT.items() if k != "other")
    cpv = "".join(f'<option value="{k}">{k} · {escape(v[1 if lang == "es" else 0])}</option>' for k, v in CPV.items())
    dls = "".join(f'<option value="{d}">{lab}</option>' for d, lab in zip((7, 15, 30), t["f_d"]))
    i, fl = (1 if lang == "es" else 0), FLAB[lang]
    sizes = "".join(f'<option value="{k}">{v[i]}</option>' for k, v in TAG["size"].items())
    procs = "".join(f'<option value="{escape(p)}">{escape(p)}</option>' for p in st.get("procedures", []))
    funds = "".join(f'<option value="{k}">{v[i]}</option>' for k, v in TAG["funds"].items())
    lots = "".join(f'<option value="{k}">{v[i]}</option>' for k, v in TAG["lots"].items())
    award = "".join(f'<option value="{k}">{v[i]}</option>' for k, v in TAG["award"].items())
    return f"""<div class="filters es7" id="filters" role="search"><div class="wrap">
<label>{t['f_lvl']}<select id="f-lvl" data-default="{level}"><option value="">{t['f_all_lvl']}</option>{lv}</select></label>
<label>{t['f_reg']}<select id="f-reg" data-default="{escape(region)}"><option value="">{t['f_all_reg']}</option>{rg}</select></label>
<label class="q">{t['f_q']}<input id="f-q" type="search" placeholder="{escape(t['f_qph'])}" autocomplete="off"></label>
<label>{t['f_nat']}<select id="f-nat"><option value="">{t['f_all_nat']}</option>{nat}</select></label>
<label>{t['f_cpv']}<select id="f-cpv"><option value="">{t['f_all_cpv']}</option>{cpv}</select></label>
<label>{t['f_dl']}<select id="f-dl"><option value="">{t['f_any']}</option>{dls}</select></label>
<label>{fl['f_size']}<select id="f-size"><option value="">{fl['f_all_size']}</option>{sizes}</select></label>
<label>{fl['f_proc']}<select id="f-proc"><option value="">{fl['f_all_proc']}</option>{procs}</select></label>
<label>{fl['f_funds']}<select id="f-funds"><option value="">{fl['f_all_funds']}</option>{funds}</select></label>
<label>{fl['f_lots']}<select id="f-lots"><option value="">{fl['f_all_lots']}</option>{lots}</select></label>
<label>{fl['f_award']}<select id="f-award"><option value="">{fl['f_all_award']}</option>{award}</select></label>
</div></div>
<div class="wrap" id="finder" data-lang="{lang}"><div class="resbar"><span><strong id="count">…</strong> {t['count']}</span><button class="linkbtn" id="reset" type="button">{t['reset']}</button></div>
<div id="list"><p class="empty">{t['loading']}</p></div><button class="btn ghost loadmore" id="more" type="button" hidden>{t['more']}</button>
<div class="empty" id="empty" hidden>{t['empty']}</div></div>"""


JS = r"""(function(){
var box=document.getElementById('finder');if(!box||!document.getElementById('f-lvl'))return;
var L=box.getAttribute('data-lang')||'es',T=__I18N__[L],$=function(i){return document.getElementById(i)};
var lvl=$('f-lvl'),reg=$('f-reg'),q=$('f-q'),nat=$('f-nat'),cpv=$('f-cpv'),dl=$('f-dl'),sz=$('f-size'),pr=$('f-proc'),fu=$('f-funds'),lo=$('f-lots'),aw=$('f-award'),list=$('list'),count=$('count'),more=$('more'),empty=$('empty');
var SUPPORT=__SUPPORT__,FICHAS=__FICHAS__,data=[],rows=[],shown=0,today=new Date();today.setHours(0,0,0,0);
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return{'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]})}
function norm(s){return (s||'').toLowerCase().normalize('NFD').replace(/[̀-ͯ]/g,'')}
function money(v){return v>=1e6?'€'+(v/1e6).toFixed(1).replace('.0','')+'M':v>=1e3?'€'+Math.round(v/1e3).toLocaleString('en')+'k':'€'+v}
function days(iso){return Math.round((new Date(iso+'T00:00:00')-today)/864e5)}
function size(v){return !v?'':v<1e5?'s':v<1e6?'m':v<5e6?'l':'xl'}
function band(n){return n<=7?'7':n<=15?'15':n<=30?'30':'later'}
function tags(x){var o=[],c=(x.cpv||[])[0],G=T.tag,b=band(days(x.deadline));
 if(x.value){o.push(['v',T.value+' <b>'+money(x.value)+'</b>']);o.push(['sz',G.size[size(x.value)]])}
 if(x.nature&&T.nat[x.nature])o.push(['',T.nat[x.nature]]);if(x.concession)o.push(['',G.conc]);
 if(c&&T.cpv[String(c).slice(0,2)])o.push(['',esc(T.cpv[String(c).slice(0,2)])]);
 o.push([b==='7'?'dl':'',G.dl[b]]);if(x.procedure)o.push(['',esc(x.procedure)]);
 if(x.funds)o.push([x.funds!=='none'?'eu':'',G.funds[x.funds]]);
 if(x.lots!=null)o.push(['',x.lots>1?G.lots_n.replace('{n}',x.lots):G.lots.n]);if(x.award)o.push(['',G.award[x.award]]);return o}
function card(x){var d=new Date(x.deadline+'T00:00:00'),n=days(x.deadline),f=[],c=(x.cpv||[])[0];
 tags(x).forEach(function(t){f.push('<span'+(t[0]?' class="tg '+t[0]+'"':'')+'>'+t[1]+'</span>')});
 var where=[x.city,x.province!==x.city?x.province:'',x.region&&x.region!==x.province?(T.reg[x.region]||x.region):''].filter(Boolean).join(', '),url=esc(x.url||'https://contrataciondelsectorpublico.gob.es/');
 var help=SUPPORT.replace('CALL',encodeURIComponent('Licitación: '+(x.ref||x.id))).replace('PAGE',encodeURIComponent(location.href));
 return '<article class="call es"><div class="date'+(n<=7?' soon':'')+'"><small>'+T.deadline+'</small><b>'+d.getDate()+'</b><i>'+T.mon[d.getMonth()]+' '+d.getFullYear()+'</i></div><div><div class="meta"><span class="dl-live" data-deadline="'+esc(x.deadline||'')+'" hidden></span><span class="lvtag">'+T.lvl[x.level]+'</span>'
  +(where?'<span class="src">'+esc(where)+'</span>':'')+'<span class="code">'+esc(x.ref||'')+'</span></div><h3><a href="'+url+'" target="_blank" rel="noopener">'+esc(x.title)+'</a></h3><p><b>'+esc(x.buyer)+'</b></p>'
  +(f.length?'<div class="facts">'+f.join('')+'</div>':'')+'<div class="links">'+(FICHAS.indexOf(x.id)>=0?'<a class="more fch" href="/es/espana/licitacion/'+x.id+'/">'+T.ficha+'</a>':'')+'<a class="more" href="'+url+'" target="_blank" rel="noopener">'+T.portal+'</a><a class="more ext" href="'+esc(help)+'" target="_blank" rel="noopener">'+T.help+'</a></div></div></article>';}
function render(r){if(r){shown=0;list.innerHTML=''}var h='';for(var i=shown;i<Math.min(rows.length,shown+50);i++)h+=card(rows[i]);list.insertAdjacentHTML('beforeend',h);shown=Math.min(rows.length,shown+50);more.hidden=shown>=rows.length}
function apply(){var w=norm(q.value).split(/\s+/).filter(Boolean),lv=lvl.value,rg=reg.value,n=nat.value,c=cpv.value,d=dl.value,z=sz.value,p=pr.value,e=fu.value,l=lo.value,a=aw.value;
 rows=data.filter(function(x){if(lv&&x.level!==lv)return false;if(rg&&x.region!==rg)return false;if(n&&x.nature!==n)return false;
  if(c&&!(x.cpv||[]).some(function(k){return String(k).slice(0,2)===c}))return false;if(d){var k=days(x.deadline);if(k<0||k>+d)return false}if(z&&size(x.value)!==z)return false;if(p&&x.procedure!==p)return false;if(e&&x.funds!==e)return false;if(l&&(l==='y')!==(x.lots>1))return false;if(a&&x.award!==a)return false;
  if(w.length){var h=x._h||(x._h=norm([x.title,x.buyer,x.city,x.province,x.region,x.ref,(x.cpv||[]).join(' ')].join(' ')));if(!w.every(function(t){return h.indexOf(t)>-1}))return false}return true});
 count.textContent=rows.length.toLocaleString(L);empty.hidden=rows.length>0;render(true);
 var u=new URLSearchParams();if(lv!==(lvl.getAttribute('data-default')||''))u.set('level',lv);if(rg!==(reg.getAttribute('data-default')||''))u.set('region',rg);if(q.value)u.set('q',q.value);if(n)u.set('contract',n);if(c)u.set('cpv',c);if(d)u.set('closing',d);if(z)u.set('size',z);if(p)u.set('procedure',p);if(e)u.set('funds',e);if(l)u.set('lots',l);if(a)u.set('award',a);
 history.replaceState(null,'',(u.toString()?'?'+u:location.pathname)+location.hash)}
var u=new URLSearchParams(location.search);if(u.has('level'))lvl.value=u.get('level');if(u.has('region'))reg.value=u.get('region');if(u.get('q'))q.value=u.get('q');if(u.get('contract'))nat.value=u.get('contract');if(u.get('cpv'))cpv.value=u.get('cpv');if(u.get('closing'))dl.value=u.get('closing');if(u.get('size'))sz.value=u.get('size');if(u.get('procedure'))pr.value=u.get('procedure');if(u.get('funds'))fu.value=u.get('funds');if(u.get('lots'))lo.value=u.get('lots');if(u.get('award'))aw.value=u.get('award');
q.addEventListener('input',apply);[lvl,reg,nat,cpv,dl,sz,pr,fu,lo,aw].forEach(function(e){e.addEventListener('change',apply)});more.addEventListener('click',function(){render(false)});
$('reset').addEventListener('click',function(){lvl.value=lvl.getAttribute('data-default')||'';reg.value=reg.getAttribute('data-default')||'';q.value='';nat.value='';cpv.value='';dl.value='';[sz,pr,fu,lo,aw].forEach(function(e){e.value=''});apply()});
fetch('/data/es/spain.json').then(function(r){return r.json()}).then(function(j){data=j;apply()}).catch(function(){data=[];apply()});})();"""


def js(CPV, MON, support):
    lab = {}
    for lang in ("en", "es"):
        t = S[lang]
        lab[lang] = {"deadline": t["deadline"], "value": t["value"], "portal": t["portal"], "help": t["help"], "ficha": FICHA_LBL[lang], "mon": MON[lang],
                     "nat": {k: v[1 if lang == "es" else 0] for k, v in NAT.items()}, "cpv": {k: v[1 if lang == "es" else 0] for k, v in CPV.items()},
                     "lvl": {k: lvl_label(k, lang, True) for k in LEVELS}, "reg": dict(REGION_EN) if lang == "en" else {},
                     "tag": {"size": {k: v[1 if lang == "es" else 0] for k, v in TAG["size"].items()}, "dl": {k: v[1 if lang == "es" else 0] for k, v in TAG["dl"].items()},
                             "funds": {k: v[1 if lang == "es" else 0] for k, v in TAG["funds"].items()}, "lots": {k: v[1 if lang == "es" else 0] for k, v in TAG["lots"].items()},
                             "award": {k: v[1 if lang == "es" else 0] for k, v in TAG["award"].items()}, "conc": TAG["conc"][1 if lang == "es" else 0],
                             "lots_n": FLAB[lang]["lots_n"]}}
    return JS.replace("__I18N__", json.dumps(lab, ensure_ascii=False)).replace("__SUPPORT__", json.dumps(support)).replace("__FICHAS__", json.dumps(FICHAS))


def build(write, page, why_box_unused, ctx):
    """ctx: T, MON, money, fdate, cpv_label, CPV, help_url, support, data_dir, site_dir. Returns stats (or None without data)."""
    recs, st = load(ctx["data_dir"])
    if not recs:
        print("Spain: no data, section skipped")
        return None
    (ctx["site_dir"] / "assets" / "spain.js").write_text(js(ctx["CPV"], ctx["MON"], ctx["support"]), encoding="utf-8")
    fdate, money = ctx["fdate"], ctx["money"]
    C = lambda x, lang: card(x, lang, ctx["T"], ctx["MON"], money, ctx["cpv_label"], ctx["help_url"])  # noqa: E731
    for lang in ("en", "es"):
        t, o = S[lang], S["es" if lang == "en" else "en"]
        upd = fdate(st["updated"][:10], lang)
        ask_html = '<div class="esp-ask">' + ctx["ask"](lang, t["ask_q"], t["ask_ph"]) + "</div>"
        crumbs = f'<div class="crumbs"><a href="{t["tenders_home"]}">{t["crumbs"]}</a> › <a href="{t["home"]}">{t["h_short"]}</a></div>'

        def why():
            return (f'<section class="sec"><h2>{t["why_h"]}</h2><ul class="why">' + "".join(f"<li>{x}</li>" for x in t["why"]) + "</ul></section>"
                    f'<section class="about"><h2>{t["about_h"]}</h2><p>{t["about"]}</p></section>')

        def static_list(rs, finder_q):
            shown = rs[:STATIC_CAP]
            return ("".join(C(x, lang) for x in shown)
                    + (f'<p><a class="btn ghost" href="{t["home"]}?{finder_q}#finder">{t["open_finder"]}</a></p>' if len(rs) > len(shown) else ""))

        lv_tiles = "".join(f'<a href="{lvl_path(k, lang)}"><strong>{fmt(st["levels"].get(k, 0), lang)}</strong><b>{lvl_label(k, lang)}</b>{LV_LEAD[k][1 if lang == "es" else 0]}</a>'
                           for k in LEVELS if st["levels"].get(k))
        teaser = ('<a class="tip-t" href="#servicio-ti"><b>Nuevo</b><span>Licitaciones de <strong>tecnología e informática</strong>: búsqueda especial, consultoría y ayuda con la oferta · '
                  '90 €/mes, <strong>ahora gratis en pruebas</strong></span><i>Descúbrelo ↓</i></a>') if lang == "es" and ti_count() else ""
        if lang == "es" and obras_count():
            teaser += (f'<a class="tip-t" href="{OBRAS_HUB}"><b>Nuevo</b><span>Licitaciones de <strong>obras</strong> leídas enteras: oficios, materiales, clasificación, '
                       f'trampas y «¿te presentas?» · <strong>{obras_count()} fichas</strong></span><i>Ver obras →</i></a>')
        body = (f'<main>' + spain_band(lang, st, fdate, "h1", teaser + crumbs.replace('class="crumbs"', 'class="crumbs" style="margin-bottom:18px"'), ask_html)
                + (ti_promo(ti_count()) if lang == "es" else "")
                + f'<div class="wrap"><section class="sec" id="niveles"><h2>{t["levels_h"]}</h2><div class="esp-lv">{lv_tiles}</div></section></div>'
                + finder(lang, st, ctx["CPV"], money) + f'<div class="wrap">{why()}</div></main>')
        ld = {"@context": "https://schema.org", "@type": "Dataset", "name": t["h1"], "description": t["lead"], "url": ctx["base"] + t["home"],
              "dateModified": st["updated"], "isBasedOn": "https://contrataciondelsectorpublico.gob.es/",
              "distribution": [{"@type": "DataDownload", "encodingFormat": "application/json", "contentUrl": ctx["base"] + "/data/es/spain.json"}]}
        write(t["home"], page(lang, t["title"].format(n=f"{fmt(st['total'], lang)}"), t["lead"][:300], t["home"], body, o["home"], ld))

        for k in LEVELS:
            rs = [x for x in recs if x["level"] == k]
            if not rs:
                continue
            h1 = t["lvl_h1"].format(l=lvl_label(k, lang)) if lang == "en" else "Licitaciones " + LVL_H1_ES[k]
            lead = t["lvl_lead"].format(n=f"{fmt(len(rs), lang)}", x=LV_LEAD[k][1 if lang == "es" else 0])
            regs = {}
            for x in rs:
                if x.get("region"):
                    regs[x["region"]] = regs.get(x["region"], 0) + 1
            chips = ("" if k == "nacional" else '<nav class="esp-rg" style="margin:18px 0 0">' + "".join(
                f'<a href="{t["home"]}?level={k}&amp;region={escape(r)}#finder">{escape(rname(r, lang))}<b>{fmt(n, lang)}</b></a>' for r, n in sorted(regs.items(), key=lambda kv: rname(kv[0], lang))) + "</nav>")
            b = (f'<main><section class="hero"><div class="wrap">{crumbs}<p class="kicker">{t["kicker"]} · {upd}</p><h1>{escape(h1)}</h1><p class="lead">{lead}</p>{ask_html}{chips}'
                 f'<div class="actions"><a class="btn" href="{t["home"]}?level={k}#finder">{t["open_finder"]}</a></div></div></section>'
                 f'<div class="wrap"><div class="resbar"><span><strong>{fmt(len(rs), lang)}</strong> {t["count"]}</span></div>{static_list(rs, "level=" + k)}{why()}</div></main>')
            write(lvl_path(k, lang), page(lang, f"{h1} ({fmt(len(rs), lang)}) | Ullswater Investments", lead, lvl_path(k, lang), b, lvl_path(k, "es" if lang == "en" else "en")))

        for r in st["regions"]:
            rs = [x for x in recs if x.get("region") == r and x["level"] != "nacional"]
            if not rs:
                continue
            rn = rname(r, lang)
            h1, lead = t["reg_h1"].format(r=rn), t["reg_lead"].format(n=f"{fmt(len(rs), lang)}", r=rn)
            cnt = st["regionLevels"].get(r, {})
            chips = '<nav class="esp-rg" style="margin:18px 0 0">' + "".join(
                f'<a href="{t["home"]}?level={k}&amp;region={escape(r)}#finder">{lvl_label(k, lang, True)}<b>{fmt(cnt[k], lang)}</b></a>' for k in LEVELS if cnt.get(k)) + "</nav>"
            b = (f'<main><section class="hero"><div class="wrap">{crumbs}<p class="kicker">{t["kicker"]} · {upd}</p><h1>{escape(h1)}</h1><p class="lead">{lead}</p>{ask_html}{chips}'
                 f'<div class="actions"><a class="btn" href="{t["home"]}?region={escape(r)}#finder">{t["open_finder"]}</a><a class="btn ghost" href="{lvl_path("nacional", lang)}">{lvl_label("nacional", lang, True)} →</a></div></div></section>'
                 f'<div class="wrap"><div class="resbar"><span><strong>{fmt(len(rs), lang)}</strong> {t["count"]}</span></div>{static_list(rs, "region=" + escape(r))}{why()}</div></main>')
            write(reg_path(r, lang), page(lang, f"{h1} ({fmt(len(rs), lang)}) | Ullswater Investments", lead, reg_path(r, lang), b, reg_path(r, "es" if lang == "en" else "en")))
    REC_BY_ID.update({x["id"]: x for x in recs if x.get("id")})  # province and region of each open tender, for the works filters
    build_fichas(write, page, ctx)
    return st


def build_fichas(write, page, ctx):
    """One page per tender we have read in full (tenders/fichas/<id>/ficha.json), Spanish only for now.
    Publishes the page, our PDF, the JSON the assistant reads, and local copies of the official documents."""
    if not FICHAS:
        return
    (ctx["site_dir"] / "data" / "es" / "fichas").mkdir(parents=True, exist_ok=True)
    (ctx["site_dir"] / "data" / "es" / "fichas" / "index.json").write_text(json.dumps(FICHAS + [c for c, _ in COMPARE]), encoding="utf-8")
    drive = []  # V-Valley IT fichas: the Google Drive script (tools/drive_fichas.gs) makes one folder per tender from this list
    for i in FICHAS:
        try:
            f0 = json.loads((FICHAS_DIR / i / "ficha.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        t0 = f0.get("ti")
        if isinstance(t0, dict):
            drive.append({"id": i, "ref": f0.get("ref"), "title": f0.get("title"), "buyer": f0.get("buyer"), "place": f0.get("place"), "deadline": f0.get("deadline"),
                          "reviewed": f0.get("reviewed"), "ti_score": t0.get("score"), "ti_cats": t0.get("cats") or [], "faq": len(f0.get("faq") or []),
                          "page": ctx["base"] + ficha_path(i), "pdf": ctx["base"] + f"/docs/es/{i}/ficha-ullswater-{i}.pdf",
                          "md": ctx["base"] + f"/docs/es/{i}/ficha-ullswater-{i}.md", "json": ctx["base"] + f"/data/es/fichas/{i}.json", "official": f0.get("official_url")})
    (ctx["site_dir"] / "data" / "es" / "fichas" / "ti-drive.json").write_text(json.dumps(drive, ensure_ascii=False), encoding="utf-8")
    sys.path.insert(0, str(FICHAS_DIR.parent.parent / "tools"))
    import ficha_render as R
    sys.path.insert(0, str(FICHAS_DIR.parent / "diagnostico"))
    import diag_build as D
    site = ctx["site_dir"]
    D.publish_assets(site)
    metas = [ficha_meta(i) for i in FICHAS]
    titles = ficha_titles(metas)
    import tempfile
    tmp = Path(tempfile.mkdtemp())
    for i, d in [(x, FICHAS_DIR / x) for x in FICHAS] + COMPARE:
        fdir = FICHAS_DIR
        if d.parent != FICHAS_DIR:  # comparison copy: the diagnosis builder expects <dir>/<slug>/reglas.json
            (tmp / i).symlink_to(d.resolve(), target_is_directory=True)
            fdir = tmp
        f = json.loads((d / "ficha.json").read_text(encoding="utf-8"))
        idx = json.loads((d / "index.json").read_text(encoding="utf-8"))
        out = site / "docs" / "es" / i
        out.mkdir(parents=True, exist_ok=True)
        names = {}
        for x in idx["docs"]:  # AI fichas keep no copy (they link to the Plataforma); the hand-made example does
            if not x.get("file"):
                continue
            src = d / "docs" / x["file"]
            if not src.exists():
                continue
            suf = src.suffix.lower()
            if suf in EXT:
                orig = Path(x.get("name") or "").suffix.lower()
                suf = orig if suf == ".zip" and orig else (EXT[suf] or suf)
            name = src.stem + suf
            shutil.copyfile(src, out / name)
            names[x["file"]] = f"/docs/es/{i}/{name}"
        shutil.copyfile(d / ("ficha-b.pdf" if (d / "ficha-b.pdf").exists() else "ficha.pdf"), out / f"ficha-ullswater-{i}.pdf")
        if d.parent == FICHAS_DIR:
            (out / f"ficha-ullswater-{i}.md").write_text(fichas_llms_full(ctx["base"], [i], full=True), encoding="utf-8")
        (site / "data" / "es" / "fichas").mkdir(parents=True, exist_ok=True)
        f2 = dict(f, url=ctx["base"] + ficha_path(i), pdf=ctx["base"] + f"/docs/es/{i}/ficha-ullswater-{i}.pdf",
                  documents=[dict(label=x.get("name"), local=(ctx["base"] + names[x["file"]]) if x.get("file") in names else None, official=x.get("uri"), pages=x.get("pages"))
                             for x in idx["docs"] if x.get("file")])
        (site / "data" / "es" / "fichas" / f"{i}.json").write_text(json.dumps(f2, ensure_ascii=False), encoding="utf-8")
        rules_i = json.loads((d / "reglas.json").read_text(encoding="utf-8")) if (d / "reglas.json").exists() else None
        comp_i = D.competition(rules_i) if rules_i and f.get("pro") else None  # «Competencia en obras parecidas» (fichas Opus)
        inner = R.body(f, idx, rules=rules_i if f.get("pro") else None, comp=comp_i, local=lambda x: names.get(x["file"]) or next((y.get("uri") for y in idx["docs"] if y.get("file") == x["file"]), None) or f["official_url"], logo=False, pdf_url=f"/docs/es/{i}/ficha-ullswater-{i}.pdf")
        inner = inner.replace("Licitaciones › España", '<a href="/es/">Licitaciones</a> › <a href="/es/espana/">España</a>', 1)
        qs = ["¿Qué solvencia piden y cómo la acredito?", "¿Cómo se reparten los 100 puntos?", "¿Qué pasa si oferto un precio muy bajo?", "¿A cuántos lotes me puedo presentar?"]
        strip = ('<section class="fx-ask" id="pregunta"><div class="in"><h2>Pregunta al asistente sobre esta licitación</h2>'
                 '<p>Ha leído todos los documentos oficiales y te contesta citando el documento y la página.</p>'
                 '<div class="esp-ask">' + ctx["ask"]("es", qs, "Ej.: ¿qué experiencia piden al director de obra?") + "</div>"
                 '</div></section>')
        inner = inner.replace("<!--ASK-->", strip, 1)
        strip2 = ('<section class="fx-ask fin"><div class="in"><h2>¿Te ha quedado alguna duda? Pregunta al asistente</h2>'
                  '<p>Ha leído todos los documentos oficiales y te contesta citando el documento y la página.</p>'
                  '<div class="esp-ask">' + ctx["ask"]("es", qs, "Ej.: ¿qué experiencia piden al director de obra?", sid="2") + "</div>"
                  '</div></section>')
        inner = inner.replace(" <!--ASK2-->\n</main>", "</main>\n" + strip2, 1)
        # free diagnosis: the "¿Te presentas?" button opens it instead of the contact page
        if d.parent != FICHAS_DIR:
            real, m = d.name, d.parent.name
            inner = inner.replace('<section class="fx-ask"', '<div style="background:#fff4d6;border-bottom:1px solid #f0d58a;padding:12px 16px;text-align:center;font-size:15px">'
                                  f'<b>Prueba de comparación:</b> esta ficha la ha escrito {escape(COMPARE_SHOW.get(m, m))}. '
                                  f'<a href="{ficha_path(real)}">Ver la misma licitación hecha con Claude</a>.</div><section class="fx-ask"', 1)
        elif any(c.startswith(i + "-") for c, _ in COMPARE):
            alts = " · ".join(f'<a href="{ficha_path(c)}">{escape(COMPARE_SHOW[c.split("-", 1)[1]])}</a>' for c, _ in COMPARE if c.startswith(i + "-"))
            inner = inner.replace('<section class="fx-ask"', '<div style="background:#eef4ff;border-bottom:1px solid #c9d8f5;padding:12px 16px;text-align:center;font-size:15px">'
                                  f'<b>Prueba de comparación:</b> esta ficha la ha escrito Claude. Ver la misma licitación hecha con {alts}.</div><section class="fx-ask"', 1)
        ok = diag_ok(i) if d.parent == FICHAS_DIR else (D.has_rules(fdir, i) and D.check(i, fdir))
        if ok and D.build(write, page, ctx, fdir, i, f, ficha_path(i), checked=True):
            inner = inner.replace('href="https://www.ullswaterinvestments.com/es/contacto/" target="_blank" rel="noopener">Pedir diagnóstico gratuito',
                                  f'href="{D.diag_path(i)}">Hacer el diagnóstico gratuito').replace('href="#diagnostico">', f'href="{D.diag_path(i)}">', 1)
        css = ".fx-ask{background:#fbf8f1;border-bottom:1px solid #efe6d2}.fx-ask .in{padding-top:26px;padding-bottom:22px}.fx-ask h2{margin:0 0 4px;font-size:20px}.fx-ask p{margin:0 0 14px;color:#4b5563}.fx-ask .fx-pdf{margin:14px 0 0}"
        body = f'<main><style>{R.scoped_css()}{css}</style><div class="fx">{inner}</div></main>'
        if f.get("pro"):  # design B «panel de decisión» (chosen by Emilio 29-11): dashboard + free advisor fixed on the side
            import ficha_render_b as B
            diag_url = D.diag_path(i) if f'href="{D.diag_path(i)}"' in inner else None
            qb = [x["q"] for x in (f.get("faq") or []) if isinstance(x, dict) and x.get("q")][:4] or qs
            banner = ""
            if d.parent != FICHAS_DIR:
                banner = (f'<div style="background:#fff4d6;border-bottom:1px solid #f0d58a;padding:12px 16px;text-align:center;font-size:15px"><b>Vista previa:</b> '
                          f'ficha escrita por {escape(COMPARE_SHOW.get(d.parent.name, d.parent.name))}, con el diseño B (panel de decisión).'
                          + (f' <a href="{ficha_path(d.name)}">Ver la ficha publicada</a>.' if (FICHAS_DIR / d.name).exists() else "") + '</div>')
            inner_b = B.web(f, idx, rules_i, comp_i, local=lambda x: names.get(x["file"]) or next((y.get("uri") for y in idx["docs"] if y.get("file") == x["file"]), None) or f["official_url"],
                            pdf_url=f"/docs/es/{i}/ficha-ullswater-{i}.pdf", diag_url=diag_url, ask_html=ctx["ask"]("es", qb, "Ej.: ¿qué experiencia piden al jefe de obra?"),
                            crumbs=e_crumbs(f))
            body = f'<main><style>{B.css_web()}</style>{banner}{inner_b}</main>'
        m = ficha_meta(i, f) if d.parent == FICHAS_DIR else None
        if m and m["closed"]:  # closed tenders stay published as a reference (no 404, no thin page), clearly marked
            body = body.replace('<section class="fx-ask"', f'<style>{HUB_CSS}</style><div class="fx-closed"><b>Plazo cerrado el {_fd(m["deadline"])}.</b> Esta ficha se mantiene como referencia de cómo licita {escape(m["buyer"])}. '
                                  f'<a href="{FICHAS_HUB}">Ver licitaciones abiertas analizadas</a> · <a href="/es/espana/">Buscar licitaciones abiertas</a></div><section class="fx-ask"', 1)
        # audit item 99: the «for guidance only» notice also in the first screen, not only at the end of the ficha
        body = body.replace("<main>", '<main><div style="background:#f3f5f9;border-bottom:1px solid #e1e5ee;color:#4b5563;font-size:13px;padding:6px 16px;text-align:center">'
                            'Resumen orientativo hecho con IA a partir del expediente: prevalecen siempre los pliegos y el anuncio oficial.</div>', 1)
        if f.get("deadline"):  # audit Dec 2026, item 43: «Cierra hoy / en N días / Plazo cerrado» from the visitor's date (tenders.js)
            body = body.replace("<main>", f'<main><div class="dl-banner" data-deadline="{escape(str(f["deadline"])[:10])}" hidden></div>', 1)
        rel = related(m, metas) if m else ""
        if rel:
            head, tail = body.rsplit("</main>", 1)
            body = f"{head}<style>{HUB_CSS}</style>{rel}</main>{tail}"
        has_diag = f'href="{D.diag_path(i)}"' in inner
        if m:
            ld = ficha_ld(m, ctx["base"], D.diag_path(i) if has_diag else None)
            desc = _cut(m["lede"], 158)
            title = titles.get(i) or ficha_titles([m])[i]
        else:  # comparison copies (other AI models): never indexed
            ld, desc, title = None, f["summary"][0][:300] if f.get("summary") else f["title"], f'{f["title"]} | Ficha de licitación | Ullswater Investments'
        write(ficha_path(i), page("es", title, desc, ficha_path(i), body, None, ld, None if m else "noindex,follow"), (f.get("updated") or f.get("reviewed")) if m else None)
    build_hub(write, page, ctx, metas)
    build_ti_hub(write, page, ctx, metas)
    build_obras_hub(write, page, ctx, metas)


def e_crumbs(f):
    """Breadcrumbs of a ficha with the first two levels linked."""
    c = escape(f.get("crumbs") or "Licitaciones › España")
    return c.replace("Licitaciones › España", '<a href="/es/">Licitaciones</a> › <a href="/es/espana/">España</a>', 1)


def build_hub(write, page, ctx, metas):
    """/es/espana/fichas/: every tender we have read in full, open ones first (static links so crawlers reach every ficha)."""
    op = sorted((m for m in metas if not m["closed"]), key=lambda m: m["deadline"] or "")
    cl = sorted((m for m in metas if m["closed"]), key=lambda m: m["deadline"] or "", reverse=True)
    lead = (f"{len(metas)} licitaciones públicas de España que hemos leído enteras, todos los pliegos y anexos: qué se contrata, cuánto vale, qué solvencia piden, "
            "cómo se reparten los puntos, riesgos e incoherencias, citando documento y página. Cada una con PDF y diagnóstico gratuito «¿puedes ganar?».")
    body = (f'<main><style>{HUB_CSS}</style><section class="hero"><div class="wrap"><div class="crumbs"><a href="/es/">Licitaciones</a> › <a href="/es/espana/">España</a> › Fichas</div>'
            f'<p class="kicker">Fichas Ullswater</p><h1>Fichas de licitaciones públicas analizadas</h1><p class="lead">{escape(lead)}</p>'
            '<div class="actions"><a class="btn" href="/es/espana/">Buscar entre todas las licitaciones abiertas</a>'
            + f'<a class="btn ghost" href="{OBRAS_HUB}">Licitaciones de obras</a>'
            '<a class="btn ghost" href="https://www.ullswaterinvestments.com/es/tender-readiness/">Asesoramiento para licitar</a></div></div></section>'
            f'<div class="wrap"><section class="sec"><h2>Abiertas ({len(op)})</h2><div class="fh-g">{"".join(hub_card(m) for m in op)}</div></section>'
            + (f'<section class="sec"><h2>Cerradas, como referencia ({len(cl)})</h2><div class="fh-g">{"".join(hub_card(m) for m in cl)}</div></section>' if cl else "")
            + '<section class="about"><h2>Cómo hacemos las fichas</h2><p>Descargamos todos los documentos oficiales de cada licitación en la Plataforma de Contratación del Sector Público, '
              'los leemos página a página con ayuda de inteligencia artificial y revisamos la estructura, las cifras y las fórmulas. Cada dato lleva la cita del documento y la página. '
              'Es una guía orientativa: manda siempre el pliego oficial. Si quieres presentarte, el equipo de Ullswater Investments te ayuda con la solvencia, la oferta técnica y el precio.</p></section></div></main>')
    base = ctx["base"]
    ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": "Fichas de licitaciones públicas analizadas", "url": base + FICHAS_HUB, "inLanguage": "es",
           "description": lead, "author": ORG, "publisher": ORG,
           "mainEntity": {"@type": "ItemList", "numberOfItems": len(metas), "itemListElement": [
               {"@type": "ListItem", "position": n + 1, "url": base + ficha_path(m["id"]), "name": m["headline"]} for n, m in enumerate(op + cl)]}}]
    newest = max((m["f"].get("updated") or m["reviewed"] or "") for m in metas) if metas else None
    write(FICHAS_HUB, page("es", f"Fichas de licitaciones públicas analizadas ({len(metas)}) | Ullswater Investments", lead[:155], FICHAS_HUB, body, None, ld), newest)


def build_ti_hub(write, page, ctx, metas):
    """/es/espana/tecnologia/: the IT tenders (V-Valley selector) we have read in full, with the paid-service banner on top."""
    ti = [m for m in metas if isinstance(m["f"].get("ti"), dict)]
    if not ti:
        return
    op = sorted((m for m in ti if not m["closed"]), key=lambda m: m["deadline"] or "")
    cl = sorted((m for m in ti if m["closed"]), key=lambda m: m["deadline"] or "", reverse=True)
    TI_SHOW.update(open=len(op), big=sorted((m for m in op if m["value"]), key=lambda m: -m["value"])[:6],
                   soon=[m for m in op if m["deadline"][:10] > date.today().isoformat()][:6])
    lead = (f"{len(op)} licitaciones públicas abiertas en España de servicios tecnológicos o con productos informáticos: software, equipos, redes, ciberseguridad, nube e inteligencia artificial. "
            "Las hemos leído enteras: qué se contrata, cuánto vale, qué solvencia piden y cómo se reparten los puntos, con PDF y diagnóstico gratuito.")
    body = (f'<main><style>{HUB_CSS}</style><section class="hero"><div class="wrap"><div class="crumbs"><a href="/es/">Licitaciones</a> › <a href="/es/espana/">España</a> › Tecnología</div>'
            f'<p class="kicker">Servicio especial Ullswater</p><h1>Licitaciones públicas de tecnología e informática en España</h1><p class="lead">{escape(lead)}</p></div></section>'
            + ti_promo(len(ti), cta=False)
            + f'<div class="wrap"><section class="sec"><h2>Abiertas ({len(op)})</h2><div class="fh-g">{"".join(hub_card(m) for m in op)}</div></section>'
            + (f'<section class="sec"><h2>Cerradas, como referencia ({len(cl)})</h2><div class="fh-g">{"".join(hub_card(m) for m in cl)}</div></section>' if cl else "")
            + '<section class="about"><h2>Cómo elegimos las licitaciones de tecnología</h2><p>Revisamos cada día todas las licitaciones abiertas de la Plataforma de Contratación del Sector Público. '
              'Nos quedamos con las que contratan servicios tecnológicos o incluyen productos informáticos, por su código de actividad, por su título y por la lectura de los pliegos. '
              'Después leemos todos los documentos oficiales con ayuda de inteligencia artificial y añadimos a cada ficha una sección de servicios TI, IA y digitales. '
              'Es una guía orientativa: manda siempre el pliego oficial.</p></section></div></main>')
    base = ctx["base"]
    ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": "Licitaciones públicas de tecnología e informática en España", "url": base + TI_HUB, "inLanguage": "es",
           "description": lead, "author": ORG, "publisher": ORG,
           "mainEntity": {"@type": "ItemList", "numberOfItems": len(ti), "itemListElement": [
               {"@type": "ListItem", "position": n + 1, "url": base + ficha_path(m["id"]), "name": m["headline"]} for n, m in enumerate(op + cl)]}}]
    write(TI_HUB, page("es", f"Licitaciones de tecnología e informática en España ({len(op)} abiertas) | Ullswater Investments", lead[:155], TI_HUB, body, None, ld))


GO_TXT = {"sí": ("Te conviene presentarte", "#0f766e"), "si": ("Te conviene presentarte", "#0f766e"), "depende": ("Depende de tu empresa", "#b45309"), "no": ("Mejor no presentarse", "#b91c1c")}
KIND_TXT = {"nueva": "Obra nueva", "reforma": "Reforma", "rehabilitacion": "Rehabilitación", "rehabilitación": "Rehabilitación", "mantenimiento": "Mantenimiento",
            "urbanizacion": "Urbanización", "urbanización": "Urbanización", "demolicion": "Demolición", "ampliacion": "Ampliación", "ampliación": "Ampliación"}


def obras_count():
    n = 0
    for i in FICHAS:
        try:
            if isinstance(json.loads((FICHAS_DIR / i / "ficha.json").read_text(encoding="utf-8")).get("obras"), dict):
                n += 1
        except (OSError, ValueError):
            pass
    return n


REC_BY_ID = {}

CCAA_NORM = [("valencia", "Comunitat Valenciana"), ("balear", "Illes Balears"), ("madrid", "Comunidad de Madrid"), ("catalu", "Cataluña"),
             ("andaluc", "Andalucía"), ("arag", "Aragón"), ("asturias", "Asturias"), ("canarias", "Canarias"), ("cantabria", "Cantabria"),
             ("castilla-la mancha", "Castilla-La Mancha"), ("castilla y le", "Castilla y León"), ("extremadura", "Extremadura"), ("galicia", "Galicia"),
             ("rioja", "La Rioja"), ("murcia", "Región de Murcia"), ("navarra", "Navarra"), ("país vasco", "País Vasco"), ("euskadi", "País Vasco"),
             ("ceuta", "Ceuta"), ("melilla", "Melilla")]
PROV_NAMES = ["Álava", "Albacete", "Alicante", "Almería", "Asturias", "Ávila", "Badajoz", "Barcelona", "Burgos", "Cáceres", "Cádiz", "Cantabria", "Castellón",
              "Ciudad Real", "Córdoba", "Cuenca", "Girona", "Granada", "Guadalajara", "Gipuzkoa", "Huelva", "Huesca", "Illes Balears", "Jaén", "A Coruña",
              "La Rioja", "Las Palmas", "León", "Lleida", "Lugo", "Madrid", "Málaga", "Murcia", "Navarra", "Ourense", "Palencia", "Pontevedra", "Salamanca",
              "Santa Cruz de Tenerife", "Segovia", "Sevilla", "Soria", "Tarragona", "Teruel", "Toledo", "Valencia", "Valladolid", "Bizkaia", "Zamora",
              "Zaragoza", "Ceuta", "Melilla"]
PROV_ALIAS = {"elche": "Alicante", "burjassot": "Valencia", "boadilla del monte": "Madrid", "castelldefels": "Barcelona", "vic": "Barcelona", "maó": "Illes Balears",
              "ciutadella": "Illes Balears", "palma": "Illes Balears", "calvià": "Illes Balears", "gran canaria": "Las Palmas", "tazacorte": "Santa Cruz de Tenerife",
              "la orotava": "Santa Cruz de Tenerife", "manzanares": "Ciudad Real", "gijón": "Asturias", "canals d'urgell": "Lleida", "priego de córdoba": "Córdoba",
              "almuñécar": "Granada", "vitoria": "Álava", "benalmádena": "Málaga", "haro": "La Rioja", "las palmas de gran canaria": "Las Palmas"}


def _ccaa(txt):
    t = (txt or "").lower()
    if " y " in t and sum(1 for k, _ in CCAA_NORM if k in t) > 1:
        return "Varias comunidades"
    return next((v for k, v in CCAA_NORM if k in t), "")


def _region(m):
    r = REC_BY_ID.get(m["id"]) or {}
    paren = re.findall(r"\(([^)]*)\)", m["place"] or "")
    return _ccaa(r.get("region")) or _ccaa(paren[-1] if paren else (m["tags"].get("where") or "")) or "Otras"


def _province(m):
    r = REC_BY_ID.get(m["id"]) or {}
    if r.get("province"):
        return r["province"]
    t = (m["place"] or "").split("(")[0].lower()
    for k, v in sorted(PROV_ALIAS.items(), key=lambda kv: -len(kv[0])):
        if k in t:
            return v
    return next((p for p in PROV_NAMES if p.lower() in t), "Varias o no consta")


def _num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


ORG_MAP = [(r"univers", "Universidad"), (r"portuari|puerto", "Autoridad portuaria"), (r"diputaci|cabildo|consell insular", "Diputación, cabildo o consell"),
           (r"municipal", "Empresa municipal"), (r"ayuntamiento|municip|local", "Ayuntamiento"),
           (r"empresa|sociedad|entidad|adif|tragsa|sareb", "Empresa pública"), (r"estado|general del estado|ministerio", "Estado"),
           (r"comunidad|generalitat|junta|gobierno|autonóm|xunta", "Comunidad autónoma")]
OBRA_CPV = [("4521", "Edificación"), ("4526", "Edificación"), ("45233", "Carreteras"), ("4523", "Redes de agua, gas y energía"), ("4522", "Obra civil (puentes, túneles, estructuras)"),
            ("4524", "Puertos y obras hidráulicas"), ("4525", "Plantas e instalaciones industriales"), ("4531", "Instalaciones"), ("4533", "Instalaciones"),
            ("4532", "Instalaciones"), ("4534", "Instalaciones"), ("454", "Acabados y reformas interiores"), ("451", "Demolición y movimiento de tierras")]
OBRA_MAIN = {"carreteras": "Carreteras", "urbanizacion": "Urbanización", "agua": "Redes de agua, gas y energía", "hidraulica": "Puertos y obras hidráulicas",
             "instalaciones": "Instalaciones", "mantenimiento": "Mantenimiento y conservación"}
USE_TAGS = {"vivienda": "Vivienda", "educativo": "Educativo", "sanitario": "Sanitario", "deportivo": "Deportivo", "patrimonio": "Patrimonio histórico"}
USE_WORDS = [(r"juzgad|oficina|administrativ|sede", "Administrativo y oficinas"), (r"museo|teatro|cultural|biblioteca", "Cultural"),
             (r"residencia|asistencial|centro de d[ií]a|social", "Social y asistencial"), (r"laborator|investigaci", "Investigación y laboratorios"),
             (r"colegio|escuela|instituto|aulario|educa", "Educativo"), (r"hospital|salud|sanitari", "Sanitario"), (r"vivienda", "Vivienda"),
             (r"polideportiv|pabell|piscina|deportiv", "Deportivo")]
MAIN_TXT = {"nueva": "Obra nueva", "reforma": "Reforma", "rehabilitacion": "Rehabilitación", "ampliacion": "Ampliación"}
TRADE_TXT = {"estructura": "Cimentación y estructura", "urbanizacion": "Urbanización y pavimentos", "albanileria": "Albañilería y fachadas", "fachadas": "Albañilería y fachadas",
             "hidraulica": "Redes de agua y saneamiento", "tierras": "Movimiento de tierras", "electricidad": "Electricidad", "carpinteria_ext": "Carpintería exterior",
             "climatizacion": "Climatización y ventilación", "ascensores": "Ascensores", "acabados": "Acabados interiores", "firmes": "Firmes y asfaltos",
             "fontaneria": "Fontanería", "cubierta": "Cubiertas", "instalaciones": "Instalaciones", "otros": "Otros"}
MAT_WORDS = [(r"hormig|ferralla|corrugad", "Hormigón y acero"), (r"acero estructural|perfil|met[aá]lic", "Estructura metálica"), (r"madera|clt", "Madera"),
             (r"aluminio|pvc|carpinter|ventana", "Carpintería y ventanas"), (r"vidrio|acristal", "Vidrio"), (r"bitumin|asfalt|aglomerado|mezcla", "Asfaltos y mezclas bituminosas"),
             (r"tuber|pead|fundici[oó]n d[uú]ctil|saneamiento", "Tuberías"), (r"cable|cuadro|luminari|led|el[eé]ctric", "Material eléctrico e iluminación"),
             (r"aislam|lana|xps|eps|sate", "Aislamiento"), (r"cer[aá]mic|ladrill|termoarcilla|baldos|gres", "Cerámica y ladrillo"),
             (r"climatiz|aerotermi|bomba de calor|ventilaci|fancoil", "Climatización"), (r"fotovolt|placa solar|panel solar", "Fotovoltaica"),
             (r"ascensor", "Ascensores"), (r"zahorra|árido|escollera|grava", "Áridos y zahorras"), (r"impermeab|l[aá]mina", "Impermeabilización")]
TECH_TXT = {"red": "Redes y telecomunicaciones", "energia_digital": "Gestión energética digital", "bms": "Control del edificio (BMS)", "bim": "BIM",
            "seguridad": "Seguridad y vídeo", "sensores": "Sensores y monitorización", "audiovisual": "Audiovisual"}
GO_F = {"sí": "Te conviene presentarte", "si": "Te conviene presentarte", "depende": "Depende de tu empresa", "no": "Mejor no presentarse"}


CLS_GROUP = {"A": "Movimiento de tierras", "B": "Puentes y estructuras", "C": "Edificación", "D": "Ferrocarril", "E": "Obras hidráulicas", "F": "Obras marítimas",
             "G": "Viales y pistas", "H": "Conducciones de petróleo y gas", "I": "Instalaciones eléctricas", "J": "Instalaciones mecánicas", "K": "Especiales"}


def _cls_label(c):
    g = str(c.get("group") or "").strip()
    sg = re.sub(r"\D", "", str(c.get("subgroup") or ""))
    return f"{g}{int(sg) if sg else ''} · {CLS_GROUP.get(g, '')}"


def obras_facets(m):
    """The 20 filters of the works section, from the ficha (and the PLACSP record for province and region). Values are lists (a tender can have several)."""
    f, S = m["f"], m["secs"]
    o = f.get("obras") or {}
    kind, cap, ex = o.get("kind") or {}, o.get("capacity") or {}, (f.get("pro") or {}).get("exec") or {}
    tags = f.get("tags") or {}
    pem = _num(o.get("pem")) or m["value"]
    lvl = (tags.get("level") or "").lower()
    org = next((v for k, v in ORG_MAP if re.search(k, lvl)), "Otros organismos") if lvl else "Otros organismos"
    if org == "Empresa pública" and re.search(r"estatal|adif|tragsa|sareb", lvl + " " + m["buyer"].lower()):
        org = "Empresa pública estatal"
    tr = "" if pem is None else ("Menos de 500.000 €" if pem < 5e5 else "De 0,5 a 1 M€" if pem < 1e6 else "De 1 a 5 M€" if pem < 5e6 else "De 5 a 15 M€" if pem < 15e6 else "Más de 15 M€")
    lots = (S.get("lots") or {}).get("lots") or []
    months = max([_num(x.get("months")) or 0 for x in lots] or [0])
    plazo = "No consta" if not months else "Hasta 6 meses" if months <= 6 else "De 7 a 12 meses" if months <= 12 else "De 13 a 24 meses" if months <= 24 else "Más de 24 meses"
    cpv = re.findall(r"CPV (\d{5,8})", tags.get("sector") or "")
    main = str(kind.get("main") or "").lower()
    tipo = OBRA_MAIN.get(main) or next((v for k, v in OBRA_CPV if cpv and cpv[0].startswith(k)), "Edificación")
    txt = (m["title"] + " " + m["headline"]).lower()
    uses = sorted({USE_TAGS[t] for t in kind.get("tags") or [] if t in USE_TAGS} | {v for k, v in USE_WORDS if re.search(k, txt)})
    if tipo == "Edificación" and not uses:
        uses = ["Otros edificios"]
    nr = MAIN_TXT.get(main, "Otras (mantenimiento, conservación, redes)")
    trades = sorted((t for t in o.get("trades") or [] if t.get("key") != "otros"), key=lambda t: -(_num(t.get("eur")) or _num(t.get("pct")) or 0))
    oficio = [TRADE_TXT.get(trades[0].get("key"), (trades[0].get("label") or "Otros")[:40])] if trades else ["No consta"]
    mtxt = " ".join((x.get("label") or "") + " " + (x.get("spec") or "") for x in o.get("materials") or []).lower()
    mats = sorted({v for k, v in MAT_WORDS if re.search(k, mtxt)}) or ["No consta"]
    items = (o.get("tech") or {}).get("items") or []
    tech = sorted({TECH_TXT.get(i.get("key"), "Otra tecnología") for i in items}) or ["Sin tecnología relevante"]
    cl = [c for c in cap.get("classification") or [] if re.fullmatch(r"[A-K]", str(c.get("group") or "").strip())]
    grupos = sorted({_cls_label(c) for c in cl})
    cats = [int(c) for c in (re.sub(r"\D", "", str(x.get("category") or "")) for x in cl) if c]
    req = bool(cap.get("classification_required"))
    if not req:
        grupos_v, cat_v = ["No exige clasificación"], "No exige clasificación"
    else:
        grupos_v = grupos or ["Exige clasificación (grupo no indicado)"]
        cat_v = f"Categoría {max(cats)}" if cats else "Categoría no indicada"
    routes = {str(r.get("route") or "").lower(): str(r.get("fit") or "").lower() for r in cap.get("routes") or []}
    lu = (["Con lotes"] if len(lots) > 1 else ["Sin lotes"]) + (["UTE recomendada"] if routes.get("ute") in ("sí", "si") and routes.get("solo") not in ("sí", "si") else [])
    fees = [x for x in (_num(x.get("fee")) for x in lots) if x]
    basis = min(fees) if len(fees) > 1 else (pem or (fees[0] if fees else None))
    pyme = ("Apta para pyme" if (basis and basis < 1e6) or (req and cats and max(cats) <= 3) or (not req and basis and basis < 5e6)
            else "Para empresas medianas o grandes")
    crit = (S.get("win") or {}).get("criteria") or []
    tot = sum(_num(c.get("pts")) or 0 for c in crit)
    pr = sum(_num(c.get("pts")) or 0 for c in crit if re.search(r"precio|econ[oó]mic|baja|alquiler", str(c.get("name") or ""), re.I))
    award = (tags.get("award") or "").lower()
    if tot:
        w = 100 * pr / tot
        peso = "Solo precio" if w >= 95 else "Sobre todo precio (60–94 %)" if w >= 60 else "Equilibrado (40–59 %)" if w >= 40 else "Sobre todo técnico (menos del 40 % precio)"
    else:
        peso = "Solo precio" if "solo precio" in award else "No consta"
    fs = ((kind.get("funds") or {}).get("source") or "") + " " + (tags.get("funds") or "")
    fondos = ("NextGenerationEU" if re.search(r"nextgen|prtr|mrr", fs, re.I) else "FEDER" if re.search(r"feder", fs, re.I) and "posible" not in fs.lower()
              else "Otros fondos europeos" if re.search(r"fondos ue|otros fondos ue|cef", fs, re.I) else "Sin fondos europeos")
    go = GO_F.get(str(ex.get("go") or "").lower(), "Sin veredicto")
    return {"ccaa": [_region(m)], "prov": [_province(m)], "org": [org], "pem": [tr or "No consta"], "plazo": [plazo], "tipo": [tipo], "uso": uses or ["No aplica (obra civil)"],
            "nr": [nr], "oficio": oficio, "mat": mats, "tech": tech, "cls": grupos_v, "cat": [cat_v], "sincl": ["Sin clasificación obligatoria" if not req else "Con clasificación obligatoria"],
            "lu": lu, "pyme": [pyme], "peso": [peso], "fondos": [fondos], "go": [go]}


# key, label, always visible, fixed order of options (others sorted by count)
OBRAS_FILTERS = [("ccaa", "Comunidad autónoma", True, None), ("pem", "Presupuesto", True, ["Menos de 500.000 €", "De 0,5 a 1 M€", "De 1 a 5 M€", "De 5 a 15 M€", "Más de 15 M€", "No consta"]),
                 ("dias", "Cierre", True, ["7 días o menos", "De 8 a 15 días", "De 16 a 30 días", "Más de 30 días"]), ("tipo", "Tipo de obra", True, None),
                 ("cls", "Clasificación exigida", True, None),
                 ("prov", "Provincia", False, None), ("org", "Tipo de organismo", False, None),
                 ("plazo", "Plazo de ejecución", False, ["Hasta 6 meses", "De 7 a 12 meses", "De 13 a 24 meses", "Más de 24 meses", "No consta"]),
                 ("uso", "Uso del edificio", False, None), ("nr", "Nueva, reforma o rehabilitación", False, None), ("oficio", "Oficio principal", False, None),
                 ("mat", "Material destacado", False, None), ("tech", "Tecnología en obra", False, None), ("cat", "Categoría de clasificación", False, None),
                 ("sincl", "Clasificación obligatoria", False, ["Sin clasificación obligatoria", "Con clasificación obligatoria"]), ("lu", "Lotes y UTE", False, None),
                 ("pyme", "Apta para pyme", False, ["Apta para pyme", "Para empresas medianas o grandes"]),
                 ("peso", "Peso del precio", False, ["Solo precio", "Sobre todo precio (60–94 %)", "Equilibrado (40–59 %)", "Sobre todo técnico (menos del 40 % precio)", "No consta"]),
                 ("fondos", "Fondos europeos", False, ["NextGenerationEU", "FEDER", "Otros fondos europeos", "Sin fondos europeos"]),
                 ("go", "Veredicto de la ficha", False, ["Te conviene presentarte", "Depende de tu empresa", "Mejor no presentarse", "Sin veredicto"])]


def _cls_sort(v):
    g = re.match(r"([A-K])(\d*) ·", v)
    return (0, v[0], int(g.group(2) or 0)) if g else (1, v, 0)


def obras_filters_html(facets):
    """Selects for the 20 filters: 5 always visible, the rest under «Más filtros». Options show how many tenders have each value."""
    from collections import Counter
    out_v, out_m = [], []
    for k, label, vis, order in OBRAS_FILTERS:
        if k == "dias":
            opts = [(x, None) for x in order]
        else:
            cnt = Counter(v for fc in facets for v in fc[k])
            keys = [x for x in order if cnt.get(x)] if order else sorted(cnt, key=_cls_sort) if k == "cls" else sorted(cnt, key=lambda v: (-cnt[v], v))
            if order:
                keys += sorted(x for x in cnt if x not in order)
            opts = [(x, cnt[x]) for x in keys]
        sel = (f'<label class="ob-l"><span>{label}</span><select data-k="{k}"><option value="">Todos</option>'
               + "".join(f'<option value="{escape(v)}">{escape(v)}{f" ({n})" if n else ""}</option>' for v, n in opts) + "</select></label>")
        (out_v if vis else out_m).append(sel)
    return ('<div class="ob-f"><input id="obq" type="search" placeholder="Busca por obra, municipio u organismo" aria-label="Buscar">'
            '<button type="button" id="obx" class="ob-x">Quitar filtros</button></div>'
            f'<div class="ob-fv">{"".join(out_v)}</div>'
            f'<details class="ob-more" id="obmore"><summary>Más filtros ({len(out_m)})</summary><div class="ob-fv">{"".join(out_m)}</div></details>'
            '<p class="ob-n" id="obn"></p>')


def obras_card(m, fc=None):
    """Card of a works tender: budget (PEM), kind of work, «¿te presentas?» and who it is for; data-* carry the filter values."""
    f = m["f"]
    o = f.get("obras") or {}
    ex = (f.get("pro") or {}).get("exec") or {}
    kind = o.get("kind") or {}
    pem = _num(o.get("pem"))
    go = GO_TXT.get(str(ex.get("go") or "").lower())
    k = KIND_TXT.get(str(kind.get("main") or "").lower(), (kind.get("main") or "").capitalize())
    tags = [t.replace("_", " ") for t in kind.get("tags") or [] if isinstance(t, str)][:3]
    st = (f'<span class="fh-x">Cerrada el {_fd(m["deadline"])}</span>' if m["closed"] else f'<span class="fh-d">Cierra el {_fd(m["deadline"])}</span>')
    who = ex.get("for_whom") or ""
    fc = fc or obras_facets(m)
    data = "".join(f' data-{key}="{escape("|".join(v))}"' for key, v in fc.items())
    return (f'<article class="fh-c ob-c" data-dl="{escape(m["deadline"] or "")}"{data} data-q="{escape((m["headline"] + " " + m["buyer"] + " " + m["place"]).lower())}">'
            f'<p class="fh-k">{escape(k)}{" · " + escape(", ".join(tags)) if tags else ""} · {escape(m["place"])}</p>'
            f'<h3><a href="{ficha_path(m["id"])}">{escape(m["headline"])}</a></h3>'
            + (f'<p class="ob-pem"><b>{_eur(pem)}</b> de presupuesto de ejecución material</p>' if pem else "")
            + (f'<p class="ob-go" style="color:{go[1]}">● {go[0]}</p>' if go else "")
            + (f'<p class="fh-l">{escape(_cut(who, 200))}</p>' if who else f'<p class="fh-l">{escape(_cut(m["lede"], 200))}</p>')
            + f'<p class="ob-tg">{escape(" · ".join([c.split(" · ")[0] for c in fc["cls"][:4]] + fc["pyme"]))}</p>'
            + f'<p class="fh-m">{st} · {escape(m["buyer"][:70])}</p>'
            f'<p class="fh-a"><a href="{ficha_path(m["id"])}">Ver ficha</a> · <a href="/docs/es/{m["id"]}/ficha-ullswater-{m["id"]}.pdf">PDF</a>'
            + ("" if m["closed"] else f' · <a href="{ficha_path(m["id"])}diagnostico/">¿Te presentas?</a>') + "</p></article>")


OBRAS_CSS = (".ob-pem{margin:0 0 6px;font-size:15px;color:#233567}.ob-go{margin:0 0 8px;font-weight:600;font-size:14px}.ob-tg{margin:0 0 6px;font-size:13px;color:#6b7280}"
             ".ob-f{display:flex;flex-wrap:wrap;gap:10px;margin:22px 0 10px;align-items:center}.ob-f input,.ob-fv select{font:inherit;padding:9px 12px;border:1px solid #d1d5db;border-radius:8px;background:#fff;min-width:0;width:100%}"
             ".ob-f input{flex:1 1 260px;width:auto}.ob-x{font:inherit;padding:9px 14px;border:1px solid #d1d5db;border-radius:8px;background:#f9fafb;cursor:pointer}"
             ".ob-fv{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:10px}.ob-l{display:flex;flex-direction:column;gap:4px;font-size:13px;color:#4b5563;min-width:0}"
             ".ob-l select.on{border-color:#233567;box-shadow:0 0 0 1px #233567}.ob-more{margin:12px 0 0}.ob-more summary{cursor:pointer;font-weight:600;color:#233567;margin-bottom:10px}"
             ".ob-n{color:#6b7280;font-size:14px;margin:10px 0 0}"
             ".ob-k{display:grid;grid-template-columns:repeat(auto-fit,minmax(180px,1fr));gap:12px;margin:20px 0 0}.ob-k div{background:rgba(255,255,255,.1);border-radius:10px;padding:12px 14px}"
             ".ob-k b{display:block;font-size:24px}.ob-k span{font-size:14px;opacity:.9}"
             ".ob-5{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:14px;margin:14px 0}.ob-5 div{border:1px solid #e5e7eb;border-radius:12px;padding:14px;background:#fff}"
             ".ob-5 b{display:block;color:#233567;margin-bottom:4px}")

OBRAS_JS = """<script>(function(){var q=document.getElementById('obq'),n=document.getElementById('obn'),S=[].slice.call(document.querySelectorAll('.ob-fv select')),
C=[].slice.call(document.querySelectorAll('.ob-c')),today=new Date();today.setHours(0,0,0,0);
function days(e){var d=new Date((e.dataset.dl||'')+'T00:00:00');return isNaN(d)?9999:Math.round((d-today)/864e5);}
function band(x){return x<=7?'7 días o menos':x<=15?'De 8 a 15 días':x<=30?'De 16 a 30 días':'Más de 30 días';}
function f(save){var t=(q.value||'').toLowerCase().trim(),c=0,p=[];S.forEach(function(s){s.classList.toggle('on',!!s.value);if(s.value)p.push(s.dataset.k+'='+encodeURIComponent(s.value));});
C.forEach(function(e){var ok=!t||e.dataset.q.indexOf(t)>=0;S.forEach(function(s){if(!ok||!s.value)return;var v=s.dataset.k==='dias'?[band(days(e))]:(e.dataset[s.dataset.k]||'').split('|');if(v.indexOf(s.value)<0)ok=false;});
e.style.display=ok?'':'none';if(ok)c++;});var tot=document.querySelectorAll('#abiertas .ob-c').length;
n.textContent=c===C.length?C.length+' licitaciones':c+' de '+C.length+' licitaciones con estos filtros';
if(save!==false){try{history.replaceState(null,'',location.pathname+(p.length?'?'+p.join('&'):'')+location.hash);}catch(_){}}}
var u=new URLSearchParams(location.search);S.forEach(function(s){var v=u.get(s.dataset.k);if(v){s.value=v;if(s.closest('details'))document.getElementById('obmore').open=true;}});
q.addEventListener('input',f);S.forEach(function(s){s.addEventListener('change',f);});
document.getElementById('obx').addEventListener('click',function(){q.value='';S.forEach(function(s){s.value='';});f();});f(false);})();</script>"""


def build_obras_hub(write, page, ctx, metas):
    """/es/espana/obras/ (also served at licitacionesdeobra.ullswaterinvestments.com): works tenders we have read in full, with 20 filters."""
    ob = [m for m in metas if isinstance(m["f"].get("obras"), dict)]
    if not ob:
        return
    op = sorted((m for m in ob if not m["closed"]), key=lambda m: m["deadline"] or "")
    cl = sorted((m for m in ob if m["closed"]), key=lambda m: m["deadline"] or "", reverse=True)
    fac = {m["id"]: obras_facets(m) for m in ob}
    pems = [x for x in (_num((m["f"].get("obras") or {}).get("pem")) for m in op) if x]
    regions = {fac[m["id"]]["ccaa"][0] for m in op}
    lead = (f"{len(op)} licitaciones públicas de obras abiertas en España que hemos leído enteras: proyecto, pliegos, presupuesto por capítulos y anexos. "
            "Para cada una te decimos para qué empresa es, qué oficios y materiales pide, qué clasificación y solvencia exigen, dónde se ganan los puntos y qué trampas tiene, citando documento y página.")
    kpis = (f'<div class="ob-k"><div><b>{len(op)}</b><span>obras abiertas analizadas</span></div>'
            + (f'<div><b>{_eur(sum(pems))}</b><span>de presupuesto de ejecución material</span></div>' if pems else "")
            + f'<div><b>{len(regions)}</b><span>comunidades autónomas</span></div><div><b>20 filtros</b><span>por lugar, presupuesto, clasificación, oficio y más</span></div></div>')
    five = ('<section class="sec"><h2>Cinco formas de encontrar tu obra</h2><div class="ob-5">'
            '<div><b>Por oficio</b>Qué partidas tiene la obra y cuánto pesa cada una: estructura, instalaciones, carpintería, urbanización.</div>'
            '<div><b>Por material</b>Qué materiales y cantidades pide, para fabricantes y distribuidores.</div>'
            '<div><b>Por capacidad</b>Clasificación, solvencia, equipo y plazo: si tu empresa puede presentarse sola o en UTE.</div>'
            '<div><b>Por tipo y fondos</b>Obra nueva, reforma o rehabilitación, y si lleva fondos europeos u otras ayudas.</div>'
            '<div><b>Por tecnología</b>Instalaciones inteligentes, control y monitorización dentro de la obra.</div></div></section>')
    body = (f'<main><style>{HUB_CSS}{OBRAS_CSS}</style><section class="hero"><div class="wrap"><div class="crumbs"><a href="/es/">Licitaciones</a> › <a href="/es/espana/">España</a> › Obras</div>'
            f'<p class="kicker">Licitaciones de obra · Ullswater</p><h1>Licitaciones públicas de obras en España, leídas enteras</h1><p class="lead">{escape(lead)}</p>{kpis}'
            f'<div class="actions"><a class="btn" href="#abiertas">Buscar obras</a><a class="btn ghost" href="{BOOK}" target="_blank" rel="noopener">Reserva una reunión</a></div></div></section>'
            f'<div class="wrap"><section class="sec" id="abiertas"><h2>Obras abiertas ({len(op)})</h2>{obras_filters_html([fac[m["id"]] for m in op])}'
            f'<div class="fh-g">{"".join(obras_card(m, fac[m["id"]]) for m in op)}</div></section>'
            + (f'<section class="sec"><h2>Cerradas, como referencia ({len(cl)})</h2><div class="fh-g">{"".join(obras_card(m, fac[m["id"]]) for m in cl)}</div></section>' if cl else "")
            + five
            + '<section class="about"><h2>Cómo hacemos las fichas de obra</h2><p>Revisamos cada día las licitaciones de obras de la Plataforma de Contratación del Sector Público. '
              'Descargamos el proyecto y los pliegos, los leemos con ayuda de inteligencia artificial y comprobamos que las partidas sumen el presupuesto, que las cantidades tengan cifra y que cada dato lleve su cita. '
              'Cada ficha incluye un diagnóstico «¿te presentas?», el plan hasta el cierre, los sobres que hay que preparar y un asistente que responde sobre la obra. '
              '«Apta para pyme» es nuestra estimación: el presupuesto (o el lote más pequeño) es menor de 1 M€, la clasificación exigida es como mucho de categoría 3, o no exige clasificación y es menor de 5 M€. '
              'Es una guía orientativa: manda siempre el pliego oficial.</p></section></div></main>' + OBRAS_JS)
    base = ctx["base"]
    ld = [{"@context": "https://schema.org", "@type": "CollectionPage", "name": "Licitaciones públicas de obras en España", "url": base + OBRAS_HUB, "inLanguage": "es",
           "description": lead, "author": ORG, "publisher": ORG,
           "mainEntity": {"@type": "ItemList", "numberOfItems": len(ob), "itemListElement": [
               {"@type": "ListItem", "position": n + 1, "url": base + ficha_path(m["id"]), "name": m["headline"]} for n, m in enumerate(op + cl)]}}]
    write(OBRAS_HUB, page("es", f"Licitaciones de obras en España ({len(op)} abiertas, leídas enteras) | Ullswater Investments", lead[:155], OBRAS_HUB, body, None, ld))
