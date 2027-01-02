"""Páginas retiradas: que una ficha que desaparece no dé 404 (auditoría semanal, hallazgo A01-7).

Las fichas de convocatorias, ayudas y licitaciones salen de la web cuando cierran o la fuente oficial las retira.
Antes daban 404; ahora, después de cada build:

1. Se apuntan en un registro (JSON, guardado entre ejecuciones) todas las fichas publicadas hoy bajo los prefijos
   indicados, con su título y el listado al que pertenecen (último enlace de la miga de pan).
2. Para cada ficha del registro que ya no existe en el build se escribe en su misma URL una página corta
   «ya no está publicada» (noindex, canonical al listado) que redirige al listado a los 8 segundos
   (meta refresh, sin JavaScript, compatible con la CSP) y enlaza la ficha oficial si se sabe.
3. Las páginas retiradas no entran en el sitemap (se escriben después de generarlo) y se olvidan a los 2 años.

Uso:
  python scripts/retiradas.py --site site --registry content/publicadas.json \
      --rule "/es/ayudas/convocatoria/=/es/ayudas/" \
      --official "/es/ayudas/convocatoria/=https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/{id}" \
      [--seed archivo.tsv]   # fichas ya retiradas antes de existir el registro: ruta<TAB>título<TAB>listado

Idioma por la ruta: /es/ y /spain/ en español, /it/ en italiano, /pt/ en portugués; el resto, en inglés.
Si un prefijo no tiene hoy ninguna ficha pero el registro sí (fuente caída, build a medias), no se toca ese prefijo.
"""
import argparse
import json
import re
from datetime import date, timedelta
from html import escape, unescape
from pathlib import Path

MARK = 'name="ullswater-retirada"'
KEEP_DAYS = 730

TEXT = {
    "es": {"h1": "Esta ficha ya no está publicada", "title": "Ya no está publicada",
           "p": "ha cerrado o la fuente oficial la ha retirado, así que la hemos quitado de la web.",
           "go": "En unos segundos te llevamos a las convocatorias abiertas.", "btn": "Ver las convocatorias abiertas",
           "off": "Ficha oficial ↗", "anon": "Esta convocatoria"},
    "en": {"h1": "This page is no longer published", "title": "No longer published",
           "p": "has closed or was withdrawn by the official source, so we have taken it off the site.",
           "go": "We will take you to the open opportunities in a few seconds.", "btn": "See what is open now",
           "off": "Official page ↗", "anon": "This opportunity"},
    "it": {"h1": "Questa scheda non è più pubblicata", "title": "Non più pubblicata",
           "p": "è chiusa o è stata ritirata dalla fonte ufficiale, quindi l'abbiamo tolta dal sito.",
           "go": "Tra pochi secondi ti portiamo alle agevolazioni aperte.", "btn": "Vedi le agevolazioni aperte",
           "off": "Scheda ufficiale ↗", "anon": "Questa opportunità"},
    "pt": {"h1": "Esta ficha já não está publicada", "title": "Já não está publicada",
           "p": "fechou ou foi retirada pela fonte oficial, por isso tirámo-la do site.",
           "go": "Dentro de segundos levamos-te aos apoios abertos.", "btn": "Ver os apoios abertos",
           "off": "Ficha oficial ↗", "anon": "Esta oportunidade"},
}

CSS = ("body{margin:0;font-family:Inter,system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;color:#0f2742;background:#f6f8fb}"
       ".w{max-width:680px;margin:0 auto;padding:72px 24px}.k{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:#5b6b80}"
       "h1{font-size:30px;line-height:1.2;margin:10px 0 18px}p{font-size:17px;line-height:1.6}"
       ".a{display:flex;gap:12px;flex-wrap:wrap;margin-top:26px}.a a{display:inline-block;padding:12px 18px;border-radius:8px;"
       "border:1px solid #0f2742;color:#0f2742;text-decoration:none;font-weight:600}.a a.p{background:#0f2742;color:#fff}")


def lang_of(path):
    if path.startswith(("/es/", "/spain/")):
        return "es"
    return next((x for x in ("it", "pt") if path.startswith(f"/{x}/")), "en")


def title_of(html):
    m = re.search(r"<title>(.*?)</title>", html, re.S)
    t = unescape(re.sub(r"\s+", " ", m.group(1))).strip() if m else ""
    return t.split(" | ")[0].strip()


def listing_of(html):
    m = re.search(r'class="(?:crumbs|breadcrumbs?)"[^>]*>(.*?)</(?:div|nav|ol|p)>', html, re.S)
    hrefs = re.findall(r'href="(/[^"#?]*)"', m.group(1)) if m else []
    return hrefs[-1] if hrefs else None


def stub(path, entry, base, official):
    lg = lang_of(path)
    t = TEXT[lg]
    listing = entry.get("l") or "/"
    name = entry.get("t") or ""
    off = ""
    if official:
        off = f'<a href="{escape(official)}" target="_blank" rel="noopener">{t["off"]}</a>'
    return f"""<!doctype html><html lang="{lg}"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{escape(t["title"])}{": " + escape(name[:80]) if name else ""} | Ullswater Investments</title><meta name="robots" content="noindex,follow"><meta {MARK} content="{escape(entry.get("r") or "")}">
<link rel="canonical" href="{escape(base + listing)}"><meta http-equiv="refresh" content="8;url={escape(listing)}"><style>{CSS}</style></head>
<body><main class="w"><div class="k"><a href="/" style="display:inline-block;background:#233567;padding:10px 14px;border-radius:6px"><img src="https://www.ullswaterinvestments.com/assets/logo.svg" alt="Ullswater Investments" width="212" height="28" style="display:block"></a></div><h1>{t["h1"]}</h1>
<p>{"«" + escape(name) + "»" if name else t["anon"]} {t["p"]}</p><p>{t["go"]}</p>
<div class="a"><a class="p" href="{escape(listing)}">{t["btn"]}</a>{off}</div><p><!--email_off--><a href="mailto:eufunding@ullswaterinvestments.com">eufunding@ullswaterinvestments.com</a><!--/email_off--></p></main></body></html>"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--site", required=True)
    ap.add_argument("--registry", required=True)
    ap.add_argument("--base", required=True, help="https://host, sin barra final")
    ap.add_argument("--rule", action="append", default=[], help="prefijo=listado por defecto")
    ap.add_argument("--official", action="append", default=[], help="prefijo=URL oficial con {id}")
    ap.add_argument("--seed", action="append", default=[])
    a = ap.parse_args()
    site, reg_file, today = Path(a.site), Path(a.registry), date.today().isoformat()
    rules = dict(r.split("=", 1) for r in a.rule)
    officials = dict(r.split("=", 1) for r in a.official)
    reg = json.loads(reg_file.read_text(encoding="utf-8")) if reg_file.exists() else {}

    for s in a.seed:
        for line in Path(s).read_text(encoding="utf-8").splitlines():
            if not line.strip() or line.startswith("#"):
                continue
            p, t, l = (line.split("\t") + ["", ""])[:3]
            reg.setdefault(p.strip(), {"t": t.strip(), "l": l.strip() or None, "v": today})

    live = set()
    for prefix, default_listing in rules.items():
        root = site / prefix.strip("/")
        if not root.is_dir():
            continue
        for f in root.glob("*/index.html"):
            html = f.read_text(encoding="utf-8", errors="replace")
            if MARK in html:
                continue
            p = "/" + str(f.parent.relative_to(site)).replace("\\", "/") + "/"
            live.add(p)
            old = reg.get(p, {})
            seen = old.get("v", "") if old.get("v", "") >= (date.today() - timedelta(days=30)).isoformat() else today
            reg[p] = {"t": title_of(html), "l": listing_of(html) or default_listing, "v": seen}  # "v" moves monthly: small daily diffs

    # safety net: a prefix with no page today (source down, half build) is left alone instead of retiring everything
    empty = {x for x in rules if not any(p.startswith(x) for p in live) and sum(p.startswith(x) for p in reg) > 20}
    for x in empty:
        print(f"retiradas: AVISO, ninguna ficha bajo {x} en este build; no se retira nada de ese prefijo")
    limit = (date.today() - timedelta(days=KEEP_DAYS)).isoformat()
    written = 0
    for p in sorted(reg):
        e = reg[p]
        prefix = next((x for x in rules if p.startswith(x)), None)
        if prefix is None or prefix in empty or p in live:
            continue
        if e.get("v", "") < limit:
            del reg[p]
            continue
        target = site / p.strip("/") / "index.html"
        if target.exists():  # some other step publishes something here: leave it
            continue
        e.setdefault("r", today)
        if not e.get("l") or not (site / e["l"].strip("/") / "index.html").exists() and e["l"] != "/":
            e["l"] = rules[prefix]
        tpl = next((officials[x] for x in officials if p.startswith(x)), None)
        official = tpl.replace("{id}", p.strip("/").split("/")[-1]) if tpl else None
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(stub(p, e, a.base, official), encoding="utf-8")
        written += 1

    reg_file.parent.mkdir(parents=True, exist_ok=True)
    reg_file.write_text("{\n" + ",\n".join(json.dumps(k, ensure_ascii=False) + ":" + json.dumps(v, ensure_ascii=False, separators=(",", ":"))
                                          for k, v in sorted(reg.items())) + "\n}\n", encoding="utf-8")
    print(f"retiradas: {len(live)} fichas publicadas hoy, {written} páginas «ya no está publicada», registro con {len(reg)} rutas")


if __name__ == "__main__":
    main()
