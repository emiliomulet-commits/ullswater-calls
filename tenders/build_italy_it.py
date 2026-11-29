"""Italian-language version of the Italy section: /it/italia/ (same pages, cards, tags and finder as /es/italia/ and /italy/).

Pages: /it/italia/ · /it/italia/<livello>/ · /it/italia/<regione>/ · /it/italia/informatica/ · script /assets/italy-it.js.
With the header, menu and footer of the Italian www (shell.json "it"), hreflang it / es / en between the three versions.

How: build_italy.py is loaded a second time (its own copy of build_spain.py); in that copy the Spanish slot ("es") of every text
table is replaced with Italian, then its build runs and only the /it/ pages are kept. The Spanish and English pages are untouched.
AI fichas stay in Spanish (/es/italia/licitacion/<id>/) and are linked from the Italian cards.
"""
import importlib.util
import json
from html import escape
from pathlib import Path

_spec = importlib.util.spec_from_file_location("build_italy_it_core", Path(__file__).resolve().parent / "build_italy.py")
C = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(C)
M = C.M
M.FICHA_LBL = dict(M.FICHA_LBL, es="Scheda Ullswater (ES)")
C.FM.build_fichas = lambda *a, **k: None  # the Spanish copy writes them

HOME = "/it/italia/"
MON_IT = ["gen", "feb", "mar", "apr", "mag", "giu", "lug", "ago", "set", "ott", "nov", "dic"]
MESI = ["gennaio", "febbraio", "marzo", "aprile", "maggio", "giugno", "luglio", "agosto", "settembre", "ottobre", "novembre", "dicembre"]
CPV_IT = {
    "03": "Prodotti agricoli e della pesca", "09": "Petrolio, combustibili, elettricità ed energia", "14": "Prodotti minerari", "15": "Alimenti e bevande",
    "16": "Macchine agricole", "18": "Abbigliamento e calzature", "19": "Pelle, tessili e plastica", "22": "Stampati e pubblicazioni", "24": "Prodotti chimici",
    "30": "Macchine per ufficio e computer", "31": "Macchine e apparecchi elettrici", "32": "Radio, TV, telecomunicazioni", "33": "Apparecchiature mediche e farmaci",
    "34": "Veicoli e trasporti", "35": "Sicurezza, difesa e antincendio", "37": "Strumenti musicali, sport e giochi", "38": "Apparecchi di laboratorio e ottici",
    "39": "Mobili e arredamento", "41": "Acqua", "42": "Macchinari industriali", "43": "Macchine per miniere e costruzioni", "44": "Materiali da costruzione",
    "45": "Lavori di costruzione", "48": "Software e sistemi informatici", "50": "Riparazione e manutenzione", "51": "Installazione",
    "55": "Alberghi e ristorazione", "60": "Servizi di trasporto", "63": "Servizi logistici e di viaggio", "64": "Poste e telecomunicazioni",
    "65": "Servizi di pubblica utilità", "66": "Servizi finanziari e assicurativi", "70": "Servizi immobiliari", "71": "Architettura e ingegneria",
    "72": "Servizi informatici", "73": "Ricerca e sviluppo", "75": "Servizi della pubblica amministrazione", "76": "Servizi per l'industria petrolifera",
    "77": "Servizi agricoli e forestali", "79": "Servizi alle imprese", "80": "Istruzione e formazione", "85": "Sanità e servizi sociali",
    "90": "Rifiuti, pulizia e ambiente", "92": "Servizi ricreativi e culturali", "98": "Altri servizi",
}
PROC_IT = {"Abierto": "Aperta", "Sondeo de mercado (invitación posterior)": "Indagine di mercato (invito successivo)", "Restringido": "Ristretta",
           "Otro (una fase)": "Altra (una fase)", "Licitación con negociación": "Competitiva con negoziazione",
           "Anuncio previo con convocatoria": "Preinformazione con indizione", "Otro (varias fases)": "Altra (più fasi)"}

S = M.S
S["es"] = dict(S["es"],
    home=HOME, tenders_home="https://www.ullswaterinvestments.com/it/", crumbs="Ullswater Investments", h_short="Italia", kicker="Gare d'appalto pubbliche in Italia", new="Novità",
    h1="Tutte le gare d'appalto pubbliche aperte in Italia, dai ministeri al più piccolo comune",
    lead=("Ogni giorno leggiamo la Piattaforma di Pubblicità a Valore Legale dell'Autorità Nazionale Anticorruzione (ANAC), dove dal 2024 tutte le stazioni "
          "appaltanti italiane devono pubblicare i loro bandi, e pubblichiamo tutte le gare ancora aperte: Stato, regioni e sanità regionale, province, unioni di "
          "comuni e comuni, con scadenza, stazione appaltante, importo, CIG e link all'avviso ufficiale e ai documenti di gara. Circa la metà non è pubblicata su TED. Gratis."),
    s_open="gare aperte oggi", s_nat="gare statali", s_aut="regioni e sanità regionale", s_loc="locali (province, unioni, comuni)", s_soon="scadono nei prossimi 7 giorni",
    cta="Vedi le {n} gare aperte →", cta2="Per livello di amministrazione",
    src="Fonte: ANAC – Piattaforma di Pubblicità a Valore Legale (Banca Dati Nazionale dei Contratti Pubblici) · aggiornato il {d}",
    levels_h="Gare per livello di amministrazione", regions_h="Gare regionali e locali per regione", open_n="aperte",
    f_lvl="Livello", f_all_lvl="Tutti i livelli", f_reg="Regione", f_all_reg="Tutta Italia", f_q="Cerca",
    f_qph="Parola chiave, ente, comune, CIG o codice CPV, es. pulizia, software, Milano…", f_nat="Contratto", f_all_nat="Tutti i contratti",
    f_cpv="Settore (CPV)", f_all_cpv="Tutti i settori", f_dl="Scadenza", f_any="Qualsiasi scadenza", f_d=["Entro 7 giorni", "Entro 15 giorni", "Entro 30 giorni"],
    f_val="Importo", f_any_val="Qualsiasi importo", count="gare con questi filtri", reset="Togli i filtri", more="Vedi altre", loading="Caricamento delle gare…",
    empty="Nessuna gara con questi filtri. Prova un'altra parola o un'altra regione.", deadline="Scadenza", value="Importo (IVA esclusa)",
    portal="Avviso ufficiale (ANAC) ↗", help="Partecipa con il nostro supporto", lvl_h1="Gare {l}",
    lvl_lead="{n} gare aperte. {x} Qui sotto quelle che scadono prima; usa il motore di ricerca per filtrare.",
    reg_h1="Gare d'appalto pubbliche in {r}",
    reg_lead="{n} gare aperte della Regione {r}, della sua sanità e degli enti locali (province, unioni di comuni e comuni). Le gare statali sono elencate a parte.",
    open_finder="Apri nel motore di ricerca →", in_region="in", band_more="Tutti i livelli dell'amministrazione", about_h="Su questo elenco",
    about=("Dati della Piattaforma di Pubblicità a Valore Legale di ANAC, la pubblicazione ufficiale degli avvisi dei contratti pubblici in Italia dal 1° gennaio 2024. "
           "Mostriamo bandi, avvisi di preinformazione con indizione e indagini di mercato con scadenza futura; l'elenco si aggiorna due volte al giorno. Gli "
           "affidamenti diretti non sono gare e non sono inclusi. Il livello di amministrazione è dedotto dal nome dell'ente. I documenti di gara sono sulla "
           "piattaforma telematica di ogni stazione appaltante (link «Documenti»). Leggi sempre l'avviso ufficiale e i documenti di gara prima di partecipare."),
    why_h="Come Ullswater ti aiuta a vincere gare pubbliche in Italia",
    why=["<b>Decisione di partecipare in 48 ore.</b> Leggiamo disciplinare e capitolato e ti diciamo se conviene, quali requisiti servono e quali sono i rischi.",
         "<b>Redazione dell'offerta.</b> Offerta tecnica, strategia sui criteri di aggiudicazione, offerta economica e documentazione amministrativa (DGUE, FVOE, dichiarazioni).",
         "<b>Partner.</b> Troviamo partner per RTI, consorzi, avvalimento o subappalto per raggiungere i requisiti richiesti."],
    title="Gare d'appalto pubbliche in Italia: {n} aperte per livello di amministrazione | Ullswater Investments",
    ask_ph="Chiedi all'IA delle gare in Italia, es. informatica degli ospedali lombardi…",
    ask_q=["Gare di informatica in Italia che scadono questo mese", "Pulizie nei comuni della Lombardia", "Lavori sopra 1 milione in Campania", "Come si partecipa a una gara pubblica in Italia?"],
)
LV_IT = {"nacional": ("Statali (amministrazione centrale)", "statali", "Statali"),
         "autonomico": ("Regioni, province autonome e sanità regionale", "regionali", "Regionali"),
         "diputacion": ("Province e città metropolitane", "province", "Province"),
         "comarca": ("Unioni di comuni, comunità montane e centrali di committenza", "unioni-di-comuni", "Unioni di comuni"),
         "ayuntamiento": ("Comuni", "comuni", "Comuni"),
         "otros": ("Altri enti (università, scuole, società pubbliche)", "altri-enti", "Altri enti")}
LV_ES_SLUG = {k: v[3] for k, v in M.LV.items()}
LV_EN_SLUG = {k: v[2] for k, v in M.LV.items()}
for k, (lab, sl, short) in LV_IT.items():
    v = list(M.LV[k])
    v[1], v[3], v[5] = lab, sl, short
    M.LV[k] = tuple(v)
M.LV_LEAD = {k: (v[0], it) for (k, v), it in zip(M.LV_LEAD.items(), [
    "Ministeri, agenzie statali, Forze armate e di polizia, Consip, INPS, INAIL, ANAS, RFI, autorità portuali, CNR e altri enti nazionali.",
    "Le 20 regioni e le province autonome di Trento e Bolzano, le loro agenzie e centrali di acquisto (ARIA, Intercent-ER, SoReSa…) e la sanità regionale (ASL, ospedali).",
    "Province, città metropolitane (Roma, Milano, Napoli, Torino…) e liberi consorzi comunali della Sicilia.",
    "Unioni di comuni, comunità montane e centrali uniche di committenza (CUC, SUA) che bandiscono gare per più comuni.",
    "Tutti i comuni italiani, compresa Roma Capitale e le grandi città.",
    "Università, scuole, camere di commercio, società pubbliche e altri enti del settore pubblico."])}
M.LVL_H1_ES = {"nacional": "statali (amministrazione centrale)", "autonomico": "delle regioni e della sanità regionale", "diputacion": "di province e città metropolitane",
               "comarca": "di unioni di comuni e centrali di committenza", "ayuntamiento": "dei comuni", "otros": "di altri enti pubblici"}
M.rname = lambda r, lang: M.REGION_EN.get(r, r) if lang == "en" else r
IT_TAG = {"size": {"s": "Piccola (< 100.000 €)", "m": "Media (100.000 € – 1 M€)", "l": "Grande (1–5 M€)", "xl": "Molto grande (> 5 M€)"},
          "dl": {"7": "Scade entro 7 giorni", "15": "Scade entro 15 giorni", "30": "Scade entro 30 giorni", "later": "Scade tra oltre 30 giorni"},
          "funds": {"ngeu": "PNRR / Next Generation EU", "eu": "Fondi UE", "none": "Senza fondi UE"},
          "lots": {"y": "Suddivisa in lotti", "n": "Lotto unico"}, "award": {"price": "Solo prezzo", "quality": "Qualità e prezzo"}}
for g, d in IT_TAG.items():
    for k, v in d.items():
        M.TAG[g][k] = (M.TAG[g][k][0], v)
M.TAG["conc"] = (M.TAG["conc"][0], "Concessione")
M.NAT = {k: (v[0], {"works": "Lavori", "supplies": "Forniture", "services": "Servizi", "other": "Altro"}[k]) for k, v in M.NAT.items()}
M.FLAB["es"] = dict(f_size="Dimensione", f_all_size="Qualsiasi dimensione", f_proc="Procedura", f_all_proc="Qualsiasi procedura", f_funds="Fondi UE",
                    f_all_funds="Con o senza", f_lots="Lotti", f_all_lots="Con o senza", f_award="Aggiudicazione", f_all_award="Qualsiasi criterio", lots_n="{n} lotti")
C.DOCS["es"] = "Documenti ↗"
TI_SLUG_ES = C.TI["es"]["slug"]
C.TI["es"] = dict(tag="Informatica e digitale", h1="Gare di informatica, software e servizi digitali in Italia", slug="informatica",
                  lead="{n} gare italiane aperte per apparecchiature informatiche, software, cloud, reti, telecomunicazioni, dati, cybersicurezza e servizi digitali (selezionate per codice CPV e titolo).",
                  chip="gare di informatica e digitale")
M.JS = M.JS.replace("'Licitación: '", "'Gara: '")


def _twins(path):
    """/it/italia/<slug>/ → (es path, en path)."""
    rest = path[len(HOME):].strip("/")
    es, en = rest, rest
    for k, (_, sl, _s) in LV_IT.items():
        if rest == sl:
            es, en = LV_ES_SLUG[k], LV_EN_SLUG[k]
    if rest == "informatica":
        es, en = TI_SLUG_ES, "it"
    for r in M.REGION_EN:
        if rest == M.slug(r):
            en = M.slug(M.REGION_EN[r])
    tail = lambda s: s + "/" if s else ""  # noqa: E731
    return "/es/italia/" + tail(es), "/italy/" + tail(en)


TEXT_FIX = [("<h1>Licitaciones ", "<h1>Gare "), ("<title>Licitaciones ", "<title>Gare "), ('"name": "Licitaciones ', '"name": "Gare ')]


def build(write, page, ctx):
    """Writes the /it/italia/ pages and /assets/italy-it.js. ctx = the Italy ctx of build_tenders plus shell (www_shell)."""
    sh = ctx["shell"]() if ctx.get("shell") else None
    if not sh or "it" not in sh:
        print("Italy (it): no Italian header in www shell.json, section skipped")
        return
    base = ctx["base"]
    fdate0, cpv0, ask0 = ctx["fdate"], ctx["cpv_label"], ctx["ask"]
    c2 = dict(ctx)
    c2["MON"] = dict(ctx["MON"], es=MON_IT)
    c2["fdate"] = lambda iso, lang: (lambda d: f"{d.day} {MESI[d.month - 1]} {d.year}")(__import__("datetime").date.fromisoformat(iso)) if lang == "es" else fdate0(iso, lang)
    c2["cpv_label"] = lambda code, lang: CPV_IT.get(str(code or "")[:2], "") if lang == "es" else cpv0(code, lang)
    c2["CPV"] = {k: (v[0], CPV_IT.get(k, v[1])) for k, v in ctx["CPV"].items()}
    c2["ask"] = lambda lang, qs=None, ph=None, sid="": ask0(lang, qs, ph, sid).replace('/es/"', '/it/"').replace('Preguntar a la IA', "Chiedi all'IA")
    pre, post = sh["es"]["header"].split("<!--LANG-->", 1) if "<!--LANG-->" in sh["es"]["header"] else (sh["es"]["header"], "")
    n = [0]

    def page_it(lang, title, desc, path, body, alt=None, jsonld=None, robots=None):
        if lang != "es" or not path.startswith(HOME):
            return ""
        for a, b in PROC_IT.items():
            body = body.replace(f"<span>{escape(a)}</span>", f"<span>{escape(b)}</span>")
        html = page("es", title, desc, path, body, None, jsonld, robots)
        es_p, en_p = _twins(path)
        nav = (f'<nav class="lang" aria-label="Lingua"><a href="{path}" hreflang="it" lang="it" aria-current="true">IT</a>'
               f'<a href="{es_p}" hreflang="es" lang="es">ES</a><a href="{en_p}" hreflang="en" lang="en">EN</a></nav>')
        i = html.find(pre)
        j = html.find(post, i + len(pre)) if post else i + len(pre)
        if i >= 0 and j >= 0:
            html = html[:i] + sh["it"]["header"].replace("<!--LANG-->", nav) + html[j + len(post):]
        html = html.replace(sh["es"]["footer"], sh["it"]["footer"], 1)
        hre = (f'<link rel="alternate" hreflang="it" href="{base}{path}"><link rel="alternate" hreflang="es" href="{base}{es_p}">'
               f'<link rel="alternate" hreflang="en" href="{base}{en_p}"><link rel="alternate" hreflang="x-default" href="{base}{en_p}">')
        html = html.replace(f'<link rel="canonical" href="{base}{path}">', f'<link rel="canonical" href="{base}{path}">{hre}', 1)
        html = (html.replace('<html lang="es">', '<html lang="it">', 1).replace('content="es_ES"', 'content="it_IT"', 1)
                .replace('"inLanguage": "es"', '"inLanguage": "it"').replace('src="/assets/italy.js"', 'src="/assets/italy-it.js"'))
        for a, b in TEXT_FIX:
            html = html.replace(a, b)
        return html

    def write_it(path, html, *a):
        if html and path.startswith(HOME):
            n[0] += 1
            write(path, html, *a)

    C.build(write_it, page_it, None, c2)
    js = (ctx["site_dir"] / "assets" / "italy.js").read_text(encoding="utf-8")
    proc = json.dumps(PROC_IT, ensure_ascii=False)
    js = js.replace("o.push([b==='7'?'dl':'',G.dl[b]]);if(x.procedure)o.push(['',esc(x.procedure)]);",
                    f"o.push([b==='7'?'dl':'',G.dl[b]]);if(x.procedure)o.push(['',esc(L==='es'&&{proc}[x.procedure]||x.procedure)]);", 1)
    (ctx["site_dir"] / "assets" / "italy-it.js").write_text(js, encoding="utf-8")
    print(f"Italy (it): {n[0]} Italian pages")
