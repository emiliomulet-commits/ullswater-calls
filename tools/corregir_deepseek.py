"""DeepSeek corrects its own published works fichas (4-12, Emilio: «enseñar a DeepSeek a corregir las fichas que hizo»).
For each id: download the documents again, send ONLY the pages with the award criteria, points and format limits,
the parts of the old ficha that DeepSeek tends to get wrong (criteria, points, technical report, bid cost) and the
corrective guide tenders/patron/guia_correctiva.md. DeepSeek returns the corrected values; they are written into
ficha.json / reglas.json, checked (check.js) and the PDF is rendered again. A log per tender in
<FICHA_OUT>/<id>/correccion.json says what changed and why. Run from fichas-ai.yml with corregir=yes and
model=fluence:deepseek/deepseek-v4.1-flash; out=tenders/fichas_compare/deepseek-corregida for a test, out=tenders/fichas to publish."""
import json
import os
import re
import shutil
import sys
import time
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ficha_ai as F  # noqa: E402
import revisar_criterios as RV  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "tenders" / "fichas"  # the published fichas (what DeepSeek wrote)
GUIDE = ROOT / "tenders" / "patron" / "guia_correctiva.md"

PROMPT = """Eres el corrector de nuestras fichas de licitaciones de obras. Una versión anterior de esta ficha la hizo otro
modelo y suele equivocarse en los criterios de adjudicación, sus puntos, la memoria técnica y el coste de preparar la oferta.
Lee las páginas del pliego que te doy y corrige SOLO esos campos, siguiendo la guía correctiva.

{guide}

FORMATO DE RESPUESTA: SOLO un objeto JSON, sin texto antes ni después:
{{"diagnostico": [{{"campo": "...", "antes": "...", "ahora": "...", "error": "E1..E7", "cita": "CÓDIGO p.N"}}],
 "sin_cambios": true|false,
 "criteria": [ ... lista completa para reglas.criteria, MISMO formato que la actual (id, kind, name, pts, formula o question/options, how, cite) ...],
 "judgement_pts": número,
 "threshold": "texto del umbral mínimo técnico o vacío",
 "win_criteria": [{{"name": "...", "pts": número, "kind": "fórmula"|"juicio de valor", "how": "..."}}],
 "win_cite": "CÓDIGO p.N",
 "memoria": [{{"criterion": "...", "pts": número, "limit": "límite literal o vacío", "outline": ["4–8 apartados"], "evidence": ["..."]}}],
 "bid_cost": {{"eur_min": número, "eur_max": número, "text": "Estimación nuestra: cálculo en horas"}},
 "textos": {{"ruta": "texto corregido"}}}}
«textos»: te doy también los TEXTOS de la ficha que hablan de puntos, criterios, memoria o coste. Si alguno repite un dato
equivocado, devuélvelo corregido con la misma ruta, el mismo tono y una longitud parecida. Los que estén bien, no los devuelvas.
Si un campo ya está bien, devuélvelo igual. Si no encuentras la tabla de criterios en las páginas, "sin_cambios": true y explica en diagnostico."""


def old_values(d):
    f = json.loads((d / "ficha.json").read_text(encoding="utf-8"))
    r = json.loads((d / "reglas.json").read_text(encoding="utf-8")) if (d / "reglas.json").exists() else {}
    win = next((s for s in f.get("sections", []) if isinstance(s, dict) and s.get("key") == "win"), {})
    pro = f.get("pro") or {}
    return f, r, {"criteria": r.get("criteria", []), "judgement_pts": r.get("judgement_pts"),
                  "win_criteria": win.get("criteria", []), "memoria": pro.get("memoria", []),
                  "bid_cost": (pro.get("exec") or {}).get("bid_cost")}


TXT = re.compile(r"punt|criteri|memoria|precio|juicio|baja|oferta|p[aá]ginas|coste", re.I)


def texts(f):
    """Free text of the ficha that may repeat a wrong number: {path: text}."""
    out = {}

    def walk(x, path):
        if isinstance(x, dict):
            for k, v in x.items():
                if k not in ("cite", "files", "docs", "pages_selected", "official_url", "crumbs", "tags", "criteria", "memoria", "bid_cost"):
                    walk(v, path + [k])
        elif isinstance(x, list):
            for i, v in enumerate(x):
                walk(v, path + [i])
        elif isinstance(x, str) and len(x) > 25 and TXT.search(x):
            out[".".join(map(str, path))] = x
    walk({k: f.get(k) for k in ("verdict", "summary", "lede", "headline", "sections", "faq", "pro")}, [])
    return out


def set_path(f, path, value):
    keys = [int(k) if k.isdigit() else k for k in path.split(".")]
    x = f
    try:
        for k in keys[:-1]:
            x = x[k]
        if isinstance(x[keys[-1]], str) and isinstance(value, str) and value.strip():
            x[keys[-1]] = value
            return True
    except (KeyError, IndexError, TypeError):
        pass
    return False


def apply(f, r, c):
    """Write the corrected values into the ficha and its rules."""
    if c.get("criteria"):
        r["criteria"] = c["criteria"]
    if c.get("judgement_pts") is not None:
        r["judgement_pts"] = c["judgement_pts"]
    for s in f.get("sections", []):
        if isinstance(s, dict) and s.get("key") == "win" and c.get("win_criteria"):
            s["criteria"] = c["win_criteria"]
            if c.get("win_cite"):
                s["cite"] = c["win_cite"]
    pro = f.setdefault("pro", {})
    if c.get("memoria") is not None:
        pro["memoria"] = c["memoria"]
    if c.get("bid_cost"):
        pro.setdefault("exec", {})["bid_cost"] = c["bid_cost"]
    tx = c.get("textos") if isinstance(c.get("textos"), dict) else {}
    for path, v in tx.items():
        set_path(f, path, v)
    f["reviewed"] = date.today().isoformat()
    return f, r


def main():
    ids = [x.strip() for x in os.environ.get("FICHA_IDS", "").split(",") if x.strip()]
    if os.environ.get("FICHA_IDS_FILE"):
        ids = [str(x) for x in json.loads(Path(os.environ["FICHA_IDS_FILE"]).read_text(encoding="utf-8"))]
        if os.environ.get("FICHA_SHARD"):
            i, n = map(int, os.environ["FICHA_SHARD"].split("/"))
            ids = ids[i::n]
    out = F.FICHAS
    logdir = (ROOT / "tenders" / "obras" / "correccion") if out == SRC else None  # published fichas: keep the log out of the site folder

    def logp(x):
        return (logdir / f"{x}.json") if logdir else (out / x / "correccion.json")
    ids = [x for x in ids if (SRC / x / "ficha.json").exists() and not logp(x).exists()]
    print(len(ids), "fichas to correct ->", out, flush=True)
    guide = GUIDE.read_text(encoding="utf-8") if GUIDE.exists() else ""
    if os.environ.get("FICHA_COLLECT_MINUTES"):
        F.BUDGET_END[0] = time.time() + 60 * float(os.environ["FICHA_COLLECT_MINUTES"])
    items = F.by_ids(ids)
    F.BUDGET_END[0] = 0
    stop_at = time.time() + 60 * float(os.environ.get("CORREGIR_MINUTES", "300"))
    tot = 0.0
    for eid, entry, cfs, ds in items:
        if time.time() > stop_at:
            print("time is up", flush=True)
            break
        usage, log = {}, {"id": eid, "model": F.MODEL}
        d = out / eid
        try:
            if out != SRC:
                d.mkdir(parents=True, exist_ok=True)
                for x in ("ficha.json", "reglas.json", "index.json"):
                    if (SRC / eid / x).exists():
                        shutil.copy(SRC / eid / x, d / x)
            f, r, old = old_values(d)
            _, parts = F.fetch(eid, entry, cfs, ds)
            block, n = RV.pages_for(parts)
            log["pages"] = n
            if not n:
                log.update(status="sin páginas de criterios: sin cambios")
            else:
                msgs = [{"role": "user", "content": PROMPT.format(guide=guide) + "\n\n=== FICHA ACTUAL (campos a revisar) ===\n"
                         + json.dumps(old, ensure_ascii=False, indent=1) + "\n\n=== TEXTOS DE LA FICHA (ruta: texto) ===\n"
                         + json.dumps(texts(f), ensure_ascii=False, indent=1) + "\n\n=== PÁGINAS DEL PLIEGO ===" + block}]
                text, stop = F.call(None, "Responde solo con JSON válido.", msgs, usage)
                if True:
                    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
                    a, b = t.find("{"), t.rfind("}")
                    try:
                        c = json.loads(t[a:b + 1])
                    except json.JSONDecodeError:
                        import json_repair
                        c = json_repair.loads(t[a:b + 1])
                if isinstance(c, list):  # 4-12: some answers came back as a list or a bare string
                    c = next((x for x in c if isinstance(x, dict)), {})
                if not isinstance(c, dict) or not (c.get("criteria") or c.get("sin_cambios")):
                    raise ValueError("respuesta sin JSON de corrección")
                log["diagnostico"] = c.get("diagnostico", [])
                log["sin_cambios"] = bool(c.get("sin_cambios"))
                if not c.get("sin_cambios"):
                    backup_f, backup_r = json.dumps(f), json.dumps(r)
                    f, r = apply(f, r, c)
                    (d / "ficha.json").write_text(json.dumps(f, ensure_ascii=False, indent=1), encoding="utf-8")
                    if r:
                        (d / "reglas.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
                        ok, chk = F.check_rules(eid)
                        log["rules_check"] = chk[-300:]
                        if not ok:  # one more try with the control's message (4-12 test: «los criterios suman 120»)
                            msgs2 = msgs + [{"role": "assistant", "content": text},
                                            {"role": "user", "content": "El control automático rechaza tu corrección: " + chk[-400:]
                                             + "\nArréglalo releyendo las páginas del pliego y devuelve el JSON completo otra vez."}]
                            text2, _ = F.call(None, "Responde solo con JSON válido.", msgs2, usage)
                            t2 = re.sub(r"^```(?:json)?\s*|\s*```$", "", text2.strip())
                            try:
                                import json_repair
                                c2 = json_repair.loads(t2[t2.find("{"):t2.rfind("}") + 1])
                            except Exception:  # noqa: BLE001
                                c2 = {}
                            if isinstance(c2, dict) and c2.get("criteria"):
                                f, r = apply(json.loads(backup_f), json.loads(backup_r), c2)
                                (d / "ficha.json").write_text(json.dumps(f, ensure_ascii=False, indent=1), encoding="utf-8")
                                (d / "reglas.json").write_text(json.dumps(r, ensure_ascii=False, indent=1), encoding="utf-8")
                                ok, chk = F.check_rules(eid)
                                log["rules_check"] = chk[-300:]
                                log["segundo_intento"] = True
                                log["diagnostico"] = c2.get("diagnostico", log["diagnostico"])
                        if not ok:  # corrected rules break the diagnosis: keep the old ficha untouched
                            (d / "ficha.json").write_text(json.dumps(json.loads(backup_f), ensure_ascii=False, indent=1), encoding="utf-8")
                            (d / "reglas.json").write_text(json.dumps(json.loads(backup_r), ensure_ascii=False, indent=1), encoding="utf-8")
                            log["status"] = "corrección descartada: reglas no pasan el control"
                    if "status" not in log:
                        F.R.main(d)
                        (d / "ficha.html").unlink(missing_ok=True)
                        if f.get("pro"):
                            import ficha_render_b as B
                            B.main(d)
                            for x in ("ficha-b.html", "ficha-b-pdf.html"):
                                (d / x).unlink(missing_ok=True)
                        log["status"] = "corregida"
                else:
                    log["status"] = "sin cambios"
        except Exception as e:  # noqa: BLE001
            log["status"] = f"error: {type(e).__name__}: {str(e)[:200]}"
        log["cost_usd"] = F.price(usage) if usage else 0
        tot += log["cost_usd"] or 0
        d.mkdir(parents=True, exist_ok=True)
        logp(eid).parent.mkdir(parents=True, exist_ok=True)
        logp(eid).write_text(json.dumps(log, ensure_ascii=False, indent=1), encoding="utf-8")
        print(eid, log["status"], len(log.get("diagnostico", [])), "cambios", log["cost_usd"], "USD", flush=True)
        time.sleep(int(os.environ.get("CORREGIR_PACE", "20")))
    print("total", round(tot, 4), "USD", flush=True)


if __name__ == "__main__":
    main()
