"""Check published works fichas against their official documents: are the award criteria, their points and the
technical-report limits right? (4-12: the DeepSeek fichas often had them wrong.) Cheap: only the pages with criteria
and points go to Claude Sonnet via Fluence, together with what the ficha says. One file per tender in
tenders/obras/revision/<id>.json with {"ok": bool, "errores": [...], ...}. tenders/obras/revision/resumen.json lists the
ones to redo. Run from fichas-ai.yml with input revisar=yes and ids_file (a JSON list of ids); FICHA_SHARD splits the list."""
import json
import os
import re
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ficha_ai as F  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "tenders" / "obras" / "revision"
FICHAS = ROOT / "tenders" / "fichas"  # the published fichas (F.FICHAS follows FICHA_OUT)
MODEL = os.environ.get("REVISAR_MODEL", "anthropic/claude-sonnet-5.5")
PAGE_CHARS = int(os.environ.get("REVISAR_PAGE_CHARS", "60000"))
PRICES = F.FLUENCE_A_PRICES.get(MODEL, F.FLUENCE_A_PRICES["anthropic/claude-sonnet-5.5"])
LIMIT_WORDS = r"extension maxima|numero maximo de paginas|maximo de [0-9]+ (paginas|folios|caras)|[0-9]+ (paginas|folios|caras) (como )?maximo|tamano (minimo )?de (la )?letra|cuerpo de letra|arial|interlineado"

PROMPT = """Eres un revisor de licitaciones de obras. Te doy las páginas del pliego donde están los criterios de adjudicación
y lo que dice nuestra ficha publicada. Comprueba SOLO esto:
1. Criterios de adjudicación: nombres y puntos de cada uno (sobre 100 o sobre el total que diga el pliego), y si son de fórmula o de juicio de valor.
2. Memoria técnica: puntos de cada criterio de juicio de valor y su límite de páginas o formato.
3. Umbral mínimo técnico si lo hay.
No revises nada más. Un error de redacción no cuenta; cuenta un número o un criterio equivocado, inventado o que falta.
Si en las páginas que te doy no están los criterios, responde "confianza": "baja" y "ok": null.
Responde SOLO con JSON:
{"ok": true|false|null, "confianza": "alta"|"media"|"baja",
 "errores": ["frase corta por cada error: qué dice la ficha y qué dice el pliego, con la página"],
 "criterios_pliego": [{"name": "...", "pts": número, "kind": "fórmula"|"juicio de valor", "cite": "CÓDIGO p.N"}],
 "memoria_pliego": [{"criterion": "...", "pts": número, "limit": "..."}]}"""


def published(eid):
    d = FICHAS / eid
    f = json.loads((d / "ficha.json").read_text(encoding="utf-8"))
    r = json.loads((d / "reglas.json").read_text(encoding="utf-8")) if (d / "reglas.json").exists() else {}
    win = next((s for s in f.get("sections", []) if s.get("key") == "win"), {})
    return {"criterios_reglas": [{k: c.get(k) for k in ("name", "pts", "kind")} for c in r.get("criteria", [])],
            "criterios_ficha": [{k: c.get(k) for k in ("name", "pts", "kind")} for c in win.get("criteria", []) or []],
            "umbral": r.get("threshold") or r.get("min_tech"),
            "memoria": [{k: m.get(k) for k in ("criterion", "pts", "limit")} for m in (f.get("pro") or {}).get("memoria", [])]}


def pages_for(parts):
    """Pages with criteria / points first, then pages with format limits, inside PAGE_CHARS."""
    cand = []
    for p in parts:
        for i, t in enumerate(p["pages"], 1):
            tt = F.obras_rules.norm(t)
            pri = 0 if re.search(F.AWARD_STRONG, tt) else 1 if re.search(LIMIT_WORDS, tt) else None
            if pri is not None:
                cand.append((pri, p["code"], i, re.sub(r"[ \t]{2,}", " ", t)))
    out, used = [], 0
    for pri, code, i, t in sorted(cand, key=lambda x: x[0]):
        if used + len(t) > PAGE_CHARS:
            continue
        out.append((code, i, t)); used += len(t)
    out.sort(key=lambda x: (x[0], x[1]))
    return "".join(f"\n--- [{c} p.{i}] ---\n{t}" for c, i, t in out), len(out)


def ask(client, text):
    for attempt in range(8):
        try:
            return client.messages.create(model=MODEL, max_tokens=4000, messages=[{"role": "user", "content": text}])
        except Exception as e:  # noqa: BLE001
            print("fluence retry", attempt, type(e).__name__, str(e)[:200], flush=True)
            if attempt == 7:
                raise
            time.sleep(min(300, 30 * (attempt + 1)))


def main():
    import anthropic
    key = os.environ.get("FLUENCE_API_KEY", "").strip()
    if not key:
        sys.exit("FLUENCE_API_KEY is empty")
    client = anthropic.Anthropic(api_key=key, base_url=os.environ.get("FLUENCE_BASE_URL", "https://api.fluence.cloud"), max_retries=2, timeout=600)
    ids = [str(x) for x in json.loads(Path(os.environ["FICHA_IDS_FILE"]).read_text(encoding="utf-8"))]
    if os.environ.get("FICHA_SHARD"):
        i, n = map(int, os.environ["FICHA_SHARD"].split("/"))
        ids = ids[i::n]
    OUT.mkdir(parents=True, exist_ok=True)
    ids = [x for x in ids if not (OUT / f"{x}.json").exists() and (FICHAS / x / "ficha.json").exists()]
    print(len(ids), "fichas to check", flush=True)
    if os.environ.get("FICHA_COLLECT_MINUTES"):
        F.BUDGET_END[0] = time.time() + 60 * float(os.environ["FICHA_COLLECT_MINUTES"])
    items = F.by_ids(ids)
    F.BUDGET_END[0] = 0
    found = {eid for eid, *_ in items}
    for eid in ids:
        if eid not in found:
            (OUT / f"{eid}.json").write_text(json.dumps({"id": eid, "ok": None, "confianza": "baja", "errores": ["no se encontró la licitación en la Plataforma"]}, ensure_ascii=False, indent=1), encoding="utf-8")
    stop_at = time.time() + 60 * float(os.environ.get("REVISAR_MINUTES", "300"))
    for eid, entry, cfs, ds in items:
        if time.time() > stop_at:
            print("time is up: the rest waits for the next run", flush=True)
            break
        res = {"id": eid, "model": MODEL}
        try:
            _, parts = F.fetch(eid, entry, cfs, ds)
            block, n = pages_for(parts)
            res["pages"] = n
            pub = published(eid)
            if not n:
                res.update(ok=None, confianza="baja", errores=["no hay páginas con criterios en los documentos"])
            else:
                msg = ask(client, PROMPT + "\n\n=== LO QUE DICE NUESTRA FICHA ===\n" + json.dumps(pub, ensure_ascii=False, indent=1)
                          + "\n\n=== PÁGINAS DEL PLIEGO ===" + block)
                u = msg.usage
                res["cost_usd"] = round((u.input_tokens * PRICES[0] + u.output_tokens * PRICES[1]) / 1e6, 4)
                t = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
                t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
                a, b = t.find("{"), t.rfind("}")
                try:
                    res.update(json.loads(t[a:b + 1]))
                except json.JSONDecodeError:
                    import json_repair
                    res.update(json_repair.loads(t[a:b + 1]) or {"ok": None, "errores": ["respuesta no legible"]})
        except Exception as e:  # noqa: BLE001
            res.update(ok=None, confianza="baja", errores=[f"fallo: {type(e).__name__} {str(e)[:150]}"])
        (OUT / f"{eid}.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
        print(eid, "ok" if res.get("ok") else "MAL" if res.get("ok") is False else "?", res.get("confianza"), res.get("cost_usd"), flush=True)
        time.sleep(int(os.environ.get("REVISAR_PACE", "15")))
    if not os.environ.get("FICHA_SHARD"):  # parallel jobs would clash on the summary: it is made afterwards
        summary()


def summary():
    rows = [json.loads(p.read_text(encoding="utf-8")) for p in sorted(OUT.glob("[0-9]*.json"))]
    s = {"revisadas": len(rows), "bien": sum(1 for r in rows if r.get("ok") is True),
         "mal": [r["id"] for r in rows if r.get("ok") is False],
         "dudosas": [r["id"] for r in rows if r.get("ok") is None],
         "coste_usd": round(sum(r.get("cost_usd") or 0 for r in rows), 3)}
    (OUT / "resumen.json").write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")
    (ROOT / "tenders" / "obras" / "rehacer.json").write_text(json.dumps(s["mal"]), encoding="utf-8")
    print("summary:", {k: (len(v) if isinstance(v, list) else v) for k, v in s.items()}, flush=True)


if __name__ == "__main__":
    main()
