"""Sonnet (through Fluence) studies the works fichas DeepSeek got wrong and writes the guide that teaches DeepSeek to do better.

python tools/guia_deepseek.py            (needs FLUENCE_API_KEY; GUIA_DRY=1 only builds the evidence)
Writes into tenders/patron/:
  GUIA_DEEPSEEK.md            the long guide, for people: every failure, why it happens, how to avoid it, with examples
  guia_deepseek_prompt.md     the short version that ficha_ai.py adds to DeepSeek's prompt (works fichas)
  guia_deepseek/              one analysis per pair (DeepSeek vs Sonnet on the same tender), the evidence and the cost
"""
import collections
import glob
import json
import os
import re
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import ficha_review  # noqa: E402

OUT = ROOT / "tenders" / "patron"
WORK = OUT / "guia_deepseek"
CMP = ROOT / "tenders" / "fichas_compare"
MODEL = os.environ.get("GUIA_MODEL", "anthropic/claude-sonnet-5.5")
PRICE = (3.0, 15.0, 0.3)  # $/M in, out, cache read (Fluence quote 29-11, same as ficha_ai.py)

# the same tender written by DeepSeek (failed or weak) and by Sonnet (passed): the core of the lesson
PAIRS = [
    ("20767875", "deepseek-check2", "sonnet-check2"),
    ("21038573", "deepseek-check2", "sonnet-check2"),
    ("21021530", "deepseek-check2", "sonnet-check2"),
    ("21026999", "deepseek-check2", "sonnet-check"),
    ("21017986", "deepseek-b", "sonnet-fluence-b"),
]

SYSTEM = """Eres el jefe de calidad de Ullswater Investments. Publicamos «fichas» de licitaciones de obras públicas españolas escritas por IA
a partir de los pliegos (PCAP, PPT, proyecto, anexos). Un revisor automático (ficha_review.py) y una calculadora de reglas las controlan.
Las fichas de Claude Sonnet aprueban casi siempre; las de DeepSeek V4.1 Flash (mucho más barato) fallan más.
Tu trabajo: entender POR QUÉ falla DeepSeek y enseñarle a razonar y buscar en los pliegos como lo hace Sonnet.
Sé concreto: cita campos del JSON, cifras y frases reales de las fichas que te paso. Nada de generalidades.
Distingue siempre tres tipos de causa: (a) razonamiento o lectura del modelo, (b) instrucción ambigua en nuestro prompt o en el revisor,
(c) fallo del proceso (documentos no leídos, salida cortada, red, saldo). Solo (a) se arregla con una guía para DeepSeek; di qué hacer con (b) y (c).
Escribe en español de España, en Markdown."""

KEEP = ("title", "verdict", "summary", "headline", "obras", "pro", "faq")


def load(p):
    try:
        return json.loads(Path(p).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def trim(f, limit=30000):
    """The parts of a ficha where the quality is decided (verdict, works data, traps, memoria, plan, criteria), cut to a size."""
    if not isinstance(f, dict):
        return str(f)[:limit]
    x = {k: f.get(k) for k in KEEP if f.get(k) is not None}
    for s in f.get("sections") or []:
        if s.get("key") in ("win", "money", "can", "errors"):
            x.setdefault("sections", []).append(s)
    if isinstance(x.get("faq"), list):
        x["faq"] = x["faq"][:4]
    t = json.dumps(x, ensure_ascii=False)
    return t if len(t) <= limit else t[:limit] + " …[cortado]"


def deepseek_side(eid, folder):
    d = CMP / folder / eid
    u = load(d / "ai_usage.json") or {}
    f = load(d / "ficha.json")
    raw = (d / "raw_output.txt").read_text(encoding="utf-8", errors="ignore") if (d / "raw_output.txt").exists() else ""
    if f is None and raw:
        try:
            import json_repair
            j = json_repair.loads(raw[raw.find("{"):])
            f = j.get("ficha", j) if isinstance(j, dict) else None
        except Exception:  # noqa: BLE001
            f = None
    rv = ficha_review.review(f, u) if isinstance(f, dict) and f else None
    facts = {k: u.get(k) for k in ("model", "effort", "doc_pages", "pages_sent", "reasoning_chars", "output_tokens", "calls",
                                    "fluence_continued", "correction_rounds", "seconds", "status", "problems", "not_read")}
    body = trim(f) if f else ("(no llegó a escribir una ficha legible) Salida bruta, inicio y final:\n" + raw[:12000] + "\n…\n" + raw[-4000:] if raw else "(salida vacía)")
    return facts, rv, body


def sonnet_side(eid, folder):
    d = CMP / folder / eid
    f, u = load(d / "ficha.json"), load(d / "ai_usage.json") or {}
    return {k: u.get(k) for k in ("model", "pages_sent", "output_tokens", "calls", "seconds", "status")}, ficha_review.review(f, u) if f else None, trim(f)


def stats():
    """Every DeepSeek works ficha: what the reviewer flagged in the first draft, why the rules failed, why runs failed."""
    first, rules, fails, n_pub, n_corr = collections.Counter(), collections.Counter(), collections.Counter(), 0, 0
    examples = {}
    for u in glob.glob(str(ROOT / "tenders" / "fichas" / "*" / "ai_usage.json")):
        a = load(u) or {}
        if "deepseek" not in str(a.get("model", "")):
            continue
        n_pub += 1
        n_corr += bool(a.get("correction_rounds"))
        for r in (a.get("review") or [])[:1]:
            for b in r.get("bad", []):
                k = re.sub(r"[\d.,]+", "N", b.split(":")[0])[:70]
                first[k] += 1
                examples.setdefault(k, []).append(b[:220]) if len(examples.get(k, [])) < 4 else None
        if "sin diag" in str(a.get("status", "")):
            rules[re.sub(r"[\d.,]+", "N", str(a.get("rules_check", "")))[:140] or "(sin detalle)"] += 1
    last = {}
    for b in sorted(glob.glob(str(ROOT / "tenders" / "fichas_batches" / "*deepseek*.json"))):
        if "portugal" in b:
            continue
        for r in (load(b) or {}).get("results", []):
            last[r.get("id")] = r
    for r in last.values():
        s = str(r.get("status", ""))
        if s.startswith("ok"):
            continue
        t = (s + " " + " ".join(map(str, r.get("problems") or []))).lower()
        k = ("saldo agotado (402)" if "402" in t else "red o capacidad de Fluence (5xx/429/400)" if re.search(r"\b(5\d\d|429|400)\b", t)
             else "sin documentos legibles" if re.search(r"document|pliego", t) else "JSON cortado o inválido" if "json" in t
             else "falta una sección obligatoria" if "falta" in t else "otros: " + t[:80])
        fails[k] += 1
    return {"publicadas_deepseek": n_pub, "publicadas_tras_correccion": n_corr,
            "fallos_del_primer_borrador": first.most_common(), "ejemplos": examples,
            "reglas_que_no_pasan_el_control": rules.most_common(10),
            "lotes_procesados": len(last), "causas_de_fichas_descartadas": fails.most_common()}


def corrected_examples(n=4):
    """DeepSeek fichas published after one correction round: the first draft is gone, but the review says what was wrong."""
    out = []
    for u in sorted(glob.glob(str(ROOT / "tenders" / "fichas" / "*" / "ai_usage.json"))):
        a = load(u) or {}
        rv = a.get("review") or []
        if "deepseek" in str(a.get("model", "")) and rv and rv[0].get("bad"):
            f = load(Path(u).parent / "ficha.json") or {}
            ob, pro = f.get("obras") or {}, f.get("pro") or {}
            out.append({"id": Path(u).parent.name, "title": f.get("title"), "fallos_primer_borrador": rv[0]["bad"],
                        "nota_final": rv[-1].get("score"),
                        "version_corregida": {"pem": ob.get("pem"), "trades": ob.get("trades"), "tech": ob.get("tech"), "memoria": pro.get("memoria")}})
    kinds, pick = set(), []
    for e in out:  # one per kind of failure
        k = re.sub(r"[\d.,]+", "", e["fallos_primer_borrador"][0].split(":")[0])
        if k not in kinds:
            kinds.add(k)
            pick.append(e)
    return pick[:n]


def ask(client, user, usage, max_tokens=16000, parts=4):
    msgs, pieces = [{"role": "user", "content": user}], []
    for _ in range(parts):
        for attempt in range(8):
            try:
                # thinking off: in the first run (5-12) Fluence's Sonnet spent the tokens thinking and 3 of 7 answers came back with no text
                m = client.messages.create(model=MODEL, max_tokens=max_tokens, system=SYSTEM, messages=msgs,
                                           extra_body={"thinking": {"type": "disabled"}})
                txt = "".join(b.text for b in m.content if getattr(b, "type", "") == "text")
                print("  answer:", m.stop_reason, [getattr(b, "type", "?") for b in m.content], len(txt), "chars", flush=True)
                if not txt.strip() and attempt < 2:
                    usage["empty_answers"] = usage.get("empty_answers", 0) + 1
                    continue
                break
            except Exception as e:  # noqa: BLE001
                print("retry", attempt, type(e).__name__, str(e)[:200], flush=True)
                if attempt == 7 or "402" in str(e):
                    raise
                time.sleep(min(300, 30 * (attempt + 1)))
        for k in ("input_tokens", "output_tokens", "cache_read_input_tokens"):
            usage[k] = usage.get(k, 0) + (getattr(m.usage, k, 0) or 0)
        usage["calls"] = usage.get("calls", 0) + 1
        pieces.append(txt)
        if m.stop_reason != "max_tokens":
            break
        msgs = [{"role": "user", "content": user}, {"role": "assistant", "content": "".join(pieces)},
                {"role": "user", "content": "Se cortó. Continúa exactamente desde el último carácter, sin repetir nada."}]
    usage["cost_usd"] = round((usage.get("input_tokens", 0) * PRICE[0] + usage.get("output_tokens", 0) * PRICE[1]
                               + usage.get("cache_read_input_tokens", 0) * PRICE[2]) / 1e6, 4)
    return "".join(pieces).strip()


def main():
    WORK.mkdir(parents=True, exist_ok=True)
    rules = "\n\n".join(f"=== {p.name} ===\n" + p.read_text(encoding="utf-8") for p in sorted(OUT.glob("*.md"))
                        if p.name in ("guia_calidad.md", "cinco_formas.md"))
    review_src = (ROOT / "tools" / "ficha_review.py").read_text(encoding="utf-8")
    st = stats()
    ev = {"stats": st, "pairs": [], "corrected": corrected_examples()}
    for eid, ds, so in PAIRS:
        dfacts, drv, dbody = deepseek_side(eid, ds)
        sfacts, srv, sbody = sonnet_side(eid, so)
        ev["pairs"].append({"id": eid, "deepseek": {"facts": dfacts, "review": drv, "ficha": dbody},
                            "sonnet": {"facts": sfacts, "review": srv, "ficha": sbody}})
    (WORK / "evidencia.json").write_text(json.dumps(ev, ensure_ascii=False, indent=1), encoding="utf-8")
    print("evidence:", len(ev["pairs"]), "pairs,", len(ev["corrected"]), "corrected examples", flush=True)
    if os.environ.get("GUIA_DRY"):
        return
    import anthropic
    key = os.environ.get("FLUENCE_API_KEY", "").strip()
    if not key:
        sys.exit("FLUENCE_API_KEY is empty")
    client = anthropic.Anthropic(api_key=key, base_url=os.environ.get("FLUENCE_BASE_URL", "https://api.fluence.cloud"), max_retries=2, timeout=1800)
    usage = {"model": MODEL}
    prev = load(WORK / "coste.json") or {}
    usage["earlier_runs_usd"] = round(prev.get("cost_usd", 0) + prev.get("earlier_runs_usd", 0), 4)
    notes = []
    for p in ev["pairs"]:
        done = WORK / f"pareja_{p['id']}.md"
        if done.exists() and len(done.read_text(encoding="utf-8").split()) > 300:  # already analysed in an earlier run: reuse it
            notes.append(f"## Pareja {p['id']}\n" + done.read_text(encoding="utf-8").split("\n", 2)[-1])
            print(p["id"], "reused", flush=True)
            continue
        q = f"""Licitación {p['id']}. Misma obra, mismos pliegos, dos modelos.

DEEPSEEK — datos de la ejecución: {json.dumps(p['deepseek']['facts'], ensure_ascii=False)}
DEEPSEEK — resultado del revisor: {json.dumps(p['deepseek']['review'], ensure_ascii=False)}
DEEPSEEK — ficha (partes clave):
{p['deepseek']['ficha']}

SONNET — datos de la ejecución: {json.dumps(p['sonnet']['facts'], ensure_ascii=False)}
SONNET — resultado del revisor: {json.dumps(p['sonnet']['review'], ensure_ascii=False)}
SONNET — ficha (partes clave):
{p['sonnet']['ficha']}

Analiza esta pareja en 900–1.400 palabras con estos apartados:
1. Qué hizo mal DeepSeek (o por qué no terminó), con citas de los campos.
2. Qué hizo Sonnet en esos mismos puntos y qué búsqueda o razonamiento en el pliego lo explica.
3. Causa de cada fallo: (a) razonamiento/lectura, (b) instrucción o revisor, (c) proceso.
4. Reglas concretas para DeepSeek que habrían evitado cada fallo de tipo (a), cada una con un ejemplo «Mal → Bien» sacado de esta pareja."""
        t = ask(client, q, usage, max_tokens=8000, parts=2)
        if len(t.split()) < 300:
            print(p["id"], "answer too short, not kept:", t[:200], flush=True)
            continue
        (WORK / f"pareja_{p['id']}.md").write_text(f"# Pareja {p['id']}: DeepSeek frente a Sonnet\n\n{t}\n", encoding="utf-8")
        notes.append(f"## Pareja {p['id']}\n{t}")
        print(p["id"], "done, cost so far", usage["cost_usd"], flush=True)
    q = f"""Estos son los datos de TODAS las fichas de obra de DeepSeek y los análisis de cada pareja.

ESTADÍSTICAS: {json.dumps(st, ensure_ascii=False)}

FICHAS PUBLICADAS TRAS UNA CORRECCIÓN (fallos del primer borrador y versión corregida):
{json.dumps(ev['corrected'], ensure_ascii=False)[:30000]}

NUESTRAS GUÍAS ACTUALES:
{rules}

EL REVISOR AUTOMÁTICO (código):
{review_src[:9000]}

ANÁLISIS DE LAS PAREJAS:
{chr(10).join(notes)}

Escribe «GUIA_DEEPSEEK.md», la guía maestra para que DeepSeek escriba fichas de obra al nivel de Sonnet. Entre 5.000 y 7.000 palabras. Estructura:
# Guía maestra: fichas de obra con DeepSeek
## 1. Resumen en 10 líneas (qué falla, cuánto, qué se arregla con la guía y qué no)
## 2. Mapa de fallos (tabla: fallo, cuántas fichas, causa a/b/c, solución)
## 3. Cómo lee los pliegos Sonnet: el método paso a paso (orden de lectura, qué buscar en PCAP, cuadro de características, anexos, presupuesto por capítulos, PPT; cómo localizar límites de la memoria, puntos de cada criterio, PEM)
## 4. Una sección por cada fallo de tipo (a): qué pasa, por qué le pasa a DeepSeek, la técnica de búsqueda y razonamiento que lo evita, comprobación final, y 1–2 ejemplos «Mal → Bien» reales
## 5. Gestión del razonamiento: cuánto pensar, cuándo dejar de pensar y escribir, cómo no agotar la salida (hubo ejecuciones con cientos de miles de caracteres de razonamiento)
## 6. Lista de comprobación final antes de cerrar el JSON
## 7. Lo que NO arregla una guía: cambios en el revisor, en el prompt general y en el proceso (con prioridad)
## 8. Cómo medir si la guía funciona"""
    master = ask(client, q, usage, max_tokens=16000, parts=4)
    if len(master.split()) < 2000:
        (WORK / "coste.json").write_text(json.dumps(usage, indent=1), encoding="utf-8")
        sys.exit(f"the master guide came back too short ({len(master.split())} words): not written")
    (OUT / "GUIA_DEEPSEEK.md").write_text(master + "\n", encoding="utf-8")
    print("master done, cost so far", usage["cost_usd"], flush=True)
    q2 = f"""A partir de esta guía maestra, escribe el AÑADIDO DE PROMPT que se pega al final de las instrucciones de DeepSeek cuando escribe una ficha de obra.
Máximo 650 palabras. Imperativos cortos, numerados, solo lo que cambia el resultado (fallos de tipo a). Incluye 3 ejemplos «Mal → Bien» de una línea.
No repitas lo que ya dicen nuestras guías salvo para corregirlo. Empieza por «=== GUÍA DEEPSEEK (OBRAS) ===». Sin texto antes ni después.

GUÍA MAESTRA:
{master}"""
    short = ask(client, q2, usage, max_tokens=3000, parts=1)
    (OUT / "guia_deepseek_prompt.md").write_text(short.strip() + "\n", encoding="utf-8")
    (WORK / "coste.json").write_text(json.dumps(usage, indent=1), encoding="utf-8")
    print("total cost (estimate)", usage["cost_usd"], "$", flush=True)


if __name__ == "__main__":
    main()
