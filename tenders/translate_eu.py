"""Spanish title and description for every EU-institution tender (audit Dec 2026, items 41 and 42).

The Funding & Tenders Portal publishes EU tenders in English only, so the Spanish pages showed the
description in English. This step adds `title_es` and `summary_es` to site-tenders/data/eu.json.

- Translations are kept in .cache/tenders/eu_es.json (restored by the workflow cache), keyed by
  tender id and a hash of the English text: each tender is translated once, and again only if it changes.
- Engine: DeepSeek through Fluence (cheapest), `FLUENCE_API_KEY`. Without the key, or if a call fails,
  the English text stays and the page says the description is the original one.
- Cost: about 230 tenders and 90,000 characters in total the first time (well under 0.10 $); then only new ones.
"""
import hashlib
import json
import os
import sys
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
EU = ROOT / "site-tenders" / "data" / "eu.json"
CACHE = ROOT / ".cache" / "tenders" / "eu_es.json"
MODEL = os.environ.get("EU_ES_MODEL", "deepseek/deepseek-v4.1-flash")
BASE = os.environ.get("FLUENCE_BASE_URL", "https://api.fluence.cloud/v1")
MAX_NEW = int(os.environ.get("EU_ES_MAX_NEW", "400"))

SYSTEM = ("Eres traductor profesional de contratación pública de la UE. Traduce al español de España, claro y natural, "
          "el título y la descripción de una licitación de una institución europea. Mantén siglas, nombres propios, "
          "importes y referencias tal cual. Usa la terminología oficial española (p. ej. «procedimiento abierto», "
          "«contrato marco», «lote», «poder adjudicador»). Responde SOLO con JSON: {\"title\": \"...\", \"summary\": \"...\"}.")


def key(x):
    return hashlib.sha1(((x.get("title") or "") + "\n" + (x.get("summary") or "")).encode()).hexdigest()[:12]


def ask(api_key, x):
    body = {"model": MODEL, "temperature": 0.1, "max_tokens": 3000,
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": json.dumps({"title": x.get("title") or "", "summary": x.get("summary") or ""}, ensure_ascii=False)}]}
    req = urllib.request.Request(BASE + "/chat/completions", data=json.dumps(body).encode(),
                                 headers={"Authorization": "Bearer " + api_key, "Content-Type": "application/json"})
    for attempt in range(4):
        try:
            r = json.load(urllib.request.urlopen(req, timeout=180))
            txt = r["choices"][0]["message"]["content"].strip()
            txt = txt[txt.find("{"): txt.rfind("}") + 1]
            out = json.loads(txt)
            if out.get("title") and (out.get("summary") or not x.get("summary")):
                return out
        except Exception as e:  # noqa: BLE001
            print("retry", x["id"], attempt, type(e).__name__, str(e)[:160], flush=True)
            time.sleep(10 * (attempt + 1))
    return None


def main():
    if not EU.exists():
        sys.exit(0)
    eu = json.loads(EU.read_text(encoding="utf-8"))
    cache = json.loads(CACHE.read_text(encoding="utf-8")) if CACHE.exists() else {}
    api_key = os.environ.get("FLUENCE_API_KEY", "").strip()
    new = fail = 0
    for x in eu:
        k = f'{x["id"]}:{key(x)}'
        if k not in cache and api_key and new < MAX_NEW:
            out = ask(api_key, x)
            if out:
                cache[k] = {"title": out["title"][:300], "summary": (out.get("summary") or "")[:4000]}
                new += 1
            else:
                fail += 1
        tr = cache.get(k)
        if tr:
            x["title_es"] = tr["title"]
            if tr.get("summary"):
                x["summary_es"] = tr["summary"]
    live = {f'{x["id"]}:{key(x)}' for x in eu}
    cache = {k: v for k, v in cache.items() if k in live}  # drop tenders that are gone
    CACHE.parent.mkdir(parents=True, exist_ok=True)
    CACHE.write_text(json.dumps(cache, ensure_ascii=False), encoding="utf-8")
    EU.write_text(json.dumps(eu, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    done = sum(1 for x in eu if x.get("summary_es") or x.get("title_es"))
    print(f"EU tenders in Spanish: {done}/{len(eu)} (new {new}, failed {fail}, key {'set' if api_key else 'missing'})")


if __name__ == "__main__":
    main()
