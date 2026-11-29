"""Italy section of tenders.ullswaterinvestments.com: Italian public tenders by level of government (data: fetch_italy.py, ANAC).

Pages (EN + ES), same layout, tags and finder as the Spain section (build_spain.py):
  /es/italia/  and /italy/                       promo block, levels, regions and the finder
  /es/italia/<nivel>/  and /italy/<level>/       Estado, regiones (incl. sanidad), provincias, uniones de municipios, municipios, otros
  /es/italia/<region>/ and /italy/<region>/      one page per region
  /es/italia/ti/ and /italy/it/                  IT and digital tenders (the V-Valley selector, first filter: CPV + title)
Also italy_band(lang): the promo block for the home of this site. Tender titles stay in Italian (official text).

The Spain module is loaded a second time under another name and its country-specific tables are replaced, so both sections
share one implementation of cards, tags and finder without touching the Spanish pages.
"""
import importlib.util
import types
import json
from html import escape
from pathlib import Path

_spec = importlib.util.spec_from_file_location("build_spain_it", Path(__file__).resolve().parent / "build_spain.py")
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)

def _fichas_module():
    """AI fichas of Italian tenders (tools/ficha_ai_it.py → tenders/fichas_it/<id>/): the Spanish ficha pages, hub and JSON,
    built by a third copy of build_spain.py whose paths and country words are switched to Italy (/es/italia/licitacion/<id>/)."""
    src = (Path(__file__).resolve().parent / "build_spain.py").read_text(encoding="utf-8")
    reps = [
        ('parent / "fichas"\n', 'parent / "fichas_it"\n'), ('"fichas_compare"', '"fichas_compare_it"'),
        ("/es/espana/licitacion/", "/es/italia/licitacion/"), ("/es/espana/fichas/", "/es/italia/fichas/"),
        ('"data" / "es" / "fichas"', '"data" / "it" / "fichas"'), ("/data/es/fichas/", "/data/it/fichas/"),
        ('"docs" / "es"', '"docs" / "it"'), ("/docs/es/", "/docs/it/"),
        ('"Licitaciones › España"', '"Licitaciones › Italia"'), ('<a href="/es/espana/">España</a>', '<a href="/es/italia/">Italia</a>'),
        ('"name": "España", "item": base + "/es/espana/"', '"name": "Italia", "item": base + "/es/italia/"'),
        ("/es/espana/", "/es/italia/"), ("licitaciones públicas de España", "licitaciones públicas de Italia"),
        ("licitaciones de España analizadas", "licitaciones de Italia analizadas"),
        ("en la Plataforma de Contratación del Sector Público, ", "en el anuncio oficial de ANAC y en la plataforma de contratación de cada licitación, "),
        ("'<p>Ha leído todos los documentos oficiales y te contesta citando el documento y la página.</p>'", "'<p>' + _ask_note(f) + '</p>'"),
    ]
    for a, b in reps:
        assert a in src, f"build_spain.py changed, update build_italy._fichas_module: {a!r}"
        src = src.replace(a, b)
    mod = types.ModuleType("build_spain_fichas_it")
    mod.__file__ = str(Path(__file__).resolve().parent / "build_spain.py")
    mod._ask_note = lambda f: ("Ha leído el anuncio oficial (los pliegos no se pudieron descargar de la plataforma) y te contesta citando la fuente."
                               if f.get("only_notice") else "Ha leído el anuncio oficial y los pliegos públicos, y te contesta citando el documento y la página.")
    exec(compile(src, mod.__file__, "exec"), mod.__dict__)  # noqa: S102  (our own file)
    return mod


FM = _fichas_module()
M.FICHAS = FM.FICHAS
M.COMPARE = []
M.ficha_path = FM.ficha_path
M.build_fichas = lambda *a, **k: None
M.hub_link = lambda lang: (
    "" if not FM.FICHAS else
    f'<p class="esp-fh" style="margin:16px 0 0;font-size:16px"><a href="{FM.FICHAS_HUB}">'
    + (f"<b>{len(FM.FICHAS)} Italian IT tenders read by Ullswater</b>: factsheet and PDF (Spanish) →" if lang == "en"
       else f"<b>{len(FM.FICHAS)} licitaciones TI de Italia analizadas por Ullswater</b>: ficha y PDF en español →") + "</a></p>")
M.LV = {  # key: (EN label, ES label, EN slug, ES slug, EN short, ES short) — keys shared with Spain so the band and finder work unchanged
    "nacional": ("National (State administration)", "Estatales (Administración del Estado)", "national", "estatales", "State", "Estatales"),
    "autonomico": ("Regions, autonomous provinces and regional health services", "Regiones, provincias autónomas y sanidad regional", "regional", "regionales", "Regional", "Regionales"),
    "diputacion": ("Provinces and metropolitan cities", "Provincias y ciudades metropolitanas", "provincial", "provincias", "Provinces", "Provincias"),
    "comarca": ("Unions of municipalities, mountain communities and joint purchasing units", "Uniones de municipios, comunidades de montaña y centrales comunes", "unions", "uniones-de-municipios", "Unions of municipalities", "Uniones de municipios"),
    "ayuntamiento": ("Municipalities (comuni)", "Municipios (comuni)", "municipal", "municipios", "Municipalities", "Municipios"),
    "otros": ("Other public bodies (universities, schools, public companies)", "Otros organismos (universidades, escuelas, empresas públicas)", "other", "otros", "Other", "Otros"),
}
M.LV_LEAD = {
    "nacional": ("Ministries, State agencies, the Armed Forces and police, Consip, INPS, INAIL, ANAS, RFI, port authorities, CNR and other national bodies.",
                 "Ministerios, agencias estatales, Fuerzas Armadas y policía, Consip, INPS, INAIL, ANAS, RFI, autoridades portuarias, CNR y otros organismos nacionales."),
    "autonomico": ("The 20 regions and the autonomous provinces of Trento and Bolzano, their agencies and purchasing bodies (ARIA, Intercent-ER, SoReSa…) and the regional health services (ASL, hospitals).",
                   "Las 20 regiones y las provincias autónomas de Trento y Bolzano, sus agencias y centrales de compras (ARIA, Intercent-ER, SoReSa…) y la sanidad regional (ASL, hospitales)."),
    "diputacion": ("Provinces, metropolitan cities (Rome, Milan, Naples, Turin…) and the free municipal consortia of Sicily.",
                   "Provincias, ciudades metropolitanas (Roma, Milán, Nápoles, Turín…) y los consorcios municipales de Sicilia."),
    "comarca": ("Unions of municipalities, mountain communities and the joint purchasing units (CUC, SUA) that tender for several towns.",
                "Uniones de municipios, comunidades de montaña y las centrales únicas de compras (CUC, SUA) que licitan para varios municipios."),
    "ayuntamiento": ("Every Italian municipality (comune), including Roma Capitale and the large cities.",
                     "Todos los municipios italianos (comuni), incluida Roma Capitale y las grandes ciudades."),
    "otros": ("Universities, schools, chambers of commerce, public companies and other public-sector bodies.",
              "Universidades, escuelas, cámaras de comercio, empresas públicas y otras entidades del sector público."),
}
M.LVL_H1_ES = {"nacional": "estatales en Italia (Administración del Estado)", "autonomico": "de las regiones italianas y la sanidad regional",
               "diputacion": "de provincias y ciudades metropolitanas de Italia", "comarca": "de uniones de municipios y centrales de compras de Italia",
               "ayuntamiento": "de municipios italianos", "otros": "de otros organismos públicos italianos"}
M.REGION_EN = {"Lombardia": "Lombardy", "Piemonte": "Piedmont", "Toscana": "Tuscany", "Sardegna": "Sardinia", "Sicilia": "Sicily", "Puglia": "Apulia",
               "Trentino-Alto Adige": "Trentino-South Tyrol", "Valle d'Aosta": "Aosta Valley"}
REGION_ES = {"Lombardia": "Lombardía", "Piemonte": "Piamonte", "Toscana": "Toscana", "Sardegna": "Cerdeña", "Sicilia": "Sicilia", "Puglia": "Apulia",
             "Trentino-Alto Adige": "Trentino-Alto Adigio", "Valle d'Aosta": "Valle de Aosta", "Campania": "Campania", "Lazio": "Lacio",
             "Friuli-Venezia Giulia": "Friul-Venecia Julia", "Emilia-Romagna": "Emilia-Romaña", "Liguria": "Liguria", "Veneto": "Véneto"}
M.rname = lambda r, lang: M.REGION_EN.get(r, r) if lang == "en" else REGION_ES.get(r, r)

S = M.S
S["en"].update(
    home="/italy/", other="/es/italia/", h_short="Italy", kicker="Public tenders in Italy",
    h1="Every open public tender in Italy, from the ministries to the smallest comune",
    lead=("Every day we read the official publication platform of the Italian Anti-Corruption Authority (ANAC – Pubblicità Legale), where every Italian "
          "contracting authority has had to publish its calls for tender since 2024, and list every tender still open for bids: State, regions and regional "
          "health services, provinces, unions of municipalities and comuni, with deadline, buyer, value, CIG code and links to the official notice and the "
          "tender documents. About half of them are not published in TED. Free."),
    s_nat="State tenders", s_aut="regions and regional health", s_loc="local (provinces, unions, comuni)",
    src="Source: ANAC – Piattaforma di Pubblicità a Valore Legale (Banca Dati Nazionale dei Contratti Pubblici) · updated {d}",
    regions_h="Regional and local tenders by region", f_all_reg="All of Italy",
    f_qph="Keyword, buyer, town, CIG or CPV code, e.g. pulizia, software, Milano…",
    lvl_h1="{l}: open public tenders in Italy",
    reg_lead="{n} open tenders of the region of {r}, its health services and its local authorities (provinces, unions of municipalities and comuni). State tenders are listed apart.",
    about=("Data from ANAC's Piattaforma di Pubblicità a Valore Legale, the official publication of Italian public contract notices since 1 January 2024. "
           "We list calls for tender, prior information notices used as calls for competition and market consultations (indagini di mercato: firms apply "
           "and are then invited) whose deadline is still ahead; the list is refreshed twice a day. Direct awards, which in Italy cover most small contracts, "
           "are not calls for tender and are not listed. The level of government is inferred from the buyer's name. Tender documents are on each buyer's "
           "e-procurement platform (link «Documents»). Always read the official notice and the tender documents before bidding."),
    why_h="Bidding for Italian public contracts with Ullswater",
    why=["<b>Bid / no-bid in 48 h.</b> We read the disciplinare and capitolato and tell you if it is worth bidding, what requirements you need and the risks.",
         "<b>Offer writing.</b> Technical offer, award-criteria strategy, economic offer and the administrative documents (DGUE, FVOE, declarations).",
         "<b>Partners in Italy.</b> We find Italian partners (RTI, consortia, subcontracting) to reach the required requirements."],
    title="Public tenders in Italy: {n} open tenders by level of government | Ullswater Investments",
    ask_ph="Ask the AI about Italian public tenders, e.g. IT tenders of Lombardy hospitals…",
    ask_q=["IT tenders in Italy closing this month", "Cleaning tenders of comuni in Lombardy", "Works tenders above €1M in Campania", "How do I bid for an Italian public tender?"],
    portal="Official notice (ANAC) ↗",
)
S["es"].update(
    home="/es/italia/", other="/italy/", h_short="Italia", kicker="Licitaciones públicas en Italia",
    h1="Todas las licitaciones públicas abiertas en Italia, de los ministerios al último comune",
    lead=("Cada día revisamos la plataforma oficial de publicidad de la Autoridad Anticorrupción italiana (ANAC – Pubblicità Legale), donde desde 2024 "
          "todas las administraciones italianas tienen que publicar sus licitaciones, y publicamos todas las que siguen en plazo: Estado, regiones y sanidad "
          "regional, provincias, uniones de municipios y comuni, con plazo, órgano de contratación, importe, código CIG y enlaces al anuncio oficial y a los "
          "pliegos. Cerca de la mitad no se publica en TED. Gratis y en español."),
    s_nat="licitaciones estatales", s_aut="regiones y sanidad regional", s_loc="locales (provincias, uniones, comuni)",
    src="Fuente: ANAC – Piattaforma di Pubblicità a Valore Legale (Banca Dati Nazionale dei Contratti Pubblici) · actualizado el {d}",
    regions_h="Licitaciones regionales y locales por región", f_reg="Región", f_all_reg="Toda Italia",
    f_qph="Palabra clave, organismo, municipio, código CIG o CPV, p. ej. pulizia, software, Milano…",
    reg_h1="Licitaciones públicas en {r} (Italia)",
    reg_lead="{n} licitaciones abiertas de la región de {r}, su sanidad y sus entidades locales (provincias, uniones de municipios y comuni). Las del Estado se listan aparte.",
    about=("Datos de la Piattaforma di Pubblicità a Valore Legale de ANAC, la publicación oficial de los anuncios de contratos públicos en Italia desde el "
           "1 de enero de 2024. Mostramos licitaciones, anuncios previos con convocatoria y sondeos de mercado (indagini di mercato: la empresa se apunta y "
           "después la invitan) con plazo por llegar; el listado se actualiza dos veces al día. Las adjudicaciones directas, que en Italia cubren la mayoría "
           "de los contratos pequeños, no son licitaciones y no se incluyen. El nivel de administración se deduce del nombre del órgano. Los pliegos están "
           "en la plataforma electrónica de cada órgano (enlace «Pliegos»). Lee siempre el anuncio oficial y los pliegos antes de presentarte."),
    why_h="Cómo te ayuda Ullswater a ganar contratos públicos en Italia",
    why=["<b>Decisión de presentarse en 48 h.</b> Leemos el disciplinare y el capitolato y te decimos si merece la pena, qué requisitos necesitas y qué riesgos hay.",
         "<b>Redacción de la oferta.</b> Oferta técnica, estrategia ante los criterios, oferta económica y documentación administrativa (DGUE, FVOE, declaraciones).",
         "<b>Socios en Italia.</b> Buscamos socios italianos (RTI, consorcios, subcontratación) para cumplir los requisitos."],
    title="Licitaciones públicas en Italia: {n} abiertas por nivel de administración | Ullswater Investments",
    ask_ph="Pregunta a la IA por licitaciones en Italia, p. ej. informática de hospitales de Lombardía…",
    ask_q=["Licitaciones de informática en Italia que cierran este mes", "Limpieza en municipios de Lombardía", "Obras de más de 1 millón en Campania", "¿Cómo me presento a una licitación pública en Italia?"],
    portal="Anuncio oficial (ANAC) ↗",
)
DOCS = {"en": "Documents ↗", "es": "Pliegos ↗"}
TI = {"en": dict(tag="IT and digital", h1="IT, software and digital tenders in Italy", slug="it",
                 lead="{n} open Italian tenders for IT equipment, software, cloud, networks, telecoms, data, cybersecurity and digital services (selected by CPV code and title). Tender titles are in Italian.",
                 chip="IT and digital tenders"),
      "es": dict(tag="Informática y digital", h1="Licitaciones de informática, software y servicios digitales en Italia", slug="ti",
                 lead="{n} licitaciones italianas abiertas de equipos informáticos, software, cloud, redes, telecomunicaciones, datos, ciberseguridad y servicios digitales (seleccionadas por código CPV y título). Los títulos están en italiano.",
                 chip="licitaciones TI y digitales")}

# The finder script: same as Spain, reading Italian data, with a «Documents» link, an IT tag and the ti= filter.
M.JS = (M.JS.replace("/data/es/spain.json", "/data/it/italy.json").replace("/es/espana/licitacion/", "/es/italia/licitacion/")
        .replace("https://contrataciondelsectorpublico.gob.es/", "https://pubblicitalegale.anticorruzione.it/")
        .replace("+T.portal+'</a>", "+T.portal+'</a>'+(x.docs?'<a class=\"more\" href=\"'+esc(x.docs)+'\" target=\"_blank\" rel=\"noopener\">'+T.docs+'</a>':'')+'", 1)
        .replace("if(x.award)o.push(['',G.award[x.award]]);return o}", "if(x.award)o.push(['',G.award[x.award]]);if(x.ti)o.push(['eu',T.ti]);return o}")
        .replace("rows=data.filter(function(x){", "var TIF=new URLSearchParams(location.search).get('ti')||box.getAttribute('data-ti');rows=data.filter(function(x){if(TIF&&!x.ti)return false;")
        .replace("[x.title,x.buyer,x.city,x.province,x.region,x.ref,(x.cpv||[]).join(' ')]", "[x.title,x.buyer,x.via,x.city,x.province,x.region,x.ref,(x.cpv||[]).join(' '),(x.cpv_it||[]).join(' ')]"))
assert "/data/it/italy.json" in M.JS and "T.docs" in M.JS and "TIF" in M.JS and "x.ti" in M.JS, "build_spain.JS changed: update build_italy.py"
_js = M.js


def _js_it(CPV, MON, support):
    s = _js(CPV, MON, support)
    for lang in ("en", "es"):
        lab = json.dumps({"docs": DOCS[lang], "ti": TI[lang]["tag"]}, ensure_ascii=False)[1:-1]
        s = s.replace(f'"{lang}": {{"deadline"', f'"{lang}": {{{lab}, "deadline"', 1)
    return s


M.js = _js_it


def _load(data_dir):
    f, s = data_dir / "it" / "italy.json", data_dir / "it" / "stats.json"
    if not f.exists() or not s.exists():
        return None, None
    recs, st = json.loads(f.read_text(encoding="utf-8")), json.loads(s.read_text(encoding="utf-8"))
    from collections import Counter
    st["procedures"] = [p for p, _ in Counter(x.get("procedure") for x in recs if x.get("procedure")).most_common()]
    return recs, st


M.load = _load
_card = M.card


def _card_it(x, lang, *a):
    h = _card(x, lang, *a)
    if x.get("docs"):
        h = h.replace(f'{S[lang]["portal"]}</a>', f'{S[lang]["portal"]}</a><a class="more" href="{escape(x["docs"])}" target="_blank" rel="noopener">{DOCS[lang]}</a>', 1)
    if x.get("ti"):
        h = h.replace('<div class="facts">', f'<div class="facts"><span class="tg eu">{TI[lang]["tag"]}</span>', 1)
    if x.get("via"):
        h = h.replace(f'<p><b>{escape(x.get("buyer") or "")}</b></p>', f'<p><b>{escape(x.get("buyer") or "")}</b> · {escape(x["via"])}</p>', 1)
    return h


M.card = _card_it
_band = M.spain_band


def italy_band(lang, st, fdate, h="h2", crumbs="", ask=""):
    html = _band(lang, st, fdate, h, crumbs, ask)
    if not html:
        return ""
    t = TI[lang]
    chip = f'<p class="esp-fh" style="margin:16px 0 0;font-size:16px"><a href="{S[lang]["home"]}{t["slug"]}/"><b>{M.fmt(st.get("ti", 0), lang)} {t["chip"]}</b> →</a></p>'
    html = html.replace('<p class="esp-src">', chip + '<p class="esp-src">', 1)
    return html.replace('id="espana"', 'id="italia"', 1)


M.spain_band = italy_band
_finder = M.finder


def _finder_it(lang, st, CPV, money, level="", region="", ti=False):
    return _finder(lang, st, CPV, money, level, region).replace('id="finder"', f'id="finder" data-country="it"{" data-ti=1" if ti else ""}', 1)


M.finder = _finder_it


def build(write, page, why_box_unused, ctx):
    """Same ctx as build_spain.build. Writes the Italy pages and /assets/italy.js; returns stats (or None without data)."""
    recs, st = M.load(ctx["data_dir"])
    if not recs:
        print("Italy: no data, section skipped")
        return None
    written = {}

    def w(path, html, *a):
        written[path] = True
        write(path, html, *a)

    st2 = M.build(w, page, None, ctx)
    js_file = ctx["site_dir"] / "assets" / "spain.js"
    # M.build wrote the finder script as spain.js: move it to italy.js (the Spanish one is written again by build_spain)
    (ctx["site_dir"] / "assets" / "italy.js").write_text(js_file.read_text(encoding="utf-8"), encoding="utf-8")
    # IT / digital page
    for lang in ("en", "es"):
        t, ti, o = S[lang], TI[lang], TI["es" if lang == "en" else "en"]
        rs = [x for x in recs if x.get("ti")]
        upd = ctx["fdate"](st["updated"][:10], lang)
        crumbs = f'<div class="crumbs"><a href="{t["tenders_home"]}">{t["crumbs"]}</a> › <a href="{t["home"]}">{t["h_short"]}</a></div>'
        cards = "".join(M.card(x, lang, ctx["T"], ctx["MON"], ctx["money"], ctx["cpv_label"], ctx["help_url"]) for x in rs[:M.STATIC_CAP])
        lead = ti["lead"].format(n=M.fmt(len(rs), lang))
        b = (f'<main><section class="hero"><div class="wrap">{crumbs}<p class="kicker">{t["kicker"]} · {upd}</p><h1>{escape(ti["h1"])}</h1><p class="lead">{lead}</p>'
             f'<div class="actions"><a class="btn" href="{t["home"]}?ti=1#finder">{t["open_finder"]}</a></div></div></section>'
             f'<div class="wrap"><div class="resbar"><span><strong>{M.fmt(len(rs), lang)}</strong> {t["count"]}</span></div>{cards}</div></main>')
        path, alt = f'{t["home"]}{ti["slug"]}/', f'{S["es" if lang == "en" else "en"]["home"]}{o["slug"]}/'
        write(path, page(lang, f"{ti['h1']} ({M.fmt(len(rs), lang)}) | Ullswater Investments", lead, path, b, alt))
    FM.build_fichas(write, page, ctx)
    print(f"Italy: {len(recs):,} open tenders, {len(written)} pages + IT page, {len(FM.FICHAS)} AI fichas")
    return st2
