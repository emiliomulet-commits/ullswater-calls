"""Portugal section of tenders.ullswaterinvestments.com: Portuguese public tenders by level of government (data: fetch_portugal.py, Portal BASE).

Pages (EN + ES), same layout, tags and finder as the Spain and Italy sections (build_spain.py):
  /es/portugal/ and /portugal/                     promo block, levels, districts and the finder
  /es/portugal/<nivel>/ and /portugal/<level>/     Estado, Azores y Madeira, intermunicipales, freguesias, municipios, otros
  /es/portugal/<distrito>/ and /portugal/<district>/  one page per district (municipalities, parishes and other local buyers)
  /es/portugal/ti/ and /portugal/it/               IT and digital tenders (the V-Valley selector, first filter: CPV + title)
Also portugal_band(lang): the promo block for the home of this site. Tender titles stay in Portuguese (official text).

Like build_italy.py: build_spain.py is loaded again under another name and its country tables are replaced.
"""
import importlib.util
import json
from html import escape
from pathlib import Path

_spec = importlib.util.spec_from_file_location("build_spain_pt", Path(__file__).resolve().parent / "build_spain.py")
M = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(M)



def _fichas_module():
    """AI fichas of Portuguese IT tenders (tools/ficha_ai_pt.py → tenders/fichas_pt/<id>/, DeepSeek through Fluence, Emilio 30-11-2026):
    the Spanish ficha pages, hub and JSON, built by another copy of build_spain.py with paths and country words switched to Portugal
    (/es/portugal/licitacion/<id>/, /es/portugal/fichas/). Same idea as build_italy._fichas_module."""
    import types
    src = (Path(__file__).resolve().parent / "build_spain.py").read_text(encoding="utf-8")
    reps = [
        ('parent / "fichas"\n', 'parent / "fichas_pt"\n'), ('"fichas_compare"', '"fichas_compare_pt"'),
        ("/es/espana/licitacion/", "/es/portugal/licitacion/"), ("/es/espana/fichas/", "/es/portugal/fichas/"),
        ('"data" / "es" / "fichas"', '"data" / "pt" / "fichas"'), ("/data/es/fichas/", "/data/pt/fichas/"),
        ('"docs" / "es"', '"docs" / "pt"'), ("/docs/es/", "/docs/pt/"),
        ('"Licitaciones › España"', '"Licitaciones › Portugal"'), ('<a href="/es/espana/">España</a>', '<a href="/es/portugal/">Portugal</a>'),
        ('"name": "España", "item": base + "/es/espana/"', '"name": "Portugal", "item": base + "/es/portugal/"'),
        ("/es/espana/", "/es/portugal/"), ("licitaciones públicas de España", "licitaciones públicas de Portugal"),
        ("licitaciones de España analizadas", "licitaciones de Portugal analizadas"),
        ("en la Plataforma de Contratación del Sector Público, ", "en el Portal BASE, en el Diário da República y en la plataforma electrónica de cada licitación, "),
        ("'<p>Ha leído todos los documentos oficiales y te contesta citando el documento y la página.</p>'", "'<p>' + _ask_note(f) + '</p>'"),
    ]
    for a, b in reps:
        assert a in src, f"build_spain.py changed, update build_portugal._fichas_module: {a!r}"
        src = src.replace(a, b)
    mod = types.ModuleType("build_spain_fichas_pt")
    mod.__file__ = str(Path(__file__).resolve().parent / "build_spain.py")
    mod._ask_note = lambda f: ("Ha leído el anuncio oficial del Diário da República (las peças do procedimento piden registro en la plataforma) y te contesta citando la fuente."
                               if f.get("only_notice") else "Ha leído el anuncio oficial y las peças do procedimento públicas, y te contesta citando el documento y la página.")
    exec(compile(src, mod.__file__, "exec"), mod.__dict__)  # noqa: S102  (our own file)
    return mod


FM = _fichas_module()
M.FICHAS = FM.FICHAS
M.COMPARE = []
M.ficha_path = FM.ficha_path
M.build_fichas = lambda *a, **k: None
M.ti_count = lambda: 0  # the V-Valley promo of the Spanish pages is about Spain
M.hub_link = lambda lang: (
    "" if not FM.FICHAS else
    f'<p class="esp-fh" style="margin:16px 0 0;font-size:16px"><a href="{FM.FICHAS_HUB}">'
    + (f"<b>{len(FM.FICHAS)} Portuguese IT tenders read by Ullswater</b>: factsheet and PDF (Spanish) →" if lang == "en"
       else f"<b>{len(FM.FICHAS)} licitaciones TI de Portugal analizadas por Ullswater</b>: ficha y PDF en español →") + "</a></p>")

M.LV = {  # key: (EN label, ES label, EN slug, ES slug, EN short, ES short) — keys shared with Spain so the band and finder work unchanged
    "nacional": ("National (State administration, health service, State companies)", "Estatales (Administración del Estado, sanidad pública y empresas del Estado)",
                 "national", "estatales", "State", "Estatales"),
    "autonomico": ("Autonomous regions (Azores and Madeira)", "Regiones autónomas (Azores y Madeira)", "regional", "regiones-autonomas", "Azores and Madeira", "Azores y Madeira"),
    "diputacion": ("Metropolitan areas and intermunicipal bodies", "Áreas metropolitanas y entidades intermunicipales", "intermunicipal", "intermunicipales",
                   "Intermunicipal", "Intermunicipales"),
    "comarca": ("Parishes (freguesias)", "Freguesias (parroquias)", "parishes", "freguesias", "Parishes", "Freguesias"),
    "ayuntamiento": ("Municipalities (câmaras municipais)", "Municipios (câmaras municipais)", "municipal", "municipios", "Municipalities", "Municipios"),
    "otros": ("Other public bodies (universities, schools, foundations, public companies)", "Otros organismos (universidades, escuelas, fundaciones, empresas públicas)",
              "other", "otros", "Other", "Otros"),
}
M.LV_LEAD = {
    "nacional": ("Ministries, directorates-general, public institutes, the Armed Forces and police, the national health service (ULS, hospitals, SPMS), "
                 "Infraestruturas de Portugal, CP, Águas de Portugal and other State bodies and companies.",
                 "Ministerios, direcciones generales, institutos públicos, Fuerzas Armadas y policía, el Servicio Nacional de Salud (ULS, hospitales, SPMS), "
                 "Infraestruturas de Portugal, CP, Águas de Portugal y otros organismos y empresas del Estado."),
    "autonomico": ("The regional governments of the Azores and Madeira, their regional secretariats, directorates and health services.",
                   "Los gobiernos regionales de Azores y Madeira, sus secretarías y direcciones regionales y su sanidad."),
    "diputacion": ("The metropolitan areas of Lisbon and Porto, the 21 intermunicipal communities (CIM) and intermunicipal services and companies (water, waste, transport).",
                   "Las áreas metropolitanas de Lisboa y Oporto, las 21 comunidades intermunicipales (CIM) y los servicios y empresas intermunicipales (agua, residuos, transporte)."),
    "comarca": ("The 3,000 parishes (juntas de freguesia and their unions), the smallest level of local government.",
                "Las 3.000 freguesias (juntas de freguesia y sus uniones), el nivel más pequeño de la administración local."),
    "ayuntamiento": ("The 308 municipalities (câmaras municipais), their municipal services (SMAS) and municipal companies.",
                     "Los 308 municipios (câmaras municipais), sus servicios municipalizados (SMAS) y sus empresas municipales."),
    "otros": ("Universities, polytechnics, schools, foundations, misericórdias, associations and other public-sector bodies.",
              "Universidades, politécnicos, escuelas, fundaciones, misericórdias, asociaciones y otras entidades del sector público."),
}
M.LVL_H1_ES = {"nacional": "estatales en Portugal (Administración del Estado)", "autonomico": "de las regiones autónomas de Azores y Madeira",
               "diputacion": "de áreas metropolitanas y entidades intermunicipales de Portugal", "comarca": "de freguesias (parroquias) de Portugal",
               "ayuntamiento": "de municipios portugueses", "otros": "de otros organismos públicos portugueses"}
M.REGION_EN = {"Lisboa": "Lisbon", "Açores": "Azores"}  # district names (slugs drop the accents: /portugal/braganca/)
REGION_ES = {"Porto": "Oporto", "Açores": "Azores", "Bragança": "Braganza"}
M.rname = lambda r, lang: M.REGION_EN.get(r, r) if lang == "en" else REGION_ES.get(r, r)

S = M.S
S["en"].update(
    home="/portugal/", other="/es/portugal/", h_short="Portugal", kicker="Public tenders in Portugal",
    h1="Every open public tender in Portugal, from the ministries to the smallest parish",
    lead=("Every day we read Portal BASE, where every Portuguese contracting authority has to publish its procedure notices (also published in the "
          "Diário da República), and list every tender still open for bids: State and health service, Azores and Madeira, intermunicipal bodies, "
          "municipalities and parishes, with deadline, buyer, value, CPV code and links to the official notice and the tender documents. Free."),
    s_nat="State tenders", s_aut="Azores and Madeira", s_loc="local (intermunicipal, municipalities, parishes)",
    src="Source: Portal BASE (IMPIC) – procedure notices published in the Diário da República · updated {d}",
    regions_h="Local tenders by district", f_reg="District", f_all_reg="All of Portugal",
    f_qph="Keyword, buyer, town or CPV code, e.g. limpeza, software, Porto…",
    lvl_h1="{l}: open public tenders in Portugal",
    reg_h1="Public tenders in {r} (Portugal)",
    reg_lead="{n} open tenders of the municipalities, parishes and other regional and local buyers of {r}. State tenders are listed apart.",
    about=("Data from Portal BASE (IMPIC, the Portuguese public procurement institute), which publishes the procedure notices of every Portuguese contracting "
           "authority together with the Diário da República (2nd series). We list public tenders (concursos públicos), limited tenders with prior "
           "qualification and other procedures with a notice whose deadline is still ahead; the list is refreshed every day. Direct awards and prior "
           "consultations without a notice are not calls for tender and are not listed. The level of government and the district are inferred from the "
           "buyer's name. Tender documents are on each buyer's e-procurement platform (link «Documents»). Always read the official notice and the "
           "tender documents before bidding."),
    why_h="Bidding for Portuguese public contracts with Ullswater",
    why=["<b>Bid / no-bid in 48 h.</b> We read the programa do procedimento and the caderno de encargos and tell you if it is worth bidding, what you need and the risks.",
         "<b>Offer writing.</b> Technical offer, award-criteria strategy, economic offer and the documents for the e-procurement platform (DEUCP, declarations).",
         "<b>Spanish companies in Portugal.</b> Many tenders are a few kilometres from Galicia, Castile and León, Extremadura and Andalusia: we help you bid with a Portuguese partner or on your own."],
    title="Public tenders in Portugal: {n} open tenders by level of government | Ullswater Investments",
    ask_ph="Ask the AI about Portuguese public tenders, e.g. IT tenders of Porto hospitals…",
    ask_q=["IT tenders in Portugal closing this month", "Cleaning tenders of municipalities in the Porto district", "Works tenders above €1M in the Algarve", "How do I bid for a Portuguese public tender?"],
    portal="Official notice (BASE) ↗",
)
S["es"].update(
    home="/es/portugal/", other="/portugal/", h_short="Portugal", kicker="Licitaciones públicas en Portugal",
    h1="Todas las licitaciones públicas abiertas en Portugal, de los ministerios a la última freguesia",
    lead=("Cada día revisamos el Portal BASE, donde todas las administraciones portuguesas tienen que publicar sus anuncios de licitación (que salen también "
          "en el Diário da República), y publicamos todas las que siguen en plazo: Estado y sanidad pública, Azores y Madeira, entidades intermunicipales, "
          "municipios y freguesias, con plazo, órgano de contratación, importe, código CPV y enlaces al anuncio oficial y a los pliegos. Gratis y en español."),
    s_nat="licitaciones estatales", s_aut="Azores y Madeira", s_loc="locales (intermunicipales, municipios, freguesias)",
    src="Fuente: Portal BASE (IMPIC) – anuncios de procedimiento publicados en el Diário da República · actualizado el {d}",
    regions_h="Licitaciones locales por distrito", f_reg="Distrito", f_all_reg="Todo Portugal",
    f_qph="Palabra clave, organismo, municipio o código CPV, p. ej. limpeza, software, Porto…",
    reg_h1="Licitaciones públicas en {r} (Portugal)",
    reg_lead="{n} licitaciones abiertas de los municipios, freguesias y otros organismos regionales y locales de {r}. Las del Estado se listan aparte.",
    about=("Datos del Portal BASE (IMPIC, el instituto portugués de la contratación pública), que publica los anuncios de procedimiento de todas las "
           "administraciones portuguesas junto con el Diário da República (2.ª serie). Mostramos concursos públicos, concursos limitados por "
           "precalificación y otros procedimientos con anuncio cuyo plazo sigue abierto; el listado se actualiza cada día. Los ajustes directos y las "
           "consultas previas sin anuncio no son licitaciones y no se incluyen. El nivel de administración y el distrito se deducen del nombre del "
           "órgano. Los pliegos están en la plataforma electrónica de cada órgano (enlace «Pliegos»). Lee siempre el anuncio oficial y los pliegos antes de presentarte."),
    why_h="Cómo te ayuda Ullswater a ganar contratos públicos en Portugal",
    why=["<b>Decisión de presentarse en 48 h.</b> Leemos el programa do procedimento y el caderno de encargos y te decimos si merece la pena, qué necesitas y qué riesgos hay.",
         "<b>Redacción de la oferta.</b> Oferta técnica, estrategia ante los criterios, oferta económica y documentación para la plataforma electrónica (DEUCP, declaraciones).",
         "<b>Empresas españolas en Portugal.</b> Muchas licitaciones están a pocos kilómetros de Galicia, Castilla y León, Extremadura y Andalucía: te ayudamos a presentarte con un socio portugués o por tu cuenta."],
    title="Licitaciones públicas en Portugal: {n} abiertas por nivel de administración | Ullswater Investments",
    ask_ph="Pregunta a la IA por licitaciones en Portugal, p. ej. informática de hospitales de Oporto…",
    ask_q=["Licitaciones de informática en Portugal que cierran este mes", "Limpieza en municipios del distrito de Oporto", "Obras de más de 1 millón en el Algarve", "¿Cómo me presento a una licitación pública en Portugal?"],
    portal="Anuncio oficial (BASE) ↗",
)
DOCS = {"en": "Documents ↗", "es": "Pliegos ↗"}
DR = {"en": "Diário da República (PDF) ↗", "es": "Diário da República (PDF) ↗"}
TI = {"en": dict(tag="IT and digital", h1="IT, software and digital tenders in Portugal", slug="it",
                 lead="{n} open Portuguese tenders for IT equipment, software, cloud, networks, telecoms, data, cybersecurity and digital services (selected by CPV code and title). Tender titles are in Portuguese.",
                 chip="IT and digital tenders"),
      "es": dict(tag="Informática y digital", h1="Licitaciones de informática, software y servicios digitales en Portugal", slug="ti",
                 lead="{n} licitaciones portuguesas abiertas de equipos informáticos, software, cloud, redes, telecomunicaciones, datos, ciberseguridad y servicios digitales (seleccionadas por código CPV y título). Los títulos están en portugués.",
                 chip="licitaciones TI y digitales")}
SRC_FIX = [("https://contrataciondelsectorpublico.gob.es/", "https://www.base.gov.pt/"), ("/data/es/spain.json", "/data/pt/portugal.json")]

# The finder script: same as Spain, reading Portuguese data, with «Documents» and «Diário da República» links, an IT tag and the ti= filter.
M.JS = (M.JS.replace("/data/es/spain.json", "/data/pt/portugal.json").replace("/es/espana/licitacion/", "/es/portugal/licitacion/")
        .replace("https://contrataciondelsectorpublico.gob.es/", "https://www.base.gov.pt/")
        .replace("+T.portal+'</a>", "+T.portal+'</a>'+(x.docs?'<a class=\"more\" href=\"'+esc(x.docs)+'\" target=\"_blank\" rel=\"noopener\">'+T.docs+'</a>':'')"
                 "+(x.dr?'<a class=\"more\" href=\"'+esc(x.dr)+'\" target=\"_blank\" rel=\"noopener\">'+T.dr+'</a>':'')+'", 1)
        .replace("if(x.award)o.push(['',G.award[x.award]]);return o}", "if(x.award)o.push(['',G.award[x.award]]);if(x.ti)o.push(['eu',T.ti]);return o}")
        .replace("rows=data.filter(function(x){", "var TIF=new URLSearchParams(location.search).get('ti')||box.getAttribute('data-ti');rows=data.filter(function(x){if(TIF&&!x.ti)return false;"))
assert "/data/pt/portugal.json" in M.JS and "T.docs" in M.JS and "T.dr" in M.JS and "TIF" in M.JS and "x.ti" in M.JS, "build_spain.JS changed: update build_portugal.py"
_js = M.js


def _js_pt(CPV, MON, support):
    s = _js(CPV, MON, support)
    for lang in ("en", "es"):
        lab = json.dumps({"docs": DOCS[lang], "dr": DR[lang], "ti": TI[lang]["tag"]}, ensure_ascii=False)[1:-1]
        s = s.replace(f'"{lang}": {{"deadline"', f'"{lang}": {{{lab}, "deadline"', 1)
    # district names in the cards: Spanish names in ES, English in EN
    s = s.replace('"reg": {}', '"reg": ' + json.dumps(REGION_ES, ensure_ascii=False), 1)
    return s


M.js = _js_pt


def _load(data_dir):
    f, s = data_dir / "pt" / "portugal.json", data_dir / "pt" / "stats.json"
    if not f.exists() or not s.exists():
        return None, None
    recs, st = json.loads(f.read_text(encoding="utf-8")), json.loads(s.read_text(encoding="utf-8"))
    from collections import Counter
    st["procedures"] = [p for p, _ in Counter(x.get("procedure") for x in recs if x.get("procedure")).most_common()]
    return recs, st


M.load = _load
_card = M.card


def _card_pt(x, lang, *a):
    h = _card(x, lang, *a)
    links = "".join(f'<a class="more" href="{escape(x[k])}" target="_blank" rel="noopener">{lab[lang]}</a>' for k, lab in (("docs", DOCS), ("dr", DR)) if x.get(k))
    if links:
        h = h.replace(f'{S[lang]["portal"]}</a>', f'{S[lang]["portal"]}</a>{links}', 1)
    if x.get("ti"):
        h = h.replace('<div class="facts">', f'<div class="facts"><span class="tg eu">{TI[lang]["tag"]}</span>', 1)
    return h


M.card = _card_pt
_band = M.spain_band


def portugal_band(lang, st, fdate, h="h2", crumbs="", ask=""):
    html = _band(lang, st, fdate, h, crumbs, ask)
    if not html:
        return ""
    t = TI[lang]
    chip = f'<p class="esp-fh" style="margin:16px 0 0;font-size:16px"><a href="{S[lang]["home"]}{t["slug"]}/"><b>{M.fmt(st.get("ti", 0), lang)} {t["chip"]}</b> →</a></p>'
    html = html.replace('<p class="esp-src">', chip + '<p class="esp-src">', 1)
    return html.replace('id="espana"', 'id="portugal"', 1)


M.spain_band = portugal_band
_finder = M.finder


def _finder_pt(lang, st, CPV, money, level="", region="", ti=False):
    return _finder(lang, st, CPV, money, level, region).replace('id="finder"', f'id="finder" data-country="pt"{" data-ti=1" if ti else ""}', 1)


M.finder = _finder_pt


def build(write, page, why_box_unused, ctx):
    """Same ctx as build_spain.build. Writes the Portugal pages and /assets/portugal.js; returns stats (or None without data)."""
    recs, st = M.load(ctx["data_dir"])
    if not recs:
        print("Portugal: no data, section skipped")
        return None
    written = {}

    def w(path, html, *a):
        for a_, b_ in SRC_FIX:
            html = html.replace(a_, b_)
        written[path] = True
        write(path, html, *a)

    st2 = M.build(w, page, None, ctx)
    js_file = ctx["site_dir"] / "assets" / "spain.js"
    # M.build wrote the finder script as spain.js: copy it to portugal.js (the Spanish one is written again by build_spain)
    (ctx["site_dir"] / "assets" / "portugal.js").write_text(js_file.read_text(encoding="utf-8"), encoding="utf-8")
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
        w(path, page(lang, f"{ti['h1']} ({M.fmt(len(rs), lang)}) | Ullswater Investments", lead, path, b, alt))
    FM.build_fichas(write, page, ctx)
    print(f"Portugal: {len(recs):,} open tenders, {len(written)} pages, {len(FM.FICHAS)} AI fichas")
    return st2
