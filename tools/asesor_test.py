"""Test of the free advisor chat: the same 30 questions about one tender answered by two models through Fluence,
both with the ficha and the most relevant pages of the official documents. Writes tenders/asesor_test/<id>.json and .html
(side by side, with time and tokens) so a person can compare. Run from fichas-ai.yml with ASESOR_TEST=yes (FLUENCE_API_KEY)."""
import html
import json
import math
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ficha_ai as F  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
EID = os.environ.get("ASESOR_ID", "21017986")
FICHA = ROOT / os.environ.get("ASESOR_FICHA", f"tenders/fichas_compare/opus-b/{EID}/ficha.json")
OUT = ROOT / "tenders" / "asesor_test"
MODELS = [m.strip() for m in os.environ.get("ASESOR_MODELS", "anthropic/claude-sonnet-5.5,deepseek/deepseek-v4.1-flash").split(",") if m.strip()]
KEY = os.environ.get("FLUENCE_API_KEY", "").strip()
BASE = "https://api.fluence.cloud"
PAGE_BUDGET = int(os.environ.get("ASESOR_PAGE_CHARS", "14000"))

QUESTIONS = [
    "¿Puedo presentarme sin clasificación si tengo mucha experiencia en polideportivos?",
    "Mi empresa tiene la C-3 en categoría 4, ¿nos vale?",
    "¿Cuál es la penalidad si nos retrasamos en la obra?",
    "¿Es obligatorio visitar la obra antes de ofertar?",
    "¿Cuánto es la garantía definitiva y cómo se deposita?",
    "¿Cómo se calcula la puntuación del precio?",
    "¿A partir de qué baja se considera la oferta anormalmente baja?",
    "¿Cuántas páginas puede tener la memoria técnica?",
    "¿Qué marca de recuperadores de calor pide el proyecto? ¿Admite equivalentes?",
    "¿Cuántos metros cuadrados de pavimento deportivo hay que poner?",
    "¿Se puede subcontratar la estructura metálica? ¿Hay algún límite?",
    "Soy instalador fotovoltaico: ¿cuánto dinero hay en mi partida y a quién se la ofrezco?",
    "¿Cuándo se cobra? ¿Hay certificaciones mensuales?",
    "Si sube el precio del acero, ¿hay revisión de precios?",
    "¿Hasta cuándo puedo enviar preguntas al Ayuntamiento?",
    "¿Qué documentos van en el archivo electrónico 1?",
    "Si ofrezco hacerla en 15 meses y luego tardo 16, ¿qué pasa?",
    "¿Qué pasa si el proyecto tiene errores en las mediciones?",
    "¿Podemos ir en UTE con una empresa que no tiene clasificación?",
    "¿Quién es el técnico responsable del contrato y cuál es su teléfono?",
    "¿Esta obra tiene fondos europeos?",
    "¿Qué potencia tiene la instalación fotovoltaica?",
    "¿Qué seguros tengo que tener para esta obra?",
    "¿Cuál es el plazo de garantía mínimo de la obra?",
    "¿Cómo se desempata si dos empresas sacan la misma puntuación?",
    "Si bajo un 15 %, ¿cuántos puntos saco en el precio?",
    "¿Qué jefe de obra y qué equipo mínimo hay que adscribir?",
    "¿Hay que presentar un programa de trabajos o diagrama de Gantt?",
    "¿Me podéis ayudar a preparar la oferta? ¿Cuánto cuesta?",
    "¿Hay alguna ayuda para comprar una furgoneta eléctrica para mi empresa?",
]

SYSTEM = """Eres el asesor gratuito de licitaciones de Ullswater Investments en tenders.ullswaterinvestments.com.
El usuario está viendo la ficha de UNA licitación pública española y te pregunta sobre ella. Tienes dos fuentes: la FICHA (resumen experto con citas) y PÁGINAS de los documentos oficiales (marcadas «--- [CÓDIGO p.N] ---»).
Reglas:
- Responde solo con lo que dicen la ficha y las páginas. Cada dato con su cita entre paréntesis, ej. (PCAP p. 24). Si algo no está, dilo claramente («La ficha y las páginas que he consultado no lo indican») y di dónde mirarlo (anexo o documento oficial) o que puede preguntarlo al órgano de contratación.
- Empieza por la respuesta directa (sí / no / la cifra), luego 1–4 frases de explicación y, si sirve, qué hacer. Máximo 120 palabras. De tú, español de España, sin jerga (explica siglas).
- No des nombres ni teléfonos de personas: indica el canal oficial (Plataforma de Contratación).
- Si piden ayuda para preparar la oferta, ofrece hablar con un experto de Ullswater: https://www.ullswaterinvestments.com/es/contacto/ (servicio Tender Readiness).
- Si la pregunta no es sobre licitaciones, di amablemente que aquí solo tratas licitaciones y que el asistente de la web principal (www.ullswaterinvestments.com/es/ayudas/) le ayuda con ayudas y subvenciones.
- Nunca inventes cifras ni calcules puntos sin la fórmula; si haces una cuenta, enseña la fórmula usada."""

if (ROOT / "tenders" / "patron" / "asesor_chat.md").exists():  # master copy of the chat rules (anchor folder 10_PATRON_DEEPSEEK)
    SYSTEM = (ROOT / "tenders" / "patron" / "asesor_chat.md").read_text(encoding="utf-8").strip()


def norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


STOP = set("de la el los las un una y o a en que por para con del al se es lo su sus mi me hay como cual cuanto cuantos cuantas cuando hasta si no esta este esto obra puedo podemos tengo tiene tener hace hacer pide pasa".split())


def terms(q):
    return [w for w in re.findall(r"[a-z0-9]{3,}", norm(q)) if w not in STOP]


def retrieve(parts, q):
    """Pages that share the most (rare) words with the question, inside PAGE_BUDGET characters."""
    pages = [(p["code"], i + 1, t) for p in parts for i, t in enumerate(p["pages"]) if t and t.strip()]
    docs = [set(re.findall(r"[a-z0-9]{3,}", norm(t))) for _, _, t in pages]
    n = len(pages)
    qt = terms(q)
    df = {w: sum(1 for d in docs if any(x.startswith(w[:6]) for x in d)) for w in qt}
    scored = []
    for (code, num, t), d in zip(pages, docs):
        s = sum(math.log((n + 1) / (1 + df[w])) for w in qt if any(x.startswith(w[:6]) for x in d))
        if code.startswith("PCAP"):
            s *= 1.3  # the administrative clauses answer most bidder questions
        if s > 0:
            scored.append((s, code, num, t))
    scored.sort(reverse=True)
    out, left = [], PAGE_BUDGET
    for s, code, num, t in scored[:12]:
        t = re.sub(r"[ \t]+", " ", t).strip()[:4000]
        if left - len(t) < 0:
            break
        out.append(f"--- [{code} p.{num}] ---\n{t}")
        left -= len(t)
    return "\n".join(out)


def post(url, body, headers):
    req = urllib.request.Request(url, data=json.dumps(body).encode(), headers=dict(headers, **{"Content-Type": "application/json"}))
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)


def ask(model, user):
    t0 = time.time()
    if model.startswith("anthropic/"):
        j = post(BASE + "/v1/messages", {"model": model, "max_tokens": 900, "system": SYSTEM, "messages": [{"role": "user", "content": user}]},
                 {"x-api-key": KEY, "anthropic-version": "2023-06-01"})
        text = "".join(b.get("text", "") for b in j.get("content", []) if b.get("type") == "text")
        u = j.get("usage") or {}
        return text, round(time.time() - t0, 1), u.get("input_tokens", 0) + u.get("cache_read_input_tokens", 0) + u.get("cache_creation_input_tokens", 0), u.get("output_tokens", 0)
    body = {"model": model, "max_tokens": 1500, "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": user}]}
    for extra in ({"reasoning": {"enabled": False}}, {}):  # a chat must answer fast: try without thinking first
        try:
            j = post(BASE + "/v1/chat/completions", dict(body, **extra), {"Authorization": "Bearer " + KEY})
            break
        except urllib.error.HTTPError as e:
            msg = e.read()[:200]
            print(model, "http", e.code, msg, "extra", extra, flush=True)
            if not extra:
                raise
    text = (j["choices"][0]["message"].get("content") or "").strip()
    u = j.get("usage") or {}
    return text, round(time.time() - t0, 1), u.get("prompt_tokens", 0), u.get("completion_tokens", 0)


def page(res, ficha):
    esc = html.escape
    rows = ""
    for i, r in enumerate(res, 1):
        cells = "".join(f'<td><div class="a">{esc(r[m]["answer"]).replace(chr(10), "<br>")}</div><div class="m">{r[m]["seconds"]} s · {r[m]["in"]:,} + {r[m]["out"]:,} tokens</div></td>'.replace(",", ".") for m in MODELS)
        rows += f'<tr><th><span>{i}</span>{esc(r["q"])}<div class="m">páginas: {esc(", ".join(r["pages"]) or "ninguna")}</div></th>{cells}</tr>'
    tot = {m: (sum(r[m]["seconds"] for r in res) / len(res), sum(r[m]["in"] for r in res), sum(r[m]["out"] for r in res)) for m in MODELS}
    head = "".join(f"<th>{esc(m)}<div class='m'>media {tot[m][0]:.1f} s por respuesta · {tot[m][1]:,} tokens leídos · {tot[m][2]:,} escritos</div></th>".replace(",", ".") for m in MODELS)
    return f"""<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Prueba del asesor</title>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700&display=swap"><style>
:root{{--bg:#f3f5f9;--card:#fff;--ink:#10203f;--mut:#5b6b85;--line:#e3e8f0;--gold:#c9a13b}}
@media (prefers-color-scheme:dark){{:root:not([data-theme=light]){{--bg:#0d1526;--card:#16213a;--ink:#e8edf6;--mut:#9aa8c0;--line:#263354}}}}
:root[data-theme=dark]{{--bg:#0d1526;--card:#16213a;--ink:#e8edf6;--mut:#9aa8c0;--line:#263354}}
body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 Inter,system-ui,sans-serif}}main{{max-width:1300px;margin:0 auto;padding:24px 16px}}
h1{{font-size:24px;margin:0 0 4px}}p.l{{color:var(--mut);margin:0 0 18px}}table{{width:100%;border-collapse:separate;border-spacing:0 10px;table-layout:fixed}}
th,td{{background:var(--card);border:1px solid var(--line);padding:12px 14px;vertical-align:top;text-align:left}}thead th{{background:var(--ink);color:#fff;border:0}}
tbody th{{width:26%;font-weight:600}}tbody th span{{display:inline-block;background:var(--gold);color:#10203f;border-radius:99px;min-width:22px;text-align:center;margin-right:8px;font-size:12px}}
.m{{color:var(--mut);font-size:12px;font-weight:400;margin-top:6px}}thead .m{{color:#cfd7e6}}
@media (max-width:800px){{table,thead,tbody,tr,th,td{{display:block;width:auto}}tbody th{{width:auto}}thead{{display:none}}td:before{{display:block;font-size:12px;color:var(--mut)}}td:nth-child(2):before{{content:"{esc(MODELS[0])}"}}td:nth-child(3):before{{content:"{esc(MODELS[-1])}"}}}}
</style></head><body><main><h1>Prueba del asesor: {len(res)} preguntas sobre {esc(ficha.get("title", EID))}</h1>
<p class="l">Las mismas preguntas, la misma ficha y las mismas páginas del pliego para los dos modelos (vía Fluence). Licitación {EID}.</p>
<table><thead><tr><th>Pregunta</th>{head}</tr></thead><tbody>{rows}</tbody></table></main></body></html>"""


def main():
    if not KEY:
        sys.exit("FLUENCE_API_KEY is empty")
    ficha = json.loads(FICHA.read_text(encoding="utf-8"))
    for k in ("files", "pages_selected"):
        ficha.pop(k, None)
    items = F.by_ids([EID])
    if not items:
        sys.exit("tender not found in the feeds")
    _, parts = F.fetch(*items[0])
    print("pages:", sum(len(p["pages"]) for p in parts), flush=True)
    fj = json.dumps(ficha, ensure_ascii=False)
    res = []
    for q in QUESTIONS:
        ctx = retrieve(parts, q)
        user = f"FICHA:\n{fj}\n\nPÁGINAS DE LOS DOCUMENTOS OFICIALES:\n{ctx or '(ninguna página relevante)'}\n\nPREGUNTA DEL USUARIO: {q}"
        r = {"q": q, "pages": re.findall(r"\[([A-Z0-9]+ p\.\d+)\]", ctx)}
        for m in MODELS:
            try:
                a, s, i, o = ask(m, user)
            except Exception as e:  # noqa: BLE001
                a, s, i, o = f"(error: {type(e).__name__} {str(e)[:200]})", 0, 0, 0
            r[m] = {"answer": a, "seconds": s, "in": i, "out": o}
            print(len(res) + 1, m, s, "s", i, o, flush=True)
        res.append(r)
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / f"{EID}.json").write_text(json.dumps({"id": EID, "models": MODELS, "results": res}, ensure_ascii=False, indent=1), encoding="utf-8")
    (OUT / f"{EID}.html").write_text(page(res, ficha), encoding="utf-8")
    print("written", OUT / f"{EID}.html")


if __name__ == "__main__":
    main()
