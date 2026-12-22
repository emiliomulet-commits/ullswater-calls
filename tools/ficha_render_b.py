"""Design «B · panel de decisión» for tender fichas: the same components (cards, countdown ring, gauge, 100-point donut,
risk columns, calendar, simulator, advisor) in two layouts, each made for its medium:

* web():  a dashboard for the screen — cards in a grid, detail folded away, the free advisor (diagnosis + questions) fixed on the right
          (a bottom sheet on the phone).
* pdf():  an A4 report laid out page by page — cover with the decision, then one chapter per page, cards that never break.

python tools/ficha_render_b.py <ficha dir>  ->  ficha-b.html + ficha-b.pdf (preview, outside the site)
"""
import json
import math
import sys
from datetime import date
from html import escape as e
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import ficha_render as R  # noqa: E402

ASSETS = Path(__file__).resolve().parent.parent / "scripts" / "fichas_assets"
LOGO_W = "data:image/svg+xml;base64," + __import__("base64").b64encode((ASSETS / "logo_white.svg").read_bytes()).decode()
MS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
NAVY, GOLD = "#14254d", "#c9a646"
# criteria colours: price gold, formulas greys, judgement navies (the reader sees «gold = money, blue = memoria»)
PAL_F = ["#c9a646", "#8fa3c9", "#b8c4dc", "#d9c48a"]
PAL_J = ["#233567", "#3d5596", "#5872b5", "#7a90c8", "#9fb0da", "#c3cfea", "#1a2850", "#6b7fb8"]
GO = {"sí": ("hi", "Sí, vamos"), "si": ("hi", "Sí, vamos"), "depende": ("mid", "Depende"), "no": ("lo", "No vamos")}
LV = {"rojo": "r", "ámbar": "y", "ambar": "y", "verde": "g"}


def short(d):
    return f"{d.day} {MS[d.month - 1]}"


def iso(s):
    try:
        return date.fromisoformat(str(s)[:10])
    except (TypeError, ValueError):
        return None


def num(v):
    return R.num(v)


def meur(v):
    """7.009.574 -> «7,01 M€»; below a million, full euros."""
    if v >= 1e6:
        return f"{v / 1e6:.2f}".replace(".", ",") + " M€"
    return num(v) + " €"


def _n(v):
    return isinstance(v, (int, float)) and not isinstance(v, bool)


# ---------------------------------------------------------------- data shared by both layouts

def model(f, idx, rules=None, comp=None, today=None, pdf=False):
    secs = {s["key"]: s for s in f["sections"]}
    docs_url = {}
    by_file = {d.get("file"): d for d in idx["docs"]}
    for k, d in f["docs"].items():
        docs_url[k] = by_file.get(d.get("file"), {}).get("uri", "")
    pub, dl = date.fromisoformat(f["published"]), date.fromisoformat(f["deadline"])
    today = today or (date.fromisoformat(f["reviewed"]) if pdf else date.today())
    lots = secs["lots"]["lots"]
    fee = sum(x["fee"] for x in lots)
    months = max([x.get("months") or 0 for x in lots] or [0]) or None
    win = secs["win"]
    crit = win["criteria"]
    total = sum(c["pts"] for c in crit) or 100
    fi = ji = 0
    for c in crit:
        if "juicio" in (c.get("kind") or "").lower():
            c["_col"], c["_j"] = PAL_J[ji % len(PAL_J)], True
            ji += 1
        else:
            c["_col"], c["_j"] = PAL_F[fi % len(PAL_F)], False
            fi += 1
    judge = sum(c["pts"] for c in crit if c["_j"])
    pro = f.get("pro") or {}
    ex = pro.get("exec") if isinstance(pro.get("exec"), dict) else {}
    ob = f.get("obras") or {}
    cap = ob.get("capacity") or {}
    cls = [x for x in cap.get("classification") or [] if isinstance(x, dict)]
    key4 = None
    if cls:
        x = cls[0]
        key4 = ("Clasificación", f'{x.get("group") or ""}-{x.get("subgroup") or ""} · {str(x.get("category") or "").split(" ")[0]}',
                "obligatoria" if cap.get("classification_required") else "o solvencia equivalente")
    elif judge:
        key4 = ("Memoria técnica", f"{judge:g} pts", f"de {total:g} por juicio de valor")
    else:
        key4 = ("Puntuación", f"{total:g} pts", "todo con fórmula")
    traps = [x for x in pro.get("traps") or [] if isinstance(x, dict)]
    plan = []
    for p in ex.get("plan") or []:
        d = iso(p.get("when")) if isinstance(p, dict) else None
        if d:
            plan.append((d, p.get("what") or ""))
    if not plan or plan[-1][0] < dl:
        plan.append((dl, f"Cierre de ofertas · {f['deadline_time']} h"))
    qd = iso(f.get("questions_until"))
    if qd and all(abs((qd - d).days) > 0 for d, _ in plan):
        plan.append((qd, "Último día para preguntar"))
    plan.sort()
    return dict(f=f, idx=idx, rules=rules, comp=comp, secs=secs, docs_url=docs_url, pub=pub, dl=dl, today=today,
                days=max((dl - today).days, 0), lots=lots, fee=fee, months=months, crit=crit, total=total, judge=judge,
                pro=pro, ex=ex, ob=ob, cap=cap, key4=key4, traps=traps, plan=plan, pdf=pdf, win=win)


def cit(m, c):
    import re
    return R.cites(re.sub(r"(\b[A-Z][A-Z0-9]*) p\.", r"\1 ", c), m["docs_url"], m["pdf"]) if c else ""


# ---------------------------------------------------------------- graphic components (SVG, same in web and PDF)

def ring(days, span, size=84):
    r = 34
    c = 2 * math.pi * r
    frac = min(max(days / max(span, 1), 0.02), 1)
    col = "#e0662f" if days <= 10 else GOLD if days <= 25 else "#22b07d"
    return (f'<svg class="ring" width="{size}" height="{size}" viewBox="0 0 84 84" aria-hidden="true"><circle r="{r}" cx="42" cy="42" fill="none" stroke="#e8ebf2" stroke-width="8"/>'
            f'<circle r="{r}" cx="42" cy="42" fill="none" stroke="{col}" stroke-width="8" stroke-linecap="round" stroke-dasharray="{c * frac:.1f} {c:.1f}" transform="rotate(-90 42 42)"/>'
            f'<text x="42" y="47" text-anchor="middle" font-family="Inter,sans-serif" font-weight="800" font-size="22" fill="{NAVY}">{days}</text>'
            f'<text x="42" y="60" text-anchor="middle" font-family="Inter,sans-serif" font-size="9" fill="#5f687c">{"día" if days == 1 else "días"}</text></svg>')


def gauge(opportunity, w=180):
    """Half-moon gauge: needle on red / amber / green for the opportunity level."""
    ang = {"baja": 150, "media": 90, "alta": 30}.get((opportunity or "").lower(), 90)
    a = math.radians(ang)
    x, y = 95 + 70 * math.cos(a), 95 - 70 * math.sin(a)
    return (f'<svg class="gauge" width="{w}" height="{w * 110 / 190:.0f}" viewBox="0 0 190 110" aria-hidden="true">'
            '<path d="M15 95 A80 80 0 0 1 61 23" stroke="#e46a4f" stroke-width="16" fill="none"/>'
            '<path d="M66 20 A80 80 0 0 1 124 20" stroke="#e9c75a" stroke-width="16" fill="none"/>'
            '<path d="M129 23 A80 80 0 0 1 175 95" stroke="#22b07d" stroke-width="16" fill="none"/>'
            f'<line x1="95" y1="95" x2="{x:.1f}" y2="{y:.1f}" stroke="{NAVY}" stroke-width="4" stroke-linecap="round"/><circle cx="95" cy="95" r="8" fill="{NAVY}"/></svg>')


def donut(crit, total, size=150, stroke=22):
    r = (size - stroke) / 2
    c = 2 * math.pi * r
    off, segs = 0.0, []
    for k in crit:
        L = c * k["pts"] / total
        segs.append(f'<circle r="{r}" cx="{size / 2}" cy="{size / 2}" fill="none" stroke="{k["_col"]}" stroke-width="{stroke}" '
                    f'stroke-dasharray="{max(L - 1.5, 0.5):.2f} {c - max(L - 1.5, 0.5):.2f}" stroke-dashoffset="{-off:.2f}" transform="rotate(-90 {size / 2} {size / 2})"/>')
        off += L
    return (f'<svg class="donut" width="{size}" height="{size}" viewBox="0 0 {size} {size}" aria-hidden="true">{"".join(segs)}'
            f'<text x="{size / 2}" y="{size / 2 + 4}" text-anchor="middle" font-family="Inter,sans-serif" font-weight="800" font-size="{size * .19:.0f}" fill="{NAVY}">{total:g}</text>'
            f'<text x="{size / 2}" y="{size / 2 + 20}" text-anchor="middle" font-family="Inter,sans-serif" font-size="11" fill="#5f687c">puntos</text></svg>')


def pts_list(m):
    return "".join(f'<li><span><i style="background:{k["_col"]}"></i>{e(k["name"])}</span><b>{k["pts"]:g}</b></li>' for k in m["crit"])


def timeline(m):
    pts = m["plan"]
    n = len(pts)
    out = []
    for i, (d, what) in enumerate(pts):
        cls = "end" if d == m["dl"] else ("past" if d < m["today"] else "")
        out.append(f'<div class="tp {cls}"><b>{"Hoy, " if d == m["today"] else ""}{short(d)}</b><span>{e(what)}</span></div>')
    return f'<div class="tl" style="grid-template-columns:repeat({n},minmax(0,1fr))">{"".join(out)}</div>'


def risk_cols(m, limit=None):
    cols = []
    for lv, cls, title in (("rojo", "r", "Pueden excluirte"), ("ámbar", "y", "Vigila"), ("verde", "g", "A tu favor")):
        items = [x for x in m["traps"] if LV.get(x.get("level"), "y") == cls]
        if limit:
            items = items[:limit]
        if not items:
            continue
        body = "".join(f'<div class="rki"><b>{e(x.get("h") or "")}</b><span>{e(x.get("text") or "")}</span>{cit(m, x.get("cite"))}</div>' for x in items)
        cols.append(f'<div class="rk {cls}"><h4>{title} <em>{len(items)}</em></h4>{body}</div>')
    return f'<div class="risk" style="grid-template-columns:repeat({len(cols)},minmax(0,1fr))">{"".join(cols)}</div>' if cols else ""


def head_pills(m, inverse=False):
    f, v = m["f"], m["f"]["verdict"]
    lvl = {"alta": "g", "media": "y", "baja": "r"}
    dlv = {"alta": "r", "media": "y", "baja": "g"}
    closed = m["dl"] < m["today"]
    p = [("r" if m["days"] <= 10 else "y" if m["days"] <= 25 else "g", "Plazo terminado" if closed and not m["pdf"] else f"Cierra en {m['days']} días" if not m["pdf"] else f"Cierra el {short(m['dl'])}"),
         (lvl.get(v["opportunity"], "y"), f"Oportunidad {v['opportunity']}"), (dlv.get(v["difficulty"], "y"), f"Dificultad {v['difficulty']}")]
    t = f.get("tags") or {}
    extra = [x for x in (t.get("contract"), (t.get("sector") or "").split(" (")[0]) if x]
    return "".join(f'<span class="pill {c}">{e(s)}</span>' for c, s in p) + "".join(f'<span class="pill n">{e(x)}</span>' for x in extra[:2])


def headline(f):
    h = f.get("headline") or f["title"]
    return e(h)


def kpis(m, ring_size=78):
    f = m["f"]
    span = max((m["dl"] - m["pub"]).days, 1)
    k4 = m["key4"]
    n = len(m["lots"])
    return (f'<div class="card kpi"><h3>Cierre</h3><div class="kp">{ring(m["days"], span, ring_size)}<div><b>{short(m["dl"])}</b><small>{e(f["deadline_time"])} h · {e(f.get("platform") or "Plataforma")}</small></div></div></div>'
            f'<div class="card kpi"><h3>Importe</h3><div class="kp"><div><b>{meur(m["fee"])}</b><small>sin IVA · {"lote único" if n == 1 else f"{n} lotes"}</small></div></div></div>'
            f'<div class="card kpi"><h3>Plazo</h3><div class="kp"><div><b>{str(m["months"]) + " meses" if m["months"] else "—"}</b><small>de ejecución</small></div></div></div>'
            f'<div class="card kpi"><h3>{e(k4[0])}</h3><div class="kp"><div><b>{e(k4[1])}</b><small>{e(k4[2])}</small></div></div></div>')


def verdict_card(m, cls="span2"):
    f, ex = m["f"], m["ex"]
    lv, word = GO.get(str(ex.get("go") or "").lower(), ("mid", ex.get("go") or ""))
    if not ex:
        word = {"alta": "Interesante", "media": "Depende", "baja": "Difícil"}.get(f["verdict"]["opportunity"], "Depende")
    txt = (f'<b>{e(ex["for_whom"])}</b> {e(ex.get("why") or "")}' if ex.get("for_whom") else e(f["verdict"]["text"]))
    return (f'<div class="card {cls} vdc"><h3>Veredicto <span>{"informe ejecutivo" if ex else "nuestra lectura"}</span></h3>'
            f'<div class="vd">{gauge(f["verdict"]["opportunity"], 130)}<div class="t"><span class="go {lv}">{e(word)}</span><small>Oportunidad {e(f["verdict"]["opportunity"])} · dificultad {e(f["verdict"]["difficulty"])}</small></div></div><p class="vdt">{txt}</p></div>')


def points_card(m, cls="span2", size=150):
    sub = m["f"].get("points_sub") or (f'{m["total"] - m["judge"]:g} con fórmula y {m["judge"]:g} por juicio de valor' if m["judge"] else "Todo con fórmula")
    return (f'<div class="card {cls}"><h3>Cómo se ganan los {m["total"]:g} puntos <span>{cit(m, m["win"].get("cite"))}</span></h3>'
            f'<div class="pts">{donut(m["crit"], m["total"], size)}<ul>{pts_list(m)}</ul></div><p class="mut sm">{e(sub)}.</p>'
            + (f'<p class="ins"><b>Dónde se decide.</b> {e(m["win"]["insight"])}</p>' if m["win"].get("insight") else "") + "</div>")


def money_cards(m, cls="span2"):
    ex = m["ex"]
    bc, mg = ex.get("bid_cost") or {}, ex.get("margin") or {}
    if not (bc or mg):
        return ""
    cost = f'{num(bc["eur_min"])}–{num(bc["eur_max"])} €' if _n(bc.get("eur_min")) and _n(bc.get("eur_max")) else "—"
    marg = f'{mg["pct_min"]:g}–{mg["pct_max"]:g} %'.replace(".", ",") if _n(mg.get("pct_min")) and _n(mg.get("pct_max")) else "—"
    return (f'<div class="card {cls}"><h3>Coste de preparar la oferta <span>estimación</span></h3><div class="big">{cost}</div><p class="mut sm">{e(bc.get("text") or "")}</p></div>'
            f'<div class="card {cls}"><h3>Margen si ganas <span>estimación</span></h3><div class="big">{marg}</div><p class="mut sm">{e(mg.get("text") or "")}</p></div>')


def comp_card(m, cls="span4"):
    c = m["comp"]
    if not isinstance(c, dict) or not c.get("samples"):
        return ""
    offs = c.get("n_offers") or []
    avg = sum(offs) / len(offs) if offs else None
    mu = c.get("mu")
    k = [("Licitaciones comparables", f'{c["samples"]}'), ("Ofertas por licitación", f"{avg:.1f}".replace(".", ",") if avg else "—"),
         ("Rebaja media del ganador", f"{mu * 100:.1f} %".replace(".", ",") if _n(mu) else "—")]
    return (f'<div class="card {cls}"><h3>Competencia en obras parecidas <span>datos abiertos</span></h3><div class="stats">'
            + "".join(f'<div><b>{e(b)}</b><span>{e(a)}</span></div>' for a, b in k) + f'</div><p class="mut sm">{e(c.get("source") or "")}</p></div>')


def who_card(m, cls="span4"):
    ob, cap = m["ob"], m["cap"]
    if not ob:
        return ""
    fit = {"sí": "g", "si": "g", "depende": "y", "difícil": "r", "dificil": "r"}
    who = "".join(f'<span class="chip">{e(x)}</span>' for x in ob.get("who") or [])
    routes = "".join(f'<div class="route {fit.get((r.get("fit") or "").lower(), "y")}"><b>{e({"solo": "Solo", "ute": "En UTE", "subcontrata": "Como subcontrata"}.get((r.get("route") or "").lower(), r.get("route") or ""))}</b>'
                     f'<em>{e(r.get("fit") or "")}</em><p>{e(r.get("text") or "")}</p></div>' for r in cap.get("routes") or [] if isinstance(r, dict))
    tr = [x for x in ob.get("trades") or [] if isinstance(x, dict)]
    bars = "".join(f'<div class="bar"><span>{e((x.get("label") or "").replace(" (estimación)", ""))}{" <i>est.</i>" if x.get("estimate") else ""}</span>'
                   f'<div><i style="width:{min(x.get("pct") or 0, 100):.0f}%"></i></div><b>{(f"{x["pct"]:g} %").replace(".", ",") if _n(x.get("pct")) else "—"}</b></div>' for x in tr)
    sol = R.rows(cap.get("solvency") or [], m["docs_url"], m["pdf"])
    return (f'<div class="card {cls} flow" id="para-quien"><h3>¿Puede presentarse tu empresa? <span>obra · capacidad</span></h3>'
            f'<div class="chips">{who}</div><div class="routes">{routes}</div>'
            + (f'<h4 class="h4">Partidas de la obra</h4><p class="mut sm">{e(ob.get("budget_source") or "")}</p><div class="bars">{bars}</div>' if bars else "")
            + (f'<details class="more"{" open" if m["pdf"] else ""}><summary>Requisitos de solvencia y subcontratación</summary><dl>{sol}</dl><p class="ins"><b>Subcontratación.</b> {e(cap.get("subcontracting") or "El pliego no lo indica.")}</p></details>' if sol and not m["pdf"] else "")
            + "</div>")


def envelopes_card(m, cls="span4"):
    env = [x for x in m["pro"].get("envelopes") or [] if isinstance(x, dict)]
    if not env:
        return ""
    cols = ""
    for i, x in enumerate(env):
        docs = "".join(f'<li><label><input type="checkbox"{" disabled" if m["pdf"] else ""}><span><b>{e(d.get("name") or "")}</b>{(" <em>" + e(d["model"]) + "</em>") if d.get("model") else ""}'
                       f'<small>{e(d.get("text") or "")} {cit(m, d.get("cite"))}</small></span></label></li>' for d in x.get("docs") or [] if isinstance(d, dict))
        cols += f'<div class="env"><h4><span class="en">{i + 1}</span>{e(x.get("name") or "")}</h4><p class="mut sm">{e(x.get("how") or "")}</p><ul class="chk">{docs}</ul></div>'
    return f'<div class="card {cls} flow" id="checklist"><h3>Qué tienes que presentar, sobre a sobre <span>marca lo que tengas</span></h3><div class="envs" style="grid-template-columns:repeat({len(env)},minmax(0,1fr))">{cols}</div></div>'


def memoria_card(m, cls="span4"):
    mm = [x for x in m["pro"].get("memoria") or [] if isinstance(x, dict)]
    if not mm:
        return ""
    tot = sum(x.get("pts") or 0 for x in mm if _n(x.get("pts")))
    items = ""
    for i, x in enumerate(mm):
        items += (f'<details class="mem"{" open" if (m["pdf"] or i == 0) else ""}><summary><b>{e(x.get("criterion") or "")}</b><span class="tag">{x.get("pts") if _n(x.get("pts")) else ""} pts</span>'
                  f'{("<small>" + e(x["limit"]) + "</small>") if x.get("limit") else ""}</summary><div class="memg">'
                  f'<div><h5>Índice recomendado</h5><ol>{"".join(f"<li>{e(o)}</li>" for o in x.get("outline") or [])}</ol></div>'
                  f'<div><h5>Qué aportar</h5><ul>{"".join(f"<li>{e(o)}</li>" for o in x.get("evidence") or [])}</ul></div></div>'
                  f'<p class="ins"><b>Para sacar la máxima nota.</b> {e(x.get("tips") or "")} {cit(m, x.get("cite"))}</p></details>')
    return f'<div class="card {cls} flow" id="memoria-tecnica"><h3>Cómo escribir la memoria técnica <span>{tot:g} puntos</span></h3>{items}</div>'


def partners_card(m, cls="span4"):
    p = m["pro"].get("partners")
    if not isinstance(p, dict):
        return ""
    needs = "".join(f'<div class="route y"><b>{e(x.get("profile") or "")}</b><em>{e(x.get("route") or "")}</em><p>{e(x.get("why") or "")}</p></div>'
                    for x in p.get("needs") or [] if isinstance(x, dict))
    em = p.get("email") or {}
    mail = (f'<details class="more"{" open" if m["pdf"] else ""}><summary>Correo para proponer la alianza</summary><p><b>Asunto:</b> {e(em.get("subject") or "")}</p><pre>{e(em.get("body") or "")}</pre></details>'
            if em.get("body") else "")
    return f'<div class="card {cls} flow" id="socios"><h3>Si no llegas solo: socios y subcontratas</h3><div class="routes">{needs}</div>{mail}</div>'


def lots_card(m, cls="span4"):
    if len(m["lots"]) < 2:
        return ""
    mx = max(x["fee"] for x in m["lots"]) or 1
    tiles = "".join(f'<div class="lot"><small>Lote {e(str(x["n"]))}</small><b>{meur(x["fee"])}</b><span>{e(x.get("centres") or x.get("label") or "")}</span><div class="lb"><i style="width:{x["fee"] / mx * 100:.0f}%"></i></div></div>'
                    for x in m["lots"])
    return f'<div class="card {cls}"><h3>{len(m["lots"])} lotes <span>{e(m["secs"]["lots"].get("note") or "")[:80]}</span></h3><div class="lots">{tiles}</div></div>'


def detail_cards(m):
    """The full reading of the pliegos, folded (web) or as an annex (PDF)."""
    s = m["secs"]
    out = []
    for key, title in (("what", None), ("can", None), ("money", None), ("win", "La letra pequeña de la puntuación"), ("when", None)):
        if key in s and s[key].get("items"):
            out.append((title or s[key]["h"], f'<dl>{R.rows(s[key]["items"], m["docs_url"], m["pdf"])}</dl>'))
    if "risk" in s:
        out.append((s["risk"]["h"], "".join(f'<h5>{e(g["h"])}</h5><dl>{R.rows(g["items"], m["docs_url"], m["pdf"])}</dl>' for g in s["risk"]["groups"])))
    err = s.get("errors") or {}
    if err.get("items"):
        out.append((f'{err.get("h") or "Incoherencias en los pliegos"} ({len(err["items"])})', f'<dl>{R.rows(err["items"], m["docs_url"], m["pdf"])}</dl><p class="mut sm">{e(err.get("advice") or "")}</p>'))
    fq = [x for x in m["f"].get("faq") or [] if isinstance(x, dict) and x.get("q")]
    if fq:
        out.append(("Preguntas frecuentes", "".join(f'<div class="fq"><b>{e(x["q"])}</b><p>{e(x.get("a") or "")} {cit(m, x.get("cite"))}</p></div>' for x in fq)))
    return out


def files_table(m, local=None):
    f, by_file = m["f"], {d.get("file"): d for d in m["idx"]["docs"]}
    rows = "".join(
        f'<tr><td>{e(x["name"])}</td><td>{e(x.get("type") or "")}{" · " + str(x["pages"]) + " págs." if x.get("pages") else ""}</td>'
        + ("" if m["pdf"] else f'<td><a href="{e(local(x) if local else by_file.get(x["file"], {}).get("uri", f["official_url"]))}" target="_blank" rel="noopener">Descargar</a></td>') + "</tr>"
        for x in f["files"] if not ((x.get("type") or "").upper() == "HTML" and (x.get("bytes") or 0) < 5000))
    return f'<table class="tbl"><tbody>{rows}</tbody></table><p class="mut sm">{R.DOCS_NOTE_ES} <a href="{e(f["official_url"])}" target="_blank" rel="noopener">Ficha oficial de la licitación</a>.</p>'


def disclaimer(m):
    f = m["f"]
    n_pages = sum(d.get("pages") or 0 for d in f["docs"].values())
    ab = {k: d.get("label", k) for k, d in f["docs"].items()}
    return (f'Resumen elaborado con IA a partir de los {len(f["docs"])} documentos principales del expediente{f" ({n_pages} páginas)" if n_pages else ""}. '
            f'Revisado el {R.fd(f["reviewed"])}. Prevalecen siempre los pliegos y el anuncio oficial. Coste de ofertar y margen son estimaciones para una empresa media del sector. '
            f'Cada dato indica el documento y la página de donde sale: {e("; ".join(f"{k} = {v}" for k, v in ab.items()))}.')


# ---------------------------------------------------------------- simulator (web: live; PDF: a fixed table with the same formulas)

def sim_cfg(m):
    rules, comp = m["rules"], m["comp"] or {}
    if not isinstance(rules, dict) or not rules.get("criteria"):
        return None
    offs = comp.get("n_offers") or [6]
    return {"criteria": rules["criteria"], "abnormal": rules.get("abnormal") or {}, "mu": round((comp.get("mu") or 0.12) * 100, 1),
            "n": max(1, round(sum(offs) / len(offs)) - 1)}


def price_pts(k, b, allb):
    P, best = k["pts"], max(allb)
    if k.get("formula") == "mean_k":
        if len(allb) == 1:
            K = (k.get("single_k_pct") or 20) / 100
        else:
            mn = sum(allb) / len(allb)
            K = 1 - (1 - mn) * (1 - (k.get("k_pct") or 0) / 100)
        K = max(K, best)
        return 0 if K <= 0 else min(P, b / K * P)
    if k.get("formula") == "proportional_lowest":
        return (1 - best) / (1 - b) * P
    return P if best <= 0 else b / best * P


def sim_point(cfg, b, mu, n, jq=0.65):
    allb = [b] + [mu] * n
    mean = sum(allb) / len(allb)
    ab = cfg["abnormal"] or {}
    line = mean + (ab.get("pp") or 15) / 100 if len(allb) > 1 else (ab.get("single_pct") or 25) / 100
    t = 0
    for k in cfg["criteria"]:
        if k["kind"] == "price":
            t += price_pts(k, b, allb)
        elif k["kind"] == "choice":
            t += max(o["pts"] for o in k.get("options") or [{"pts": 0}])
        elif k["kind"] == "judgement":
            t += k["pts"] * jq
        else:
            t += k["pts"] * .5
    return t, line


SIM_JS = r"""(function(){var r=document.currentScript.parentNode;var c=JSON.parse(r.getAttribute('data-cfg'));var q=function(s){return r.querySelector(s)};
q('[data-i=m]').value=c.mu;q('[data-i=n]').value=c.n;var J=[["básica",.4],["media",.65],["excelente",.85]];var x=q('.simx');
c.criteria.forEach(function(k){if(k.kind==="choice"){var l=document.createElement('label');l.className='sl';l.innerHTML='<span>'+k.name+'</span><select data-c="'+k.id+'">'+k.options.map(function(o,i){return '<option value="'+i+'"'+(i===k.options.length-1?' selected':'')+'>'+o.label+' ('+o.pts+' pts)</option>'}).join('')+'</select>';x.appendChild(l)}});
function pp(k,b,all){var P=k.pts,best=Math.max.apply(null,all);if(k.formula==="mean_k"){var K;if(all.length===1)K=(k.single_k_pct||20)/100;else{var mn=all.reduce(function(s,v){return s+v},0)/all.length;K=1-(1-mn)*(1-(k.k_pct||0)/100)}if(best>K)K=best;return K<=0?0:Math.min(P,b/K*P)}
if(k.formula==="proportional_lowest")return (1-best)/(1-b)*P;return best<=0?P:b/best*P}
function f1(v){return (Math.round(v*10)/10).toLocaleString('es-ES')}
function go(){var b=+q('[data-i=b]').value/100,m=+q('[data-i=m]').value/100,n=+q('[data-i=n]').value,j=J[+q('[data-i=j]').value];
q('[data-o=b]').textContent=f1(b*100)+' %';q('[data-o=m]').textContent=f1(m*100)+' %';q('[data-o=n]').textContent=n;q('[data-o=j]').textContent=j[0];
var all=[b];for(var i=0;i<n;i++)all.push(m);var mean=all.reduce(function(s,v){return s+v},0)/all.length;var ab=c.abnormal||{};
var line=all.length>1?mean+(ab.pp||15)/100:(ab.single_pct||25)/100;var rows='',t=0;
c.criteria.forEach(function(k){var p=0,d='';if(k.kind==="price"){p=pp(k,b,all);d='fórmula del pliego'}else if(k.kind==="choice"){var s=r.querySelector('[data-c="'+k.id+'"]');var o=k.options[+s.value];p=o?o.pts:0;d=o?o.label:''}
else if(k.kind==="judgement"){p=k.pts*j[1];d='memoria '+j[0]}else{p=k.pts*.5;d='estimación'}t+=p;rows+='<li><span>'+k.name+'<small>'+d+'</small></span><b>'+f1(p)+'<em>/ '+k.pts+'</em></b></li>'});
q('.simb').innerHTML=rows;q('[data-o=tot]').textContent=f1(t);var w=q('.simw');
var zl=Math.min(Math.max(line*100/40*100,0),100);q('[data-i=b]').style.setProperty('--z',zl+'%');
if(b>line){w.className='simw r';w.textContent='Tu oferta estaría en baja anormal (más de '+f1(line*100)+' %): te pedirán justificarla y pueden excluirte.'}
else if(b>line-0.03){w.className='simw y';w.textContent='Cerca del límite de baja anormal ('+f1(line*100)+' %).'}else{w.className='simw g';w.textContent='Fuera de baja anormal (límite estimado: '+f1(line*100)+' %).'}}
r.addEventListener('input',go);go()})();"""


def sim_web(m):
    cfg = sim_cfg(m)
    if not cfg:
        return ""
    js = json.dumps(cfg, ensure_ascii=False).replace("</", "<\\/")
    return f"""<div class="card span4" id="simulador"><h3>Simulador de puntuación <span>orientativo</span></h3>
<div class="sim" data-cfg='{e(js)}'><div class="simc">
 <label class="sl"><span>Tu rebaja sobre el presupuesto <b data-o="b"></b></span><input class="zone" type="range" min="0" max="40" step="0.5" value="10" data-i="b"></label>
 <label class="sl"><span>Rebaja media de los demás <b data-o="m"></b></span><input type="range" min="0" max="40" step="0.5" data-i="m"></label>
 <label class="sl"><span>Número de competidores <b data-o="n"></b></span><input type="range" min="0" max="15" step="1" data-i="n"></label>
 <label class="sl"><span>Calidad de tu memoria técnica <b data-o="j"></b></span><input type="range" min="0" max="2" step="1" value="1" data-i="j"></label>
 <div class="simx"></div><p class="mut sm">Zona rayada: rebaja en baja anormal, que tendrías que justificar.</p></div>
 <div class="simr"><div class="score"><b data-o="tot">—</b><span>de {m["total"]:g} puntos</span></div><div class="simw"></div><ul class="simb"></ul></div>
<script>{SIM_JS}</script></div>
<p class="mut sm">Supone que todos los competidores ofrecen la misma rebaja media. La probabilidad real de ganar, con la competencia histórica, está en el diagnóstico gratuito.</p></div>"""


def sim_pdf(m):
    cfg = sim_cfg(m)
    if not cfg:
        return ""
    mu, n = cfg["mu"] / 100, cfg["n"]
    reb = sorted({round(x * 2) / 2 for x in (mu * 100 - 4, mu * 100 - 2, mu * 100, mu * 100 + 1, mu * 100 + 3) if x > 0})
    rows = ""
    for b in reb:
        cells = []
        for jq in (.4, .65, .85):
            t, line = sim_point(cfg, b / 100, mu, n, jq)
            cells.append(f"{t:.0f}")
        _, line = sim_point(cfg, b / 100, mu, n)
        st = ("r", "Baja anormal") if b / 100 > line else ("y", "Cerca del límite") if b / 100 > line - .03 else ("g", "Fuera de riesgo")
        rows += f'<tr><td><b>{b:g} %</b></td>{"".join(f"<td class=c>{x}</td>" for x in cells)}<td><span class="pill {st[0]}">{st[1]}</span></td></tr>'.replace(".", ",")
    return (f'<div class="card span4"><h3>Simulación de puntuación <span>con las fórmulas del pliego</span></h3>'
            f'<table class="tbl simt"><thead><tr><th>Tu rebaja</th><th class="c">Memoria básica</th><th class="c">Memoria media</th><th class="c">Memoria excelente</th><th>Baja anormal</th></tr></thead><tbody>{rows}</tbody></table>'
            f'<p class="mut sm">Puntos sobre {m["total"]:g} suponiendo {n} competidores con una rebaja media del {cfg["mu"]:g} % y el máximo en los criterios de elección. '
            f'En la ficha web puedes mover estos valores.</p></div>').replace(f'{cfg["mu"]:g} %', f'{cfg["mu"]:g} %'.replace(".", ","))


# ---------------------------------------------------------------- the free advisor (diagnosis + questions), web only

def advisor(m, diag_url=None, ask_html=""):
    rules = m["rules"] or {}
    req = [r for r in rules.get("requirements") or [] if isinstance(r, dict)]
    first = next((r for r in req if r.get("kind") == "yesno" and r.get("question")), None)
    nums = [r for r in req if r.get("kind") in ("number_vs_lot", "number_min")]
    crit = [c for c in rules.get("criteria") or [] if c.get("kind") in ("choice", "judgement")]
    n_steps = (2 + (len(rules.get("lots") or []) > 1) + bool(nums) + bool(rules.get("roles")) + bool([r for r in req if r.get("kind") == "yesno" and r.get("id") != "team"]) + bool(crit))
    chips = "".join(f'<span class="{"cur" if i == 0 else ""}">{e(r.get("label") or "")}</span>' for i, r in enumerate(req[:5]))
    href = e(diag_url or "https://www.ullswaterinvestments.com/es/contacto/")
    q = (f'<p class="ex">Por ejemplo:</p><p class="aq">{e(first["question"])}</p><div class="aopts"><a href="{href}">Sí</a><a href="{href}">No</a><a href="{href}">No lo sé</a></div>'
         f'<p class="why"><b>Por qué lo pregunto:</b> {e(first.get("rule") or "")} {cit(m, first.get("cite"))}</p>') if first else ""
    pn = [x for x in ((m["pro"].get("partners") or {}).get("needs") or []) if isinstance(x, dict)]
    soc = "".join(f'<li><b>{e(x.get("profile") or "")}</b><span>{e(x.get("route") or "")}</span></li>' for x in pn[:4])
    return f"""<aside class="adv" id="asesor" aria-label="Asesor gratuito">
<button class="advh" type="button" aria-expanded="false"><span class="av">U</span><span><b>Tu asesor de esta licitación</b><small><i class="on"></i>Gratis · ha leído los {len(m["f"]["docs"])} documentos oficiales</small></span><span class="chev">⌃</span></button>
<div class="advb"><div class="tabs" role="tablist"><button type="button" class="a" data-t="d">Diagnóstico</button><button type="button" data-t="p">Preguntar</button>{'<button type="button" data-t="s">Socios</button>' if soc else ''}</div>
<div class="tab" data-p="d"><p class="lead">¿Puede ganar tu empresa? Te hago unas preguntas (≈5 min) y te digo si cumples, qué puntos sacarías y qué rebaja tiene sentido.</p>
<p class="stepn"><span>{n_steps} pasos · lo que revisamos</span><span>≈ 5 min</span></p>
<div class="reqs">{chips}</div>{q}
<a class="abtn" href="{href}">Empezar el diagnóstico gratuito</a><p class="fine">Resultado al momento y en PDF. Si quieres, un consultor de Ullswater te ayuda después a preparar la oferta.</p></div>
<div class="tab" data-p="p" hidden><p class="lead">Pregúntame lo que quieras de esta licitación. Contesto citando el documento y la página.</p><div class="askb">{ask_html}</div></div>
{f'<div class="tab" data-p="s" hidden><p class="lead">Perfiles que te pueden faltar para presentarte:</p><ul class="soc">{soc}</ul><a class="abtn ghost" href="#socios">Ver socios y correo modelo</a></div>' if soc else ''}
</div>
<script>(function(){{var a=document.currentScript.parentNode;a.querySelectorAll('.tabs button').forEach(function(b){{b.addEventListener('click',function(){{a.querySelectorAll('.tabs button').forEach(function(x){{x.classList.toggle('a',x===b)}});a.querySelectorAll('.tab').forEach(function(t){{t.hidden=t.getAttribute('data-p')!==b.getAttribute('data-t')}})}})}});
var h=a.querySelector('.advh');h.addEventListener('click',function(){{var o=a.classList.toggle('open');h.setAttribute('aria-expanded',o)}});document.querySelectorAll('[data-open-adv]').forEach(function(l){{l.addEventListener('click',function(ev){{if(window.innerWidth<980){{ev.preventDefault();a.classList.add('open')}}}})}})}})();</script>
</aside>"""


# ---------------------------------------------------------------- web layout

def web(f, idx, rules=None, comp=None, local=None, pdf_url=None, diag_url=None, ask_html="", crumbs=None, today=None):
    m = model(f, idx, rules, comp, today=today)
    cr = crumbs or e(f.get("crumbs") or "Licitaciones › España")
    details = "".join(f'<details class="card span4 fold"><summary>{e(t)}</summary><div class="fb-in">{b}</div></details>' for t, b in detail_cards(m))
    return f"""<div class="fb">
<div class="fb-head"><p class="crumb">{cr}</p><div class="hrow"><div><div class="pills">{head_pills(m)}</div><h1>{headline(f)}</h1>
<p class="buyer">{e(f["buyer"])} · Expte. {e(f["ref"])}</p></div>
<div class="btns">{f'<a class="btn" href="{e(pdf_url)}" download>Descargar PDF</a>' if pdf_url else ''}<a class="btn" href="{e(f["official_url"])}" target="_blank" rel="noopener">Ficha oficial</a><a class="btn p" href="{e(diag_url or '#asesor')}" data-open-adv>¿Te presentas?</a></div></div>
<p class="lede">{e(f.get("lede") or f["summary"][0])}</p></div>
<div class="fb-grid"><div class="cards">
{kpis(m)}
{verdict_card(m)}
{points_card(m)}
{sim_web(m)}
{f'<div class="card span4"><h3>Riesgos leídos en la letra pequeña <span>{len(m["traps"])} encontrados</span></h3>{risk_cols(m)}</div>' if m["traps"] else ''}
<div class="card span4"><h3>Tu calendario hasta el cierre <span>{short(m["pub"])} publicada</span></h3>{timeline(m)}</div>
{money_cards(m)}
{comp_card(m)}
{lots_card(m)}
{who_card(m)}
{envelopes_card(m)}
{memoria_card(m)}
{partners_card(m)}
<div class="sect span4"><h2>Todo lo que dicen los pliegos</h2><p class="mut">El detalle, con la página de donde sale cada dato. Ábrelo cuando lo necesites.</p></div>
{details}
<details class="card span4 fold"><summary>Documentos oficiales</summary><div class="fb-in">{files_table(m, local)}</div></details>
<p class="disc span4">{disclaimer(m)}</p>
</div>
{advisor(m, diag_url, ask_html)}
</div></div>"""


# ---------------------------------------------------------------- PDF layout (A4, page by page)

def pdf(f, idx, rules=None, comp=None):
    m = model(f, idx, rules, comp, pdf=True)
    det = detail_cards(m)
    chapter = lambda n, t, sub="": f'<div class="chap"><span>{n}</span><div><h2>{t}</h2>{f"<p>{sub}</p>" if sub else ""}</div></div>'  # noqa: E731
    p2 = "".join(x for x in [f'<div class="card span4"><h3>Riesgos leídos en la letra pequeña <span>{len(m["traps"])}</span></h3>{risk_cols(m)}</div>' if m["traps"] else "",
                             f'<div class="card span4"><h3>Calendario hasta el cierre</h3>{timeline(m)}</div>', sim_pdf(m), comp_card(m)] if x)
    p3 = who_card(m) + lots_card(m)
    p4 = envelopes_card(m)
    p5 = memoria_card(m)
    p6 = partners_card(m)
    annex = "".join(f'<div class="card ann"><h3>{e(t)}</h3>{b}</div>' for t, b in det)
    pages = [f"""<section class="pg cover"><div class="band"><img src="{LOGO_W}" alt="Ullswater Investments"><p class="kick">Ficha de licitación · {e((f.get("tags") or {}).get("contract") or "")}</p>
<h1>{headline(f)}</h1><p class="sub">{e(f["buyer"])} · Expte. {e(f["ref"])}</p><div class="pills">{head_pills(m)}</div></div>
<div class="cards">{kpis(m, 62)}{verdict_card(m)}{points_card(m, size=120)}{money_cards(m)}</div>
<div class="cta"><b>¿Te presentas?</b> Haz gratis el diagnóstico de esta licitación en la ficha web: requisitos, puntos, rebaja recomendada y hoja de ruta, en 5 minutos.</div></section>"""]
    if p2:
        pages.append(f'<section class="pg">{chapter(2, "Cómo se gana y qué puede salir mal", e(m["win"].get("insight") or ""))}<div class="cards">{p2}</div></section>')
    if p3.strip():
        pages.append(f'<section class="pg soft">{chapter(3, "¿Puede presentarse tu empresa?")}<div class="cards">{p3}</div></section>')
    if p4:
        pages.append(f'<section class="pg">{chapter(4, "Qué tienes que presentar")}<div class="cards">{p4}</div></section>')
    if p5:
        pages.append(f'<section class="pg">{chapter(len(pages) + 1, "La memoria técnica")}<div class="cards">{p5}</div></section>')
    if p6:
        pages.append(f'<section class="pg">{chapter(len(pages) + 1, "Socios y subcontratas")}<div class="cards">{p6}</div></section>')
    pages.append(f'<section class="pg">{chapter("A", "Anexo: todo lo que dicen los pliegos", "Cada dato con el documento y la página de donde sale.")}<div class="annex">{annex}'
                 f'<div class="card ann"><h3>Documentos oficiales</h3>{files_table(m)}</div></div><p class="disc">{disclaimer(m)}</p></section>')
    # fix chapter numbers in order
    out, k = [], 1
    for p in pages[1:]:
        k += 1
        import re
        out.append(re.sub(r'<div class="chap"><span>\d+</span>', f'<div class="chap"><span>{k}</span>', p, count=1))
    return pages[0] + "".join(out)


# ---------------------------------------------------------------- CSS: shared components, then each layout

TOKENS = "--navy:#14254d;--navy2:#0d1a38;--gold:#c9a646;--gold2:#e9c75a;--ink:#1a2233;--mut:#5f687c;--line:#e6e9f0;--bg:#f3f5f9;--card:#fff;--r:#b42318;--rb:#fdecea;--y:#8a5a00;--yb:#fdf4dc;--g:#16794a;--gb:#eaf7f0"

COMP = """
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px 18px;box-shadow:0 1px 2px rgba(16,32,63,.04);min-width:0}
.card h3{margin:0 0 12px;font-size:13px;font-weight:600;color:var(--mut);display:flex;justify-content:space-between;gap:10px;align-items:baseline;letter-spacing:.01em}
.card h3 span{font-weight:500;font-size:12px;text-align:right}
.mut{color:var(--mut)}.sm{font-size:13px;line-height:1.5;margin:8px 0 0}
.pills{display:flex;gap:6px;flex-wrap:wrap}.pill{display:inline-block;font-size:12px;font-weight:600;padding:4px 10px;border-radius:99px;background:#fff;border:1px solid var(--line);color:var(--ink);white-space:nowrap}
.pill.r{background:var(--rb);color:var(--r);border-color:#f7c9c3}.pill.y{background:var(--yb);color:var(--y);border-color:#f0dc9f}.pill.g{background:var(--gb);color:var(--g);border-color:#bfe5d0}.pill.n{background:var(--navy);color:#fff;border-color:var(--navy)}
.kp{display:flex;align-items:center;gap:12px}.kp b{display:block;font-size:26px;font-weight:800;color:var(--navy);letter-spacing:-.02em;line-height:1.1}.kp small{display:block;font-size:12.5px;color:var(--mut);margin-top:3px}
.ring{flex:none}.big{font-size:28px;font-weight:800;color:var(--navy);letter-spacing:-.02em}
.vd{display:flex;gap:16px;align-items:center}.vd .gauge{flex:none}.vd small{display:block;margin-top:8px;font-size:12.5px;color:var(--mut)}.vdt{margin:10px 0 0;font-size:14px;line-height:1.55;color:#3a4357}.vdt b{color:var(--navy)}
.go{display:inline-block;font-size:17px;font-weight:800;padding:4px 12px;border-radius:8px}.go.hi{background:var(--gb);color:var(--g)}.go.mid{background:var(--yb);color:var(--y)}.go.lo{background:var(--rb);color:var(--r)}
.pts{display:flex;gap:16px;align-items:center}.pts .donut{flex:none}.pts ul{list-style:none;margin:0;padding:0;font-size:13px;flex:1;min-width:0}
.pts li{display:flex;justify-content:space-between;gap:8px;padding:4px 0;border-bottom:1px dashed var(--line)}.pts li i{display:inline-block;width:10px;height:10px;border-radius:3px;margin-right:7px;vertical-align:-1px}
.ins{background:#f7f4ec;border-left:3px solid var(--gold);border-radius:0 8px 8px 0;padding:9px 12px;font-size:13.5px;line-height:1.5;margin:10px 0 0}
.risk{display:grid;gap:10px}.rk{border-radius:12px;padding:12px}
.rk h4{margin:0 0 4px;font-size:12px;text-transform:uppercase;letter-spacing:.06em;display:flex;justify-content:space-between}.rk h4 em{font-style:normal;opacity:.7}
.rk.r{background:#fdf1ef}.rk.r h4{color:var(--r)}.rk.y{background:#fdf8e9}.rk.y h4{color:var(--y)}.rk.g{background:var(--gb)}.rk.g h4{color:var(--g)}
.rki{background:#fff;border-radius:9px;padding:9px 11px;font-size:13px;margin-top:7px;line-height:1.45}.rki b{display:block;font-size:13.5px;color:var(--ink)}.rki span{color:#4b5468}
.tl{display:grid;padding-top:4px}.tp:after{content:"";position:absolute;top:5px;left:50%;width:100%;height:3px;background:#e2e6ee}.tp:last-child:after{display:none}
.tp{position:relative;text-align:center;font-size:12px;color:var(--mut);padding:0 4px;line-height:1.35}
.tp:before{content:"";display:block;width:12px;height:12px;border-radius:50%;background:#fff;border:3px solid var(--navy);margin:0 auto 8px;position:relative;z-index:1}
.tp b{display:block;color:var(--ink);font-size:12.5px;margin-bottom:2px}.tp.past:before{background:var(--navy)}.tp.past{opacity:.92}.tp.end:before{border-color:#e0662f;background:#e0662f}.tp.end b{color:#c2410c}
.stats{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}.stats div{background:var(--bg);border-radius:12px;padding:12px}.stats b{display:block;font-size:24px;font-weight:800;color:var(--navy)}.stats span{font-size:12.5px;color:var(--mut)}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}.chip{background:#eef1f7;border-radius:99px;padding:5px 11px;font-size:12.5px;color:var(--navy);font-weight:500}
.routes{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:10px}.route{border:1px solid var(--line);border-top:4px solid var(--gold);border-radius:12px;padding:11px 13px;font-size:13px}
.route.g{border-top-color:#22b07d}.route.r{border-top-color:#e46a4f}.route b{font-size:14px;color:var(--navy)}.route em{font-style:normal;font-size:11.5px;font-weight:700;margin-left:6px;padding:2px 7px;border-radius:6px;background:var(--yb);color:var(--y)}
.route.g em{background:var(--gb);color:var(--g)}.route.r em{background:var(--rb);color:var(--r)}.route p{margin:6px 0 0;color:#4b5468;line-height:1.45}
.h4{font-size:13px;color:var(--navy);margin:16px 0 0}.bars{display:grid;gap:7px;margin-top:8px}.bar{display:grid;grid-template-columns:minmax(0,1.3fr) 2fr 54px;gap:10px;align-items:center;font-size:13px}
.bar i{font-style:normal;color:var(--y);font-size:11px}.bar div{height:9px;background:#eef1f7;border-radius:9px;overflow:hidden}.bar div i{display:block;height:100%;background:var(--gold)}.bar b{text-align:right;color:var(--navy)}
.envs{display:grid;gap:12px}.env{background:var(--bg);border-radius:12px;padding:12px}
.env h4{margin:0;font-size:13.5px;color:var(--navy);display:flex;gap:8px;align-items:flex-start;line-height:1.35}.en{flex:none;width:22px;height:22px;border-radius:50%;background:var(--navy);color:#fff;font-size:12px;display:inline-flex;align-items:center;justify-content:center}
.chk{list-style:none;margin:8px 0 0;padding:0}.chk li{background:#fff;border-radius:9px;padding:8px 10px;margin-top:6px;font-size:12.5px}.chk label{display:flex;gap:8px;align-items:flex-start}
.chk input{margin-top:3px;accent-color:var(--navy)}.chk b{color:var(--ink)}.chk em{font-style:normal;font-size:11px;background:#eef1f7;color:var(--navy);border-radius:5px;padding:1px 6px;margin-left:4px}.chk small{display:block;color:#4b5468;margin-top:3px;line-height:1.4}
.mem{border:1px solid var(--line);border-radius:12px;margin-top:8px;padding:0 14px}.mem summary{cursor:pointer;padding:12px 0;display:flex;gap:10px;align-items:baseline;flex-wrap:wrap;list-style:none}
.mem summary::-webkit-details-marker{display:none}.mem summary b{color:var(--navy);font-size:14.5px}.tag{font-size:12px;font-weight:700;background:var(--yb);color:var(--y);border-radius:6px;padding:2px 8px}.mem summary small{color:var(--mut);font-size:12px}
.memg{display:grid;grid-template-columns:1fr 1fr;gap:16px;font-size:13.5px}.memg h5{margin:0 0 4px;font-size:12px;text-transform:uppercase;letter-spacing:.05em;color:var(--mut)}.memg ol,.memg ul{margin:0;padding-left:18px;line-height:1.5}.mem .ins{margin-bottom:12px}
.more{margin-top:12px;font-size:13.5px}.more summary{cursor:pointer;color:var(--navy);font-weight:600}.more pre{white-space:pre-wrap;font:13px/1.5 Inter,sans-serif;background:var(--bg);border-radius:10px;padding:12px}
dl{margin:0}.row{display:grid;grid-template-columns:200px 1fr;gap:12px;padding:8px 0;border-bottom:1px solid var(--line);font-size:13.5px;line-height:1.5}.row dt{font-weight:600;color:var(--navy)}.row dd{margin:0}
.cite{display:inline-block;font-size:11px;font-weight:600;color:var(--navy);background:#eef1f7;border-radius:5px;padding:1px 6px;margin:0 3px 0 0;text-decoration:none;white-space:nowrap}
.tbl{width:100%;border-collapse:collapse;font-size:13px}.tbl td,.tbl th{padding:8px 6px;border-bottom:1px solid var(--line);text-align:left}.tbl th{font-size:11.5px;color:var(--mut);font-weight:600;text-transform:uppercase;letter-spacing:.04em}.tbl .c{text-align:center}
.lots{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:10px}.lot{background:var(--bg);border-radius:12px;padding:11px}.lot small{font-size:11px;font-weight:700;color:var(--y);text-transform:uppercase}.lot b{display:block;font-size:18px;color:var(--navy)}.lot span{font-size:12px;color:var(--mut)}.lb{height:6px;background:#e2e6ee;border-radius:6px;margin-top:8px}.lb i{display:block;height:100%;background:var(--gold);border-radius:6px}
.fq{padding:8px 0;border-bottom:1px solid var(--line);font-size:13.5px}.fq b{color:var(--navy)}.fq p{margin:4px 0 0}
h5{font-size:13px;color:var(--navy);margin:14px 0 4px}
"""

WEB = """
.fb{%TOK%;color:var(--ink);font-family:Inter,system-ui,-apple-system,"Segoe UI",sans-serif;background:var(--bg);padding:0 0 40px}
.fb *{box-sizing:border-box}
.fb .fb-head{max-width:1320px;margin:0 auto;padding:18px 24px 14px}.fb .crumb{font-size:13px;color:var(--mut);margin:0 0 10px}.fb .crumb a{color:var(--mut)}
.fb .hrow{display:flex;justify-content:space-between;align-items:flex-end;gap:20px}.fb h1{font-size:30px;line-height:1.15;font-weight:800;margin:10px 0 6px;color:var(--navy);letter-spacing:-.02em;max-width:820px}
.fb .buyer{margin:0;color:var(--mut);font-size:14px}.fb .lede{margin:12px 0 0;max-width:860px;font-size:15.5px;line-height:1.6;color:#3a4357}
.fb .btns{display:flex;gap:8px;flex:none}.fb .btn{padding:11px 16px;border-radius:10px;font-weight:600;font-size:14px;background:#fff;border:1px solid var(--line);color:var(--navy);text-decoration:none;white-space:nowrap}.fb .btn.p{background:var(--gold);border-color:var(--gold);color:#10203f}
.fb .fb-grid{max-width:1320px;margin:0 auto;padding:6px 24px 0;display:grid;grid-template-columns:minmax(0,1fr) 360px;gap:18px;align-items:start}
.fb .cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px}.fb .span2{grid-column:span 2}.fb .span4{grid-column:span 4}
.fb .sect h2{margin:18px 0 2px;font-size:20px;color:var(--navy)}.fb .sect p{margin:0}
.fb .fold{padding:0}.fb .fold summary{cursor:pointer;list-style:none;padding:15px 18px;font-weight:700;color:var(--navy);font-size:15px;display:flex;justify-content:space-between}
.fb .fold summary::-webkit-details-marker{display:none}.fb .fold summary:after{content:"+";font-size:20px;line-height:1;color:var(--mut)}.fb .fold[open] summary:after{content:"−"}.fb .fb-in{padding:0 18px 16px}
.fb .disc{font-size:12.5px;color:var(--mut);line-height:1.5;margin:6px 2px 0}
/* simulator */
.fb .sim{display:grid;grid-template-columns:minmax(0,1fr) 260px;gap:22px;align-items:start}.fb .sl{display:block;margin:0 0 14px}.fb .sl>span{display:flex;justify-content:space-between;font-size:13px;margin-bottom:6px}
.fb .sl b{color:var(--navy)}.fb .sl select{width:100%;font:14px Inter,sans-serif;padding:8px;border:1px solid var(--line);border-radius:9px;margin-top:4px}
.fb input[type=range]{-webkit-appearance:none;appearance:none;width:100%;height:8px;border-radius:9px;background:#e2e6ee;outline:none}
.fb input.zone{background:linear-gradient(90deg,#e2e6ee 0 var(--z,70%),transparent var(--z,70%)),repeating-linear-gradient(45deg,#f4b4aa 0 4px,#fdecea 4px 8px)}
.fb input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:20px;height:20px;border-radius:50%;background:#fff;border:3px solid var(--navy);cursor:pointer}
.fb input[type=range]::-moz-range-thumb{width:16px;height:16px;border-radius:50%;background:#fff;border:3px solid var(--navy);cursor:pointer}
.fb .score{text-align:center}.fb .score b{display:block;font-size:64px;font-weight:800;color:var(--navy);letter-spacing:-.04em;line-height:1}.fb .score span{color:var(--mut);font-size:13px}
.fb .simw{margin:10px 0;font-size:12.5px;padding:8px 10px;border-radius:9px;line-height:1.4}.fb .simw.r{background:var(--rb);color:var(--r)}.fb .simw.y{background:var(--yb);color:var(--y)}.fb .simw.g{background:var(--gb);color:var(--g)}
.fb .simb{list-style:none;margin:0;padding:0;font-size:12.5px}.fb .simb li{display:flex;justify-content:space-between;gap:8px;padding:5px 0;border-bottom:1px dashed var(--line)}.fb .simb small{display:block;color:var(--mut);font-size:11.5px}.fb .simb em{font-style:normal;color:var(--mut);font-weight:400;margin-left:3px}
/* advisor */
.fb .adv{position:sticky;top:16px;background:#fff;border:1px solid var(--line);border-radius:18px;overflow:hidden;box-shadow:0 10px 30px rgba(16,32,63,.08)}
.fb .advh{all:unset;box-sizing:border-box;width:100%;background:var(--navy);color:#fff;padding:15px 18px;display:flex;gap:12px;align-items:center;cursor:default}
.fb .av{flex:none;width:40px;height:40px;border-radius:12px;background:var(--gold);display:inline-flex;align-items:center;justify-content:center;font-weight:800;color:var(--navy);font-size:17px}
.fb .advh b{display:block;font-size:15px}.fb .advh small{font-size:12px;color:#c7d0e4}.fb .on{display:inline-block;width:8px;height:8px;border-radius:50%;background:#22b07d;margin-right:6px}.fb .chev{display:none;margin-left:auto}
.fb .tabs{display:flex;border-bottom:1px solid var(--line)}.fb .tabs button{all:unset;flex:1;text-align:center;padding:12px 6px;font-size:13.5px;font-weight:600;color:var(--mut);cursor:pointer}.fb .tabs .a{color:var(--navy);box-shadow:inset 0 -3px var(--gold)}
.fb .tab{padding:16px 18px}.fb .lead{margin:0 0 12px;font-size:13.5px;line-height:1.5;color:#3a4357}
.fb .prog{height:6px;background:#e8ebf2;border-radius:9px}.fb .prog i{display:block;height:100%;background:var(--gold);border-radius:9px}.fb .stepn{display:flex;justify-content:space-between;font-size:12px;color:var(--mut);margin:6px 0 10px}
.fb .reqs{display:flex;flex-wrap:wrap;gap:5px;margin-bottom:12px}.fb .reqs span{font-size:11.5px;padding:5px 8px;border-radius:8px;background:var(--bg);color:var(--mut)}.fb .reqs .cur{background:var(--yb);color:var(--y);font-weight:600}
.fb .ex{margin:0 0 4px;font-size:12px;color:var(--mut);text-transform:uppercase;letter-spacing:.05em;font-weight:600}.fb .aq{font-weight:700;font-size:15.5px;color:var(--navy);margin:0 0 10px;line-height:1.35}.fb .aopts{display:grid;gap:7px}.fb .aopts a{border:1px solid var(--line);border-radius:10px;padding:10px 12px;font-size:14px;color:var(--ink);text-decoration:none}.fb .aopts a:hover{border-color:var(--navy);background:#f2f5fb}
.fb .why{background:var(--bg);border-radius:10px;padding:10px 12px;font-size:12.5px;line-height:1.5;margin:10px 0 0}.fb .why b{color:var(--navy)}
.fb .abtn{display:block;text-align:center;margin-top:14px;background:var(--gold);color:#10203f;font-weight:700;padding:12px;border-radius:10px;text-decoration:none;font-size:14.5px}.fb .abtn.ghost{background:#fff;border:1px solid var(--line);color:var(--navy)}
.fb .fine{font-size:12px;color:var(--mut);margin:8px 0 0;line-height:1.45}.fb .soc{list-style:none;margin:0;padding:0}.fb .soc li{border:1px solid var(--line);border-radius:10px;padding:9px 11px;margin-bottom:7px;font-size:13px}.fb .soc b{display:block;color:var(--navy)}.fb .soc span{font-size:12px;color:var(--mut)}
.fb .askb .ask{display:flex;gap:8px}.fb .askb input{flex:1;min-width:0;border:1px solid var(--line);border-radius:10px;padding:11px;font:14px Inter,sans-serif}.fb .askb button[type=submit]{background:var(--navy);color:#fff;border:0;border-radius:10px;padding:0 14px;font-weight:700;cursor:pointer}
.fb .askb .achips{display:flex;flex-direction:column;gap:6px;margin-top:10px}.fb .askb .achip{text-align:left;background:var(--bg);border:0;border-radius:9px;padding:9px 11px;font:13px Inter,sans-serif;color:var(--navy);cursor:pointer}
@media(max-width:1100px){.fb .fb-grid{grid-template-columns:minmax(0,1fr) 320px}.fb .sim{grid-template-columns:1fr}}
@media(max-width:980px){.fb .fb-grid{grid-template-columns:minmax(0,1fr);padding-bottom:84px}
 .fb .adv{position:fixed;left:10px;right:10px;bottom:10px;top:auto;z-index:50;border-radius:16px;max-height:82vh;display:flex;flex-direction:column}
 .fb .advh{cursor:pointer}.fb .chev{display:block;transition:transform .2s}.fb .adv .advb{display:none;overflow:auto}.fb .adv.open .advb{display:block}.fb .adv.open .chev{transform:rotate(180deg)}}
@media(max-width:700px){.fb .fb-head{padding:14px 14px 8px}.fb .fb-grid{padding:4px 12px 84px}.fb h1{font-size:23px}.fb .hrow{display:block}.fb .btns{margin-top:12px;flex-wrap:wrap}.fb .btns .btn{flex:1;text-align:center;padding:10px}
 .fb .cards{grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:10px}.fb .cards>*,.fb .chk span{min-width:0;overflow-wrap:anywhere}.fb .tbl td:first-child{overflow-wrap:anywhere}.fb .pills .pill{white-space:normal}.fb .span2,.fb .span4{grid-column:span 2}.fb .card{padding:14px}.fb .kp{flex-direction:column;align-items:flex-start;gap:6px}.fb .kp b{font-size:20px}.fb .kpi .ring{width:58px;height:58px}
.fb .pts{flex-direction:column}.fb .memg,.fb .stats{grid-template-columns:1fr}.fb .risk,.fb .envs{grid-template-columns:minmax(0,1fr)!important}.fb .row{grid-template-columns:1fr;gap:2px}
 .fb .tl{grid-template-columns:1fr!important;gap:0}.fb .tp:after{top:14px;left:6px;width:3px;height:100%}.fb .tp{text-align:left;display:grid;grid-template-columns:20px 70px 1fr;gap:8px;padding:5px 0}.fb .tp:before{margin:2px 0 0}.fb .tp b{margin:0}
 .fb .bar{grid-template-columns:1fr 70px 44px}.fb .lede{font-size:14.5px}}
"""

PDF = """
@page{size:A4;margin:13mm 12mm 15mm;background:#f3f5f9;
 @bottom-left{content:"Ullswater Investments · ficha de licitación · ullswaterinvestments.com";font:7pt Inter,sans-serif;color:#5f687c}
 @bottom-right{content:counter(page) " / " counter(pages);font:7pt Inter,sans-serif;color:#5f687c}}
@page :first{margin:0 0 15mm;background:#f3f5f9}
html{%TOK%;font-family:Inter,sans-serif;color:var(--ink);font-size:9pt;line-height:1.4}body{margin:0}
.pg{break-before:page}.pg.cover{break-before:auto}.pg.soft{break-before:auto;margin-top:6mm}.chap{break-after:avoid}
.band{background:var(--navy);color:#fff;padding:12mm 12mm 8mm}.band img{height:16px}.kick{margin:8mm 0 2mm;color:var(--gold2);font-size:7.5pt;font-weight:700;letter-spacing:.12em;text-transform:uppercase}
.band h1{font-size:22pt;line-height:1.1;margin:0 0 2mm;font-weight:800;letter-spacing:-.02em}.band .sub{margin:0 0 4mm;color:#c7d0e4;font-size:8.5pt}
.band .pill{background:rgba(255,255,255,.12);border-color:rgba(255,255,255,.25);color:#fff}.band .pill.r{background:var(--rb);color:var(--r)}.band .pill.y{background:var(--yb);color:var(--y)}.band .pill.g{background:var(--gb);color:var(--g)}
.cover .cards{margin:5mm 12mm 0}.cta{margin:4mm 12mm 0;background:var(--gold);color:var(--navy2);border-radius:10px;padding:3mm 4mm;font-size:9pt}
.cards{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:3mm}.span2{grid-column:span 2}.span4{grid-column:span 4}
.card{border-radius:10px;padding:3.2mm 3.6mm;box-shadow:none;break-inside:avoid}.card.flow{break-inside:auto}.card h3{font-size:7.5pt;margin-bottom:2mm}.card h3 span{font-size:7pt}
.kp{gap:2.4mm}.kp b{font-size:13pt;white-space:nowrap}.kp small{font-size:7pt}.ring{width:15mm;height:15mm}.tp:after{top:4px;height:2px}.tp span{font-size:6.6pt}.big{font-size:17pt}.sm{font-size:7.8pt}.pill{font-size:7pt;padding:1mm 2.4mm}
.vd{gap:3mm}.vd .gauge{width:26mm;height:15mm}.vdt{font-size:8pt}.vd small{font-size:7pt}.go{font-size:10pt}.pts{gap:3mm}.pts .donut{width:27mm;height:27mm}.pts ul{font-size:7.8pt}.pts li{padding:.6mm 0}
.ins{font-size:8pt;padding:2mm 3mm}
.chap{display:flex;gap:4mm;align-items:center;margin:0 0 4mm;padding-bottom:3mm;border-bottom:2px solid var(--navy)}.chap span{flex:none;width:9mm;height:9mm;border-radius:3mm;background:var(--navy);color:var(--gold2);font-weight:800;font-size:12pt;display:flex;align-items:center;justify-content:center}
.chap div{flex:1}.chap h2{margin:0;font-size:15pt;color:var(--navy);letter-spacing:-.01em}.chap p{margin:1mm 0 0;color:var(--mut);font-size:8.5pt}
.rk{padding:2.4mm}.rk h4{font-size:7pt}.rki{font-size:7.4pt;padding:1.6mm 2.2mm;margin-top:1.4mm;break-inside:avoid;line-height:1.35}.rki b{font-size:8.2pt}
.tp{font-size:7pt}.tp b{font-size:7.6pt}.tp:before{width:8px;height:8px;border-width:2px;margin-bottom:5px}
.stats b{font-size:14pt}.stats span{font-size:7.5pt}.stats div{padding:2.4mm}
.chip{font-size:7.5pt;padding:1mm 2.4mm}.route{font-size:7.8pt;padding:2.4mm 3mm;break-inside:avoid}.route b{font-size:8.5pt}.route em{font-size:7pt}.routes{grid-template-columns:repeat(3,minmax(0,1fr));gap:2.4mm}
.bar{font-size:7.8pt;grid-template-columns:55mm 1fr 14mm}.h4{font-size:8.5pt}
.envs{gap:2.4mm}.env{padding:2.4mm}.env h4{font-size:8.2pt}.chk li{font-size:7.6pt;padding:1.6mm 2mm;break-inside:avoid}.chk input{display:none}.chk label:before{content:"";flex:none;width:9px;height:9px;border:1.2px solid var(--navy);border-radius:2px;margin-top:2px}
.mem{padding:0 3mm;break-inside:avoid;margin-top:2.4mm}.mem summary{padding:2.4mm 0}.mem summary b{font-size:9pt}.memg{font-size:8pt;gap:4mm}.memg h5{font-size:7pt}
.more{font-size:8pt}.more summary{font-size:8.5pt}.more pre{font-size:7.8pt;padding:3mm}
.row{grid-template-columns:42mm 1fr;font-size:7.9pt;padding:1.4mm 0;break-inside:avoid}.cite{font-size:6.6pt;padding:0 1.4mm}
.tbl{font-size:8pt}.tbl td,.tbl th{padding:1.6mm 1.4mm}.tbl th{font-size:6.8pt}.simt td.c{font-weight:700;color:var(--navy);font-size:9.5pt}
.annex{columns:2;column-gap:4mm}.ann{break-inside:auto;margin-bottom:3mm;padding:3mm}.ann .row{grid-template-columns:1fr;gap:.4mm;font-size:7.4pt}.ann .fq{font-size:7.4pt}.ann .tbl{font-size:7pt}.ann h3{font-size:9pt;color:var(--navy);font-weight:700}.fq{font-size:7.9pt;padding:1.6mm 0;break-inside:avoid}h5{font-size:8pt}
.disc{font-size:7pt;color:var(--mut);margin-top:3mm}
"""


def scope(css, sc=".fb"):
    import re

    def fix(mm):
        sels = ",".join(f"{sc} {x.strip()}" for x in mm.group(1).split(","))
        return f"{sels}{{{mm.group(2)}}}"
    return re.sub(r"([^{}@]+)\{([^{}]*)\}", fix, css)


def css_web():
    return scope(COMP) + WEB.replace("%TOK%", TOKENS)


def css_pdf():
    return COMP + PDF.replace("%TOK%", TOKENS)


FONTS = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&display=swap">'


def main(d):
    d = Path(d)
    f = json.loads((d / "ficha.json").read_text(encoding="utf-8"))
    idx = json.loads((d / "index.json").read_text(encoding="utf-8"))
    rules = json.loads((d / "reglas.json").read_text(encoding="utf-8")) if (d / "reglas.json").exists() else None
    comp = None
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tenders" / "diagnostico"))
        import diag_build as D
        comp = D.competition(rules) if rules else None
    except Exception:  # noqa: BLE001
        pass
    ask = ('<form class="ask"><input placeholder="Ej.: ¿qué experiencia piden al jefe de obra?"><button type="submit">↑</button></form><div class="achips">'
           + "".join(f'<button type="button" class="achip">{e(x["q"])}</button>' for x in (f.get("faq") or [])[:4] if isinstance(x, dict)) + "</div>")
    top = (f'<div style="background:#14254d;height:60px;display:flex;align-items:center;padding:0 24px"><img src="{LOGO_W}" style="height:24px" alt=""></div>')
    (d / "ficha-b.html").write_text(f'<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">{FONTS}'
                                    f'<style>body{{margin:0;background:#f3f5f9}}{css_web()}</style></head><body>{top}'
                                    f'{web(f, idx, rules, comp, pdf_url="ficha-b.pdf", ask_html=ask, today=date.fromisoformat(f["reviewed"]))}</body></html>', encoding="utf-8")
    html = f'<!doctype html><html lang="es"><head><meta charset="utf-8">{FONTS}<style>{css_pdf()}</style></head><body>{pdf(f, idx, rules, comp)}</body></html>'
    (d / "ficha-b-pdf.html").write_text(html, encoding="utf-8")
    from weasyprint import HTML
    HTML(string=html, base_url=str(d)).write_pdf(d / "ficha-b.pdf")
    print("ok", d / "ficha-b.html", d / "ficha-b.pdf")


if __name__ == "__main__":
    main(sys.argv[1])
