#!/usr/bin/env python3
"""Portuguese public tenders (concursos públicos) for tenders.ullswaterinvestments.com/portugal/, /es/portugal/ and /pt/portugal/.

Source: Portal BASE (IMPIC), www.base.gov.pt, where every Portuguese contracting authority must publish its procedure notices
(anúncios de procedimento, also published in the Diário da República, 2nd series). Same JSON the BASE website uses, no key:
  POST https://www.base.gov.pt/Base4/pt/resultados/  type=search_anuncios, version=133.0,
       query="tipo=0&desdedatapublicacao=YYYY-MM-DD&atedatapublicacao=YYYY-MM-DD", page, size (max 100)
       → id, contractDesignation, contractingEntity, basePrice, contractingProcedureType, drPublicationDate, proposalDeadline (dd-mm-yyyy)
  POST same URL  type=detail_anuncios, id=…  → CPV, contract type, entity NIF, link to the e-procurement platform (tender documents)
       and to the notice in the Diário da República (PDF).
The portal sometimes answers 404 at random: every call is retried.

Incremental: .cache/tenders/portugal_base.json holds the notices still open (list fields + detail) and the last publication day read;
each run reads from that day minus OVERLAP_DAYS (DAYS_BACK days without cache) and fetches the detail only of new open notices
(at most DETAILS per run; the rest are completed on the next run).

Writes site-tenders/data/pt/portugal.json (records with the same fields as spain.json / italy.json + docs, dr, ti) and stats.json.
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
OUT = ROOT / "site-tenders" / "data" / "pt"
CACHE = ROOT / ".cache" / "tenders"
URL = "https://www.base.gov.pt/Base4/pt/resultados/"
DETAIL = "https://www.base.gov.pt/Base4/pt/detalhe/?type=anuncios&id="
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; UllswaterTendersBot/1.0; +https://tenders.ullswaterinvestments.com/portugal/)",
           "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8", "X-Requested-With": "XMLHttpRequest"}
DAYS_BACK = int(os.environ.get("PORTUGAL_DAYS_BACK", "90"))
OVERLAP_DAYS = 3
DETAILS = int(os.environ.get("PORTUGAL_DETAILS", "500"))  # BASE's firewall (WebKnight) answers 999 after ~1,000 quick calls from one IP
OFFLINE = os.environ.get("PORTUGAL_OFFLINE") == "1"  # rebuild the JSON from the cache only (local tests)
LEVELS = ["nacional", "autonomico", "diputacion", "comarca", "ayuntamiento", "otros"]
NATURE = {"Empreitadas de obras públicas": "works", "Aquisição de serviços": "services", "Aquisição de bens móveis": "supplies",
          "Locação de bens móveis": "supplies", "Concessão de obras públicas": "works", "Concessão de serviços públicos": "services"}

# IT / digital tenders: same CPV families and idea as the Spanish and Italian V-Valley selectors, title keywords in Portuguese
TI_CPV = ("302", "32", "48", "72", "50312", "50313", "50314", "50315", "50316", "50320", "50323", "50324", "50330", "50331", "50332",
          "50333", "50334", "51300", "51600", "64200", "45314", "32323500")
TI_EXCL = ("32323", "3235", "3236")
TI_TITLE = re.compile(r"\b(software|cloud|nuvem|inform[aá]tic\w*|hardware|servidor(es)?|data ?center|centro de dados|ciberseguran\w*|seguran[cç]a inform[aá]tica|"
                      r"intelig[eê]ncia artificial|digitaliza[cç][aã]o|transi[cç][aã]o digital|plataforma (digital|eletr[oó]nica|inform[aá]tica)|wi-?fi|rede de dados|"
                      r"cablagem estruturada|fibra [oó]tica|licen[cç]as? (de )?(software|microsoft|oracle)|saas|erp|s[ií]tio (web|na internet)|portal web|helpdesk|"
                      r"service desk|postos de trabalho|computadores|port[aá]teis|tablets?|videovigil[aâ]ncia|videoprote[cç][aã]o|telecomunica[cç][oõ]es|comunica[cç][oõ]es m[oó]veis)", re.I)


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def classify(name):
    """Level of government from the buyer's name.
    nacional: central administration, its institutes and agencies, the SNS (hospitals, ULS) and State-owned companies;
    autonomico: the autonomous regions of the Azores and Madeira and their bodies; diputacion: metropolitan areas and intermunicipal
    communities (CIM); comarca: parishes (freguesias) and their unions; ayuntamiento: municipalities, municipal services and companies."""
    n = re.sub(r"[^a-z0-9.]+", " ", norm(name)).strip()
    if re.search(r"\b(freguesia|freguesias|junta de freguesia)\b", n):
        return "comarca"
    if re.search(r"area metropolitana|comunidade intermunicipal|\bcim\b|associacao de municipios|intermunicipal|\beim\b|\be i m\b|transportes metropolitanos|\bemt\b", n):
        return "diputacion"
    if re.search(r"^municipio|^camara municipal|servicos municipalizados|\bsmas\b|\bsmaes?\b|empresa municipal|\be ?m\b ?(s ?a)?$|municipal\b", n):
        return "ayuntamiento"
    if re.search(r"regiao autonoma|governo regional|acores|madeira|secretaria regional|direcao regional|instituto regional|\bsesaram\b|"
                 r"hospital do divino espirito santo|hospital de santo espirito|hospital da horta|assembleia legislativa", n):
        return "autonomico"
    raw = (name or "").lower()
    if re.search(r",\s*e\.?\s*m\.?\s*(,|$|\s)|empresa (municipal|local)\b", raw) and not re.search(r"intermunicipal|\beim\b", n):
        return "ayuntamiento"
    if re.search(r",\s*i\.\s*p\.?\s*$|, ip$", raw):
        return "nacional"
    if re.search(r"\bipo\b|\bepe\b|\be p e\b|superintendencia|^aguas d|imprensa nacional|banco de portugal|centro de emprego|administracao central|"
                 r"parques de sintra|\bsuch\b|servico de utilizacao comum dos hospitais|estado maior|\binatel\b", n) and not re.search(r"municipal|freguesia", n):
        return "nacional"
    if re.search(r"universidade|instituto politecnico|escola superior|agrupamento de escolas|escola (basica|secundaria|profissional)|faculdade|"
                 r"santa casa|misericordia|ordem dos|camara de comercio|associacao|fundacao|cooperativa", n):
        return "otros"
    if re.search(r"ministerio|secretaria geral|direcao geral|\bdg\b|instituto (nacional|portugues|da|do|de)|agencia (para|nacional|portuguesa)|autoridade|"
                 r"guarda nacional|\bgnr\b|policia|\bpsp\b|forca aerea|exercito|marinha|estado maior|armada|defesa|tribunal|procuradoria|presidencia|assembleia da republica|"
                 r"unidade local de saude|\buls\b|hospital|centro hospitalar|servico nacional de saude|\bsns\b|\bacss\b|\bspms\b|infarmed|\binem\b|"
                 r"infraestruturas de portugal|comboios de portugal|\bcp\b|metropolitano de lisboa|metro do porto|aguas de portugal|\badp\b|\bepal\b|"
                 r"administracao (do porto|dos portos)|apdl|\bapl\b|\bnav portugal\b|\bctt\b|\brtp\b|\bespap\b|\bama\b|agencia para a modernizacao|"
                 r"estradas de portugal|laboratorio nacional|\blnec\b|\bipma\b|\bicnf\b|\biapmei\b|\baicep\b|turismo de portugal|\biefp\b|seguranca social|"
                 r"autoridade tributaria|\bimpic\b|\bimt\b|\banacom\b|parque escolar|\bccdr\b|comissao de coordenacao", n):
        return "nacional"
    return "otros"


GEO = json.loads((Path(__file__).resolve().parent / "pt_geo.json").read_text(encoding="utf-8"))  # geoapi.pt: municipality → district, parish → municipality
MUN_RE = re.compile(r"\b(?:de|da|do|das|dos)\s+(" + "|".join(sorted((re.escape(k) for k in GEO["m"]), key=len, reverse=True)) + r")$")
MUN_ANY = re.compile(r"\b(" + "|".join(sorted((re.escape(k) for k in GEO["m"]), key=len, reverse=True)) + r")\b")
ALIAS = {"gaia": "vila nova de gaia", "famalicao": "vila nova de famalicao", "terceira": "angra do heroismo", "maderia": "funchal"}


def place(name, level):
    """(municipality, district) of a regional or local buyer, from its name. District = the 18 mainland districts + Açores + Madeira."""
    n = re.sub(r"[^a-z0-9]+", " ", norm(name)).strip()
    if level == "nacional":
        return "", ""
    m = re.search(r"freguesias? (?:de|da|do|das|dos) (.+)$", n)
    if m and m.group(1) in GEO["f"]:
        mu = GEO["m"][GEO["f"][m.group(1)]]
        return mu[0], mu[1]
    m = MUN_RE.search(re.sub(r" (e m|em|s a|sa|e i m|eim|lda)$", "", n)) or MUN_ANY.search(n)
    if m:
        mu = GEO["m"][m.group(1)]
        return mu[0], mu[1]
    for a, k in ALIAS.items():
        if re.search(rf"\b{a}\b", n):
            mu = GEO["m"][k]
            return ("" if a in ("terceira", "maderia") else mu[0]), mu[1]
    if "algarve" in n:
        return "", "Faro"
    if level == "autonomico" or re.search(r"\bacores\b|\bmadeira\b", n):
        return "", "Madeira" if "madeira" in n else "Açores" if re.search(r"acores|ponta delgada|angra|horta", n) else ""
    return "", ""


def post(data, tries=6):
    for k in range(tries):
        try:
            req = urllib.request.Request(URL, data=urllib.parse.urlencode(data).encode(), headers=HEADERS)
            with urllib.request.urlopen(req, timeout=90) as r:
                d = json.loads(r.read().decode("utf-8"))
            if not isinstance(d, dict):  # BASE sometimes answers "null" with status 200: same treatment as an error, retry
                raise ValueError("empty answer from Portal BASE")
            return d
        except Exception as e:  # noqa: BLE001
            if k == tries - 1 or getattr(e, "code", None) == 999:  # 999 = blocked by the firewall: stop, do not insist
                raise
            time.sleep(2 + 3 * k)


def listing(start, end):
    q = f"tipo=0&desdedatapublicacao={start.isoformat()}&atedatapublicacao={end.isoformat()}"
    page, got = 0, 0
    while True:
        d = post({"type": "search_anuncios", "version": "133.0", "query": q, "sort": "-drPublicationDate", "page": page, "size": 100})
        items = d.get("items") or []
        yield from items
        got += len(items)
        if not items or got >= (d.get("total") or 0):
            break
        page += 1
        time.sleep(2.0)


def dmy(s):
    m = re.match(r"(\d{2})-(\d{2})-(\d{4})", s or "")
    return f"{m.group(3)}-{m.group(2)}-{m.group(1)}" if m else ""


def money(s):
    s = re.sub(r"[^\d,]", "", s or "").replace(",", ".")
    try:
        return round(float(s), 2) or None
    except ValueError:
        return None


def rec(x):
    d = x.get("detail") or {}
    buyer = (d.get("contractingEntities") or [{}])[0].get("description") or x.get("contractingEntity") or ""
    title = re.sub(r"\s+", " ", d.get("contractDesignation") or x.get("contractDesignation") or "").strip()
    cpvs = re.findall(r"\b(\d{8})-\d\b", d.get("cpvs") or "")
    ctype = d.get("contractType") or ""
    text = norm(title)
    funds = "ngeu" if re.search(r"\bprr\b|plano de recuperacao|next ?generation", text) else "eu" if re.search(r"portugal 2030|\bpt ?2030\b|\bfeder\b|\bfse\+?\b|compete|norte ?2030|centro ?2030|lisboa ?2030|alentejo ?2030|algarve ?2030|cofinanciad|fundos europeus|\bpoctep\b|interreg", text) else ""
    ti = any(c.startswith(TI_CPV) and not (c.startswith(TI_EXCL) and not c.startswith("32323500")) for c in cpvs) or bool(TI_TITLE.search(title))
    level = classify(buyer)
    city, region = place(buyer, level)
    return {
        "id": str(x["id"]), "ref": d.get("announcementNumber") or "", "title": title[:300], "buyer": re.sub(r"\s+", " ", buyer).strip()[:160],
        "level": level, "city": city, "region": region, "nature": NATURE.get(ctype, "other" if ctype else ""), "concession": True if ctype.startswith("Concessão") else None,
        "procedure": d.get("modelType") or x.get("contractingProcedureType") or "", "deadline": x["_deadline"], "published": dmy(x.get("drPublicationDate")),
        "value": money(x.get("basePrice") or d.get("basePrice")), "cpv": cpvs[:6], "url": DETAIL + str(x["id"]),
        "docs": d.get("contractingProcedureUrl") or "", "dr": d.get("reference") or "", "funds": funds, "ti": ti or None,
        "green": True if d.get("ambientCriteria") else None,
    }


def main():
    now = datetime.now(timezone.utc)
    today = now.date()
    CACHE.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    cf = CACHE / "portugal_base.json"
    st = json.loads(cf.read_text(encoding="utf-8")) if cf.exists() else {}
    raw = st.get("raw") or {}
    start = date.fromisoformat(st["last_day"]) - timedelta(days=OVERLAP_DAYS) if st.get("last_day") else today - timedelta(days=DAYS_BACK)
    iso = today.isoformat()
    print(f"Reading Portal BASE notices published from {start} (cached open notices {len(raw):,})…")
    read = 0
    try:
        if OFFLINE:
            raise RuntimeError("offline run")
        # newest first: the open notices are almost all from the last 4-6 weeks, and BASE's firewall may cut us off at any time
        b, quiet = today, 0
        while b >= start and quiet < 2:
            a = max(start, b - timedelta(days=13))
            before = len(raw)
            for x in listing(a, b):
                read += 1
                dl = dmy(x.get("proposalDeadline"))
                if not dl or dl < iso:
                    continue
                k = str(x["id"])
                x["_deadline"] = dl
                if k in raw and raw[k].get("detail"):
                    x["detail"] = raw[k]["detail"]
                raw[k] = x
            print(f"  {a} → {b}: {read:,} read so far, {len(raw):,} open")
            quiet = quiet + 1 if len(raw) - before < 15 and (today - a).days > 30 else 0
            b = a - timedelta(days=1)
        st["last_day"] = iso
    except Exception as e:  # noqa: BLE001
        print(f"::warning::Portal BASE listing failed ({e}); using the cache of the previous run")
    raw = {k: v for k, v in raw.items() if v.get("_deadline", "") >= iso}
    todo = [] if OFFLINE else [k for k, v in raw.items() if not v.get("detail")][:DETAILS]
    n = 0
    for k in todo:
        try:
            raw[k]["detail"] = post({"type": "detail_anuncios", "version": "133.0", "id": k}, tries=4)
            n += 1
        except Exception as e:  # noqa: BLE001
            print(f"  detail {k} failed ({e})")
            if getattr(e, "code", None) == 999:
                print("::warning::Portal BASE firewall blocked the detail calls; the rest are read on the next run")
                break
        time.sleep(1.5)
        if n and n % 200 == 0:
            print(f"  {n} details read")
            cf.write_text(json.dumps(dict(st, raw=raw), ensure_ascii=False), encoding="utf-8")
    st["raw"] = raw
    cf.write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
    print(f"Details read this run: {n}; open notices without detail: {sum(1 for v in raw.values() if not v.get('detail'))}")

    recs = sorted((rec(x) for x in raw.values()), key=lambda x: (x["deadline"], x["title"]))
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
        "regionLevels": {r: dict(Counter(x["level"] for x in recs if x["region"] == r)) for r in sorted({x["region"] for x in recs if x["region"]})},
        "provinces": {},
        "nature": dict(Counter(x["nature"] or "other" for x in recs)),
        "funds": dict(Counter(x.get("funds") or "unknown" for x in recs)),
        "value": {"250k": sum(v >= 250_000 for v in val), "500k": sum(v >= 500_000 for v in val), "1M": sum(v >= 1_000_000 for v in val)},
        "ti": sum(1 for x in recs if x.get("ti")), "noCpvCode": sum(1 for x in recs if not x["cpv"]),
        "source": "Portal BASE (IMPIC) – anúncios de procedimento publicados no Diário da República",
    }
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    print("no place", Counter(x["buyer"] for x in recs if not x["region"] and x["level"] != "nacional").most_common(40))
    print("otros buyers", Counter(x["buyer"] for x in recs if x["level"] == "otros").most_common(30))
    for v in recs:
        for k in [k for k, val in v.items() if val in (None, "", [])]:
            v.pop(k)
    (OUT / "portugal.json").write_text(json.dumps(recs, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (OUT / "stats.json").write_text(json.dumps(stats, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
