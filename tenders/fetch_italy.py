#!/usr/bin/env python3
"""Italian public tenders (gare d'appalto) for tenders.ullswaterinvestments.com/es/italia/ and /italy/, by level of government.

Source: ANAC – Piattaforma di Pubblicità a Valore Legale (PVL). Since 1-1-2024 every Italian contract notice is published
there (it replaced the Gazzetta Ufficiale; above the EU thresholds ANAC also forwards it to TED). Public JSON API, no key,
the one used by the ANAC website itself:
  GET https://pubblicitalegale.anticorruzione.it/api/v0/avvisi?dataPubblicazioneStart=DD/MM/YYYY&dataPubblicazioneEnd=…
      &codiceScheda=<templates>&page=N&size=1000
  templates (GET /api/v0/map): 4 = bandi (calls for tender), 2 = prior information notices used as call for competition,
  5a / 5b = indagini di mercato (market consultations: firms apply and are then invited), 6 = lists of suppliers,
  7 = results, 8a = direct awards below threshold, 9 = pre-notice of direct award, 10 = modifications.
  GET /api/v0/avvisi/<idAvviso> = full notice (the CPV comes as "<code>_<label>"; the list only has the Italian label).

We keep templates 4, 2, 5a and 5b with a deadline today or later. Corrections (tipo "rettifica") replace the earlier notice of
the same procedure (idAppalto). Tender documents are on the e-procurement platform of each buyer (link in the notice).

Incremental: .cache/tenders/italy_pvl.json holds the open notices and the last publication day read; each run reads from
that day minus OVERLAP_DAYS. Without cache it reads DAYS_BACK days. CPV label → code map: tenders/data/cpv_it.json (seed)
+ cache; unknown labels are resolved from the full notice (at most CPV_LOOKUPS per run).

Writes site-tenders/data/it/italy.json (records with the same fields as spain.json + docs, ti) and stats.json.
"""
import json
import os
import re
import time
import unicodedata
import urllib.parse
import urllib.request
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "site-tenders" / "data" / "it"
CACHE = ROOT / ".cache" / "tenders"
SEED_CPV = Path(__file__).resolve().parent / "data" / "cpv_it.json"
API = "https://pubblicitalegale.anticorruzione.it/api/v0/avvisi"
PVL = "https://pubblicitalegale.anticorruzione.it"
UA = "Mozilla/5.0 (compatible; UllswaterTendersBot/1.0; +https://tenders.ullswaterinvestments.com/es/italia/)"
TEMPLATES = "4,2,5a,5b"
DAYS_BACK = int(os.environ.get("ITALY_DAYS_BACK", "150"))
OVERLAP_DAYS = 3
CPV_LOOKUPS = int(os.environ.get("ITALY_CPV_LOOKUPS", "400"))
LEVELS = ["nacional", "autonomico", "diputacion", "comarca", "ayuntamiento", "otros"]

REGIONS = ["Abruzzo", "Basilicata", "Calabria", "Campania", "Emilia-Romagna", "Friuli-Venezia Giulia", "Lazio", "Liguria", "Lombardia",
           "Marche", "Molise", "Piemonte", "Puglia", "Sardegna", "Sicilia", "Toscana", "Trentino-Alto Adige", "Umbria", "Valle d'Aosta", "Veneto"]
PROV = {  # province (NUTS 3 name as ANAC writes it) → region
    "Chieti": "Abruzzo", "L'Aquila": "Abruzzo", "Pescara": "Abruzzo", "Teramo": "Abruzzo",
    "Matera": "Basilicata", "Potenza": "Basilicata",
    "Catanzaro": "Calabria", "Cosenza": "Calabria", "Crotone": "Calabria", "Reggio Calabria": "Calabria", "Reggio di Calabria": "Calabria", "Vibo Valentia": "Calabria",
    "Avellino": "Campania", "Benevento": "Campania", "Caserta": "Campania", "Napoli": "Campania", "Salerno": "Campania",
    "Bologna": "Emilia-Romagna", "Ferrara": "Emilia-Romagna", "Forlì-Cesena": "Emilia-Romagna", "Modena": "Emilia-Romagna", "Parma": "Emilia-Romagna",
    "Piacenza": "Emilia-Romagna", "Ravenna": "Emilia-Romagna", "Reggio nell'Emilia": "Emilia-Romagna", "Rimini": "Emilia-Romagna",
    "Gorizia": "Friuli-Venezia Giulia", "Pordenone": "Friuli-Venezia Giulia", "Trieste": "Friuli-Venezia Giulia", "Udine": "Friuli-Venezia Giulia",
    "Frosinone": "Lazio", "Latina": "Lazio", "Rieti": "Lazio", "Roma": "Lazio", "Viterbo": "Lazio",
    "Genova": "Liguria", "Imperia": "Liguria", "La Spezia": "Liguria", "Savona": "Liguria",
    "Bergamo": "Lombardia", "Brescia": "Lombardia", "Como": "Lombardia", "Cremona": "Lombardia", "Lecco": "Lombardia", "Lodi": "Lombardia",
    "Mantova": "Lombardia", "Milano": "Lombardia", "Monza e della Brianza": "Lombardia", "Pavia": "Lombardia", "Sondrio": "Lombardia", "Varese": "Lombardia",
    "Ancona": "Marche", "Ascoli Piceno": "Marche", "Fermo": "Marche", "Macerata": "Marche", "Pesaro e Urbino": "Marche",
    "Campobasso": "Molise", "Isernia": "Molise",
    "Alessandria": "Piemonte", "Asti": "Piemonte", "Biella": "Piemonte", "Cuneo": "Piemonte", "Novara": "Piemonte", "Torino": "Piemonte",
    "Verbano-Cusio-Ossola": "Piemonte", "Vercelli": "Piemonte",
    "Bari": "Puglia", "Barletta-Andria-Trani": "Puglia", "Brindisi": "Puglia", "Foggia": "Puglia", "Lecce": "Puglia", "Taranto": "Puglia",
    "Cagliari": "Sardegna", "Nuoro": "Sardegna", "Oristano": "Sardegna", "Sassari": "Sardegna", "Sud Sardegna": "Sardegna",
    "Agrigento": "Sicilia", "Caltanissetta": "Sicilia", "Catania": "Sicilia", "Enna": "Sicilia", "Messina": "Sicilia", "Palermo": "Sicilia",
    "Ragusa": "Sicilia", "Siracusa": "Sicilia", "Trapani": "Sicilia",
    "Arezzo": "Toscana", "Firenze": "Toscana", "Grosseto": "Toscana", "Livorno": "Toscana", "Lucca": "Toscana", "Massa-Carrara": "Toscana",
    "Pisa": "Toscana", "Pistoia": "Toscana", "Prato": "Toscana", "Siena": "Toscana",
    "Bolzano/Bozen": "Trentino-Alto Adige", "Provincia Autonoma di Bolzano/Bozen": "Trentino-Alto Adige", "Trento": "Trentino-Alto Adige",
    "Provincia Autonoma di Trento": "Trentino-Alto Adige",
    "Perugia": "Umbria", "Terni": "Umbria",
    "Valle d'Aosta/Vallée d'Aoste": "Valle d'Aosta", "Aosta": "Valle d'Aosta",
    "Belluno": "Veneto", "Padova": "Veneto", "Rovigo": "Veneto", "Treviso": "Veneto", "Venezia": "Veneto", "Verona": "Veneto", "Vicenza": "Veneto",
}
REGION_ALIASES = {"Emilia Romagna": "Emilia-Romagna", "Friuli Venezia Giulia": "Friuli-Venezia Giulia", "Trentino Alto Adige": "Trentino-Alto Adige",
                  "Valle d'Aosta/Vallée d'Aoste": "Valle d'Aosta"}
NATURE = {"Lavori": "works", "Servizi": "services", "Forniture": "supplies"}
PROC = {"Aperta": "Abierto", "Ristretta": "Restringido", "Negoziata con previa indizione di gara / competitiva con negoziazione": "Licitación con negociación",
        "Negoziata senza previa indizione di gara": "Negociado sin publicidad", "Dialogo competitivo": "Diálogo competitivo",
        "Partenariato per l'innovazione": "Asociación para la innovación", "Altra procedura a fase unica": "Otro (una fase)",
        "Altra procedura a più fasi": "Otro (varias fases)"}
MARKET = {"INDAGINI_DI_MERCATO_SOTTO_SOGLIA": "Sondeo de mercado (invitación posterior)",
          "INDAGINI_DI_MERCATO_PARI_O_SOPRA_SOGLIA": "Sondeo de mercado (invitación posterior)",
          "AVVISI_DI_PRE-INFORMAZIONE_INDITTIVI": "Anuncio previo con convocatoria"}

# IT / digital tenders (same CPV families as the Spanish V-Valley selector) + title keywords
TI_CPV = ("302", "32", "48", "72", "50312", "50313", "50314", "50315", "50316", "50320", "50323", "50324", "50330", "50331", "50332",
          "50333", "50334", "51300", "51600", "64200", "45314", "32323500")
TI_EXCL = ("32323", "3235", "3236")  # TV/radio equipment, loudspeakers… unless video surveillance (32323500)
TI_TITLE = re.compile(r"\b(software|cloud|informatic\w*|hardware|server|data ?center|cyber\w*|sicurezza informatica|intelligenza artificiale|"
                      r"digitalizzazione|transizione digitale|piattaforma (digitale|informatica)|wi-?fi|rete dati|cablaggio strutturato|fibra ottica|"
                      r"licenz[ae] (software|microsoft|oracle)|saas|gestionale|sito web|portale web|helpdesk|service desk|postazioni di lavoro|"
                      r"personal computer|notebook|tablet|videosorveglianza|telefonia|connettivit)", re.I)


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def classify(name):
    """Level of government from the buyer's name (Italian public bodies are named by type)."""
    n = re.sub(r"[^a-z0-9.]+", " ", norm(name))
    if re.search(r"\b(comune|municipio|roma capitale)\b|^citta di ", n) and not re.search(r"unione|consorzio", n):
        return "ayuntamiento"
    if re.search(r"provincia autonoma|\bregione\b|giunta regionale|consiglio regionale|agenzia regionale|\barpa\w*\b|azienda (sanitaria|ospedaliera|zero|usl|ulss)|"
                 r"\b(asl|asst|ats|aou|ao|ulss|usl|asp|asm|asur|ast|estar|ausl|aress|arcs|irccs)\d*\b|azienda regionale|azienda tutela della salute|azienda osp|u\.?s\.?l\.?\b|ospedal|policlinico|sanitari|"
                 r"\baria s\.?p\.?a|intercent|so\.?re\.?sa|innovapuglia|laziocrea|lazio ?crea|sardegna ?cat|ente regionale|consorzio di bonifica", n):
        return "autonomico"
    if re.search(r"\bprovincia\b|amministrazione provinciale|citta metropolitana|libero consorzio|ente di decentramento", n):
        return "diputacion"
    if re.search(r"unione (tra i |dei |di |della |montana )?comun|^unione (della|delle|dei|del) |comunita collinare|consortile tra i comuni|unione montana|comunita (montana|di valle|della valle)|centrale unica di committenza|\bcuc\b|"
                 r"consorzio (dei|tra i|intercomunale)|ambito territoriale|\bato\b|ente d.ambito|\basmel\b|\bsua\b", n):
        return "comarca"
    if re.search(r"ministero|presidenza del consiglio|agenzia (del demanio|delle entrate|delle dogane|per la coesione|spaziale|industrie difesa)|"
                 r"\bconsip\b|\binps\b|\binail\b|\banas\b|\brfi\b|rete ferroviaria|ferrovie dello stato|\benav\b|\bsogei\b|invitalia|polizia|carabinieri|"
                 r"guardia di finanza|esercito|marina militare|accademia (navale|militare)|prefettura|^comando |dipartimento amministrazione penitenziaria|direzione regionale musei|ente nazionale|istituto nazionale|aeronautica|difesa|vigili del fuoco|autorita di sistema portuale|\bistat\b|\bcnr\b|"
                 r"consiglio nazionale delle ricerche|\benea\b|\bispra\b|\binfn\b|provveditorato interregionale|corte (dei conti|suprema)|consiglio di stato|"
                 r"avvocatura dello stato|camera dei deputati|senato della repubblica|banca d.italia|poste italiane|\bsport e salute\b|agenzia nazionale", n):
        return "nacional"
    return "otros"


def region_of(lots):
    for l in lots:
        v = (l.get("luogo_nuts") or "").strip()
        if v in PROV:
            return PROV[v], v.replace("Provincia Autonoma di ", "")
        v = REGION_ALIASES.get(v, v)
        if v in REGIONS:
            return v, ""
    return "", ""


def get(url, retries=4):
    for i in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except Exception as e:  # noqa: BLE001
            if i == retries - 1:
                raise
            print(f"  retry {i + 1} ({e})")
            time.sleep(5 * (i + 1))


def notices(start, end):
    page = 0
    while True:
        q = urllib.parse.urlencode({"dataPubblicazioneStart": start.strftime("%d/%m/%Y"), "dataPubblicazioneEnd": end.strftime("%d/%m/%Y"),
                                    "codiceScheda": TEMPLATES, "page": page, "size": 1000})
        d = get(f"{API}?{q}")
        yield from d.get("content") or []
        page += 1
        if page >= (d.get("totalPages") or 0):
            break
        time.sleep(1)


def parts(x):
    t = x["templates"][0]["template"]
    f, lots = {}, []
    for s in t.get("sections") or []:
        f.update(s.get("fields") or {})
        lots += s.get("items") or []
    return t.get("metadata") or {}, f, lots


def rec(x, cpvmap):
    md, f, lots = parts(x)
    sa = [s.get("denominazione_amministrazione") or "" for s in f.get("soggetti_sa") or []]
    buyer = sa[-1] if sa else ""
    via = sa[0] if len(sa) > 1 and sa[0] != buyer else ""
    region, province = region_of(lots)
    title = re.sub(r"\s+", " ", md.get("titolo") or md.get("descrizione") or (lots[0].get("descrizione") if lots else "") or "").strip()
    cpvs, labels = [], []
    for l in lots:
        lab = (l.get("cpv") or "").strip()
        if lab and lab not in labels:
            labels.append(lab)
        code = cpvmap.get(lab)
        if code and code not in cpvs:
            cpvs.append(code)
    nat = Counter(NATURE.get(l.get("natura_principale"), "") for l in lots if l.get("natura_principale"))
    crit = {l.get("criteri_aggiudicazione") for l in lots if l.get("criteri_aggiudicazione")}
    value = round(sum(l.get("valore_complessivo_stimato") or 0 for l in lots), 2)
    text = norm(" ".join([title] + [l.get("descrizione") or "" for l in lots]))
    funds = "ngeu" if re.search(r"\bpnrr\b|next ?generation|\bpnc\b|recovery", text) else "eu" if re.search(r"\bfesr\b|\bfse\+?\b|\bfeasr\b|\bfeamp\b|\bpr fesr\b|\bpon\b|\bpor\b|fondi europei|\bfsc\b", text) else ""
    ti = any(c.startswith(TI_CPV) and not (c.startswith(TI_EXCL) and not c.startswith("32323500")) for c in cpvs) or bool(TI_TITLE.search(title))
    docs = f.get("documenti_di_gara_link") or next((l.get("documenti_di_gara_link") for l in lots if l.get("documenti_di_gara_link")), "")
    r = {
        "id": x["idAvviso"], "appalto": x.get("idAppalto") or x["idAvviso"],
        "ref": " ".join(filter(None, [lots[0].get("cig") if lots else ""])) + (f" +{len(lots) - 1}" if len(lots) > 1 else ""),
        "title": title[:300], "buyer": re.sub(r"\s+", " ", buyer).strip()[:160], "via": via[:160],
        "level": classify(buyer),
        "region": region, "province": province, "city": (lots[0].get("luogo_istat") or "").title()[:60] if lots else "",
        "nature": nat.most_common(1)[0][0] if nat else "",
        "procedure": MARKET.get(x.get("tipologia")) or PROC.get(f.get("tipo_procedura_aggiudicazione") or "", f.get("tipo_procedura_aggiudicazione") or ""),
        "deadline": (x.get("dataScadenza") or "")[:10], "published": (x.get("dataPubblicazione") or "")[:10],
        "value": value or None, "cpv": cpvs, "cpv_it": labels[:3],
        "url": f"{PVL}/bandi/{x['idAvviso']}", "docs": docs, "ted": md.get("link_eform_ted") or "",
        "lots": len(lots), "award": "quality" if "Qualità" in crit else "price" if crit else "",
        "funds": funds, "ti": ti or None, "_kind": x.get("tipo"), "_pub": x.get("dataPubblicazione") or "",
    }
    return r


def resolve_cpv(recs, cpvmap):
    """Labels with no code yet: read the full notice of one tender that carries the label (the detail has "<code>_<label>")."""
    todo = {}
    for r in recs:
        for lab in r.get("cpv_it") or []:
            if lab not in cpvmap and lab not in todo:
                todo[lab] = r["id"]
    n = 0
    for lab, i in list(todo.items())[:CPV_LOOKUPS]:
        try:
            d = get(f"{API}/{i}", retries=2)
        except Exception as e:  # noqa: BLE001
            print(f"  cpv lookup failed ({e})")
            continue
        for s in d["templates"][0]["template"].get("sections") or []:
            for l in s.get("items") or []:
                c = l.get("cpv") or ""
                if "_" in c:
                    code, t = c.split("_", 1)
                    cpvmap[t.strip()] = code[:8]
        n += 1
        time.sleep(0.3)
    print(f"CPV labels: {len(cpvmap):,} known, {len(todo):,} unknown before lookup, {n} notices read")


def main():
    now = datetime.now(timezone.utc)
    today = now.date()
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    cf = CACHE / "italy_pvl.json"
    st = json.loads(cf.read_text(encoding="utf-8")) if cf.exists() else {}
    cpvmap = json.loads(SEED_CPV.read_text(encoding="utf-8")) if SEED_CPV.exists() else {}
    cpvmap.update(st.get("cpv") or {})
    raw = st.get("raw") or {}
    start = date.fromisoformat(st["last_day"]) - timedelta(days=OVERLAP_DAYS) if st.get("last_day") else today - timedelta(days=DAYS_BACK)
    print(f"Reading ANAC Pubblicità Legale from {start} (cached notices {len(raw):,})…")
    read = 0
    try:
        # month by month: one query of 5 months is slow on the ANAC side
        a = start
        while a <= today:
            b = min(today, a + timedelta(days=30))
            for x in notices(a, b):
                raw[x["idAvviso"]] = x
                read += 1
            print(f"  {a} → {b}: {read:,} read so far")
            a = b + timedelta(days=1)
        st["last_day"] = today.isoformat()
    except Exception as e:  # noqa: BLE001
        print(f"::warning::ANAC PVL failed ({e}); using the cache of the previous run")
    iso = today.isoformat()
    raw = {k: v for k, v in raw.items() if (v.get("dataScadenza") or "")[:10] >= iso}
    recs = [rec(x, cpvmap) for x in raw.values()]
    resolve_cpv(recs, cpvmap)
    recs = [rec(x, cpvmap) for x in raw.values()]
    # a correction replaces the earlier notice of the same procedure
    best = {}
    for r in recs:
        k = r["appalto"]
        if k not in best or r["_pub"] > best[k]["_pub"]:
            best[k] = r
    recs = sorted(best.values(), key=lambda x: (x["deadline"], x["title"]))
    st.update({"raw": raw, "cpv": cpvmap})
    cf.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")

    week = (today + timedelta(days=7)).isoformat()
    month = (today + timedelta(days=30)).isoformat()
    lv = Counter(x["level"] for x in recs)
    val = [x["value"] or 0 for x in recs]
    stats = {
        "updated": now.isoformat(timespec="seconds"), "total": len(recs),
        "levels": {k: lv.get(k, 0) for k in LEVELS},
        "closingIn7Days": sum(1 for x in recs if x["deadline"] <= week),
        "closingIn30Days": sum(1 for x in recs if x["deadline"] <= month),
        "regions": dict(sorted(Counter(x["region"] for x in recs if x["region"] and x["level"] != "nacional").items())),
        "regionLevels": {r: dict(Counter(x["level"] for x in recs if x["region"] == r and x["level"] != "nacional")) for r in REGIONS},
        "provinces": dict(sorted(Counter(x["province"] for x in recs if x["province"]).items())),
        "nature": dict(Counter(x["nature"] or "other" for x in recs)),
        "funds": dict(Counter(x.get("funds") or "unknown" for x in recs)),
        "award": dict(Counter(x.get("award") or "unknown" for x in recs)),
        "value": {"250k": sum(v >= 250_000 for v in val), "500k": sum(v >= 500_000 for v in val), "1M": sum(v >= 1_000_000 for v in val)},
        "ti": sum(1 for x in recs if x.get("ti")), "onTED": sum(1 for x in recs if x.get("ted")),
        "marketConsultations": sum(1 for x in recs if x["procedure"].startswith("Sondeo")),
        "noCpvCode": sum(1 for x in recs if not x["cpv"]),
        "source": "ANAC – Piattaforma di Pubblicità a Valore Legale (Banca Dati Nazionale dei Contratti Pubblici)",
    }
    print(json.dumps({k: v for k, v in stats.items() if k not in ("provinces", "regionLevels")}, ensure_ascii=False, indent=1))
    print("otros buyers", Counter(x["buyer"] for x in recs if x["level"] == "otros").most_common(25))
    print("no region", sum(1 for x in recs if not x["region"]))
    for v in recs:
        for k in [k for k in v if k.startswith("_")] + ["appalto"]:
            v.pop(k, None)
        for k in [k for k, val in v.items() if val in (None, "", [])]:
            v.pop(k)
    (OUT / "italy.json").write_text(json.dumps(recs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (OUT / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
