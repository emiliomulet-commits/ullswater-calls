"""Render one tender factsheet (ficha.json, written from reading every official document) as a web page and a PDF.

python tools/ficha_render.py samples/ficha-licitacion/20957771  ->  ficha.html (self-contained) + ficha.pdf
Every fact carries its source: document + page ("ANX 13" = Anexos al PCAP, page 13), linked to the official PDF page.
"""
import json
import sys
from datetime import date
from html import escape as e
from pathlib import Path

MON = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def eur(v):
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".") + " €"


def eur0(v):
    return f"{v:,.0f}".replace(",", ".") + " €"


def fd(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} de {MON[d.month - 1]} de {d.year}"


def cites(c, docs_url, pdf=False):
    """'ANX 13 · PPT 1–3' -> source chips linked to the official PDF page."""
    out = []
    for part in [x.strip() for x in (c or "").split("·") if x.strip()]:
        k, _, pg = part.partition(" ")
        first = pg.split("–")[0].strip()
        url = docs_url.get(k, "")
        if url and first.isdigit() and not pdf:
            out.append(f'<a class="cite" href="{e(url)}#page={first}" target="_blank" rel="noopener" title="Abrir el documento oficial en la página {first}">{e(k)} p.{e(pg)}</a>')
        else:
            out.append(f'<span class="cite">{e(k)} p.{e(pg)}</span>')
    return "".join(out)


def rows(items, docs_url, pdf=False):
    return "".join(f'<div class="row"><dt>{e(k)}</dt><dd>{e(v)} {cites(c, docs_url, pdf)}</dd></div>' for k, v, c in items)


LOGO = "data:image/svg+xml;base64," + __import__("base64").b64encode((Path(__file__).resolve().parent.parent / "scripts" / "fichas_assets" / "logo_white.svg").read_bytes()).decode()


COLORS = ["#c9a227", "#4f7cff", "#22b07d", "#e46a4f", "#8b5cf6", "#0ea5e9"]
ICON = {
    "target": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="5"/><circle cx="12" cy="12" r="1"/>',
    "crane": '<path d="M4 21V5h14M4 5l6 6M18 5v5M15 10h6M8 21h-4"/>',
    "alert": '<path d="M12 3 2 20h20L12 3Z"/><path d="M12 10v4M12 17h.01"/>',
}


def ic(k, s=18, c="currentColor"):
    return f'<svg width="{s}" height="{s}" viewBox="0 0 24 24" fill="none" stroke="{c}" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">{ICON[k]}</svg>'


def num(v):
    return f"{v:,.0f}".replace(",", ".")


TI_CATS = {"cloud": "Nube, Azure y centro de datos", "hw": "Servidores, almacenamiento y puestos", "net": "Redes, wifi y comunicaciones",
           "sec": "Ciberseguridad", "data": "Datos, analítica e IA", "sw": "Software y licencias", "dev": "Desarrollo y servicios digitales",
           "ops": "Soporte, mantenimiento y outsourcing TI", "cctv": "Videovigilancia y seguridad IP"}


def ti_section(t, docs_url, pdf=False):
    """«Servicios TI, IA y digitales»: what a technology partner needs to know (only fichas made with FICHA_TI)."""
    if not t:
        return ""
    sc = int(t.get("score") or 0)
    lv = "hi" if sc >= 70 else "mid" if sc >= 40 else "lo"
    cats = "".join(f'<span class="tc">{e(TI_CATS.get(c, c))}</span>' for c in t.get("cats") or [])
    am = ""
    for a in t.get("amounts") or []:
        v = a.get("eur")
        val = (f"{num(v)} €" if isinstance(v, (int, float)) else "—")
        tag = '<span class="est">estimación</span>' if a.get("estimate") else ""
        am += (f'<tr><td>{e(a.get("label") or "")}</td><td class="num">{val}</td><td>{tag} {e(a.get("text") or "")} '
               f'{cites(a.get("cite"), docs_url, pdf) if a.get("cite") else ""}</td></tr>')
    named = "".join(f'<span class="br n">{e(x)}</span>' for x in t.get("brands_named") or [])
    fit = "".join(f'<span class="br">{e(x)}</span>' for x in t.get("brands_fit") or [])
    return f"""<section class="ti" id="servicios-ti"><div class="in">
 <div class="ti-h"><h2>Servicios TI, IA y digitales</h2><span class="lt {lv}">Interés TI {sc}/100</span></div>
 <p class="ti-why">{e(t.get("why") or "")}{(" <i>Nota ajustada de " + str(t.get("score_ai")) + " a " + str(sc) + ": " + e(t["score_note"]) + ".</i>") if t.get("score_note") else ""}{(" <b>Parte TI:</b> " + e(t["share"])) if t.get("share") else ""}</p>
 <div class="tcs">{cats}</div>
 <div class="ti-g"><div><h3>Qué tecnología se compra</h3><dl>{rows(t.get("buys") or [], docs_url, pdf)}</dl></div>
 <div><h3>Importes orientativos</h3>{f'<div class="tw"><table class="files"><tbody>{am}</tbody></table></div>' if am else '<p class="note">El pliego no permite separar importes.</p>'}
  <h3>Marcas y tecnologías</h3>{f'<p class="note">El pliego cita:</p><div class="brs">{named}</div>' if named else '<p class="note">El pliego no cita marcas.</p>'}
  {f'<p class="note">Fabricantes que podrían cumplir (orientativo, sin preferencia):</p><div class="brs">{fit}</div>' if fit else ''}</div></div>
 <h3>Requisitos que filtran al partner</h3><dl>{rows(t.get("reqs") or [], docs_url, pdf)}</dl>
 <div class="ti-g2"><p class="insight"><b>Cómo se gana la parte TI.</b> {e(t.get("win") or "")}</p>
 <p class="insight"><b>Oportunidad para partners.</b> {e(t.get("partners") or "")}</p></div>
</div></section>"""


TRADE_ICON = {"electricidad": "⚡", "climatizacion": "❄", "fontaneria": "💧", "cubiertas": "⌂", "renovables": "☀", "ascensores": "⇅", "telecom": "📶",
              "urbanizacion": "🛣", "tierras": "⛏", "estructura": "▦", "carpinteria_ext": "▢", "carpinteria_int": "▯", "acabados": "🖌", "fachadas": "▤",
              "incendios": "🔥", "jardineria": "🌳", "hidraulica": "≈", "albanileria": "▦"}
KIND_LABEL = {"nueva": "Obra nueva", "rehabilitacion": "Rehabilitación", "reforma": "Reforma y adecuación", "ampliacion": "Ampliación", "urbanizacion": "Urbanización",
              "carreteras": "Carreteras y firmes", "agua": "Agua y saneamiento", "instalaciones": "Instalaciones", "mantenimiento": "Mantenimiento", "demolicion": "Demolición",
              "eficiencia": "Eficiencia energética", "renovables": "Renovables", "accesibilidad": "Accesibilidad", "patrimonio": "Patrimonio", "vivienda": "Vivienda",
              "educativo": "Educativo", "sanitario": "Sanitario", "deportivo": "Deportivo", "economia_circular": "Economía circular", "adaptacion_climatica": "Adaptación al clima"}
FIT = {"sí": "hi", "si": "hi", "depende": "mid", "difícil": "lo", "dificil": "lo"}


def obras_section(o, docs_url, pdf=False):
    """«Para quién es esta obra»: the 5 ways to read a works tender (fichas made with FICHA_OBRAS)."""
    if not o:
        return ""
    cit = lambda c: cites(c, docs_url, pdf) if c else ""  # noqa: E731
    who = "".join(f'<span class="tc">{e(x)}</span>' for x in o.get("who") or [])
    tr = [x for x in o.get("trades") or [] if isinstance(x, dict)]
    mx = max([x.get("eur") or 0 for x in tr] + [1])
    bars = "".join(
        f'<div class="tb"><div class="tbl">{TRADE_ICON.get(x.get("key"), "•")} <b>{e(x.get("label") or "")}</b>{" <span class=est>estimación</span>" if x.get("estimate") else ""}'
        f'<span class="tbt">{e(x.get("text") or "")} {cit(x.get("cite"))}</span></div>'
        f'<div class="tbv"><div class="tbbar"><i style="width:{(x.get("eur") or 0) / mx * 100:.0f}%"></i></div>'
        f'<span class="num">{num(x["eur"]) + " €" if isinstance(x.get("eur"), (int, float)) else "—"}{f" · {x["pct"]:.1f} %".replace(".", ",") if isinstance(x.get("pct"), (int, float)) else ""}</span></div></div>'
        for x in tr)
    mats = "".join(
        f'<tr><td><b>{e(m.get("label") or "")}</b><br><span class="note">{e(m.get("spec") or "")}</span></td><td>{e(m.get("qty") or "")}</td>'
        f'<td class="num">{num(m["eur"]) + " €" if isinstance(m.get("eur"), (int, float)) else "—"}</td>'
        f'<td>{"".join(f"<span class='br n'>{e(b)}</span>" for b in m.get("brands") or []) or "<span class=note>Sin marca</span>"} {cit(m.get("cite"))}</td></tr>'
        for m in o.get("materials") or [] if isinstance(m, dict))
    c = o.get("capacity") or {}
    cls = "".join(f'<div class="cls"><b>{e(str(x.get("group") or ""))}{e(str(x.get("subgroup") or ""))} · cat. {e(str(x.get("category") or ""))}</b><span>{e(x.get("text") or "")} {cit(x.get("cite"))}</span></div>'
                  for x in c.get("classification") or [] if isinstance(x, dict))
    cls_h = ("Clasificación obligatoria" if c.get("classification_required") else "Clasificación (alternativa a la solvencia)") if cls else "No se exige clasificación"
    routes = "".join(f'<div class="rt {FIT.get((r.get("fit") or "").lower(), "mid")}"><b>{e({"solo": "Solo", "ute": "En UTE", "subcontrata": "Como subcontrata"}.get((r.get("route") or "").lower(), r.get("route") or ""))}</b><span class="lt {FIT.get((r.get("fit") or "").lower(), "mid")}">{e(r.get("fit") or "")}</span><p>{e(r.get("text") or "")}</p></div>'
                     for r in c.get("routes") or [] if isinstance(r, dict))
    k = o.get("kind") or {}
    fu = k.get("funds") or {}
    ktags = "".join(f'<span class="tc lt2">{e(KIND_LABEL.get(t, t))}</span>' for t in k.get("tags") or [])
    t = o.get("tech") or {}
    sc = int(t.get("score") or 0)
    lv = "hi" if sc >= 50 else "mid" if sc >= 20 else "lo"
    tech = "".join(f'<tr><td><b>{e(x.get("label") or "")}</b></td><td class="num">{num(x["eur"]) + " €" if isinstance(x.get("eur"), (int, float)) else "—"}</td>'
                   f'<td>{"<span class=est>estimación</span> " if x.get("estimate") else ""}{e(x.get("text") or "")} {cit(x.get("cite"))}</td></tr>' for x in t.get("items") or [])
    pem = o.get("pem")
    return f"""<section class="ob" id="para-quien"><div class="in">
 <div class="ti-h"><h2>Para quién es esta obra</h2></div>
 <p class="ti-why">Cinco formas de leer la misma licitación: por oficio, por material, por capacidad de la empresa, por tipo de obra y fondos, y por la tecnología que lleva dentro.</p>
 <div class="tcs">{who}</div>
 <div class="obk"><h3><span class="obn">1</span>Partidas por oficio</h3>
  <p class="note">{e(o.get("budget_source") or "")}{(" · Presupuesto de ejecución material: <b>" + num(pem) + " €</b>") if isinstance(pem, (int, float)) else ""} {cit(o.get("pem_cite"))}</p>
  <div class="tbs">{bars or '<p class="note">Los documentos no permiten separar partidas.</p>'}</div></div>
 <div class="obk"><h3><span class="obn">2</span>Productos y materiales</h3>
  {f'<div class="tw"><table class="files"><thead><tr><th>Producto</th><th>Cantidad</th><th class="num">Importe</th><th>Marcas citadas</th></tr></thead><tbody>{mats}</tbody></table></div>' if mats else '<p class="note">El proyecto no detalla productos concretos.</p>'}</div>
 <div class="obk"><h3><span class="obn">3</span>¿Puede presentarse tu empresa?</h3>
  <p class="note"><b>{cls_h}.</b></p>{f'<div class="clss">{cls}</div>' if cls else ''}
  <div class="rts">{routes}</div>
  <dl>{rows(c.get("solvency") or [], docs_url, pdf)}</dl>
  <p class="insight"><b>Subcontratación.</b> {e(c.get("subcontracting") or "El pliego no lo indica.")}</p></div>
 <div class="obk"><h3><span class="obn">4</span>Tipo de obra, sostenibilidad y fondos</h3>
  <div class="tcs"><span class="tc">{e(KIND_LABEL.get(k.get("main"), k.get("main") or ""))}</span>{ktags}</div>
  <p class="insight"><b>Fondos: {e(fu.get("source") or "No consta")}.</b> {e(fu.get("text") or "")} {cit(fu.get("cite"))}</p>
  <dl>{rows(k.get("green") or [], docs_url, pdf)}</dl>{f'<p class="note">{e(k.get("text"))}</p>' if k.get("text") else ''}</div>
 <div class="obk"><h3><span class="obn">5</span>Tecnología dentro de la obra <span class="lt {lv}">Interés TI {sc}/100</span></h3>
  {f'<div class="tw"><table class="files"><tbody>{tech}</tbody></table></div>' if tech else ''}<p class="note">{e(t.get("text") or "")}</p></div>
</div></section>"""


def faq_section(fq, docs_url, pdf=False):
    """Preguntas frecuentes de la licitación, written by the AI from the pliegos (fichas made with FICHA_TI)."""
    if not fq:
        return ""
    items = "".join(f'<details class="fq"{" open" if pdf else ""}><summary>{e(x.get("q") or "")}</summary><p>{e(x.get("a") or "")} {cites(x.get("cite"), docs_url, pdf) if x.get("cite") else ""}</p></details>'
                    for x in fq if isinstance(x, dict) and x.get("q"))
    return f'<section id="preguntas-frecuentes"><h2>Preguntas frecuentes</h2><div class="fqs">{items}</div></section>'


DOCS_NOTE_ES = "Copia de los documentos publicados en la Plataforma de Contratación del Sector Público. La versión válida es siempre la de la Plataforma."
DOCS_NOTE_IT = "Documentos leídos: el anuncio oficial en ANAC (y en TED si se publicó allí) y los documentos públicos de la plataforma de contratación de la licitación. La versión válida es siempre la oficial."
ONLY_NOTICE = ('<p class="note"><b>Ficha hecha con el anuncio oficial.</b> No hemos podido descargar los pliegos desde la plataforma de esta licitación (muchas piden registrarse), '
               'así que esta ficha resume el anuncio. Lee el disciplinare y el capitolato en la plataforma antes de presentarte.</p>')


def body(f, idx, pdf=False, local=None, logo=True, pdf_url=None, today=None):
    """Design B («historia visual»): hero with the key figures, calendar, the 100 points as a bar, lots as tiles; detail below."""
    docs_url = {}
    by_file = {d.get("file"): d for d in idx["docs"]}
    for k, d in f["docs"].items():
        docs_url[k] = by_file.get(d.get("file"), {}).get("uri", "")
    pub, dl = date.fromisoformat(f["published"]), date.fromisoformat(f["deadline"])
    today = today or (date.fromisoformat(f["reviewed"]) if pdf else date.today())
    days = max((dl - today).days, 0)
    v = f["verdict"]
    secs = {s["key"]: s for s in f["sections"]}
    lots = secs["lots"]
    tot_fee, tot_w = sum(x["fee"] for x in lots["lots"]), sum(x.get("works") or 0 for x in lots["lots"])
    n_lots = len(lots["lots"])
    has_w = all(x.get("works") for x in lots["lots"])
    max_w = max(((x.get("works") if has_w else x["fee"]) or 1) for x in lots["lots"])
    max_lots = f.get("max_lots_per_bidder") or n_lots
    win = secs["win"]
    total_pts = sum(c["pts"] for c in win["criteria"]) or 100
    risk = secs["risk"]
    risk_html = "".join(f'<div class="rg"><h3>{e(g["h"])}</h3><dl>{rows(g["items"], docs_url, pdf)}</dl></div>' for g in risk["groups"])
    err = secs.get("errors") or {"h": "Incoherencias en los pliegos", "items": [], "advice": ""}
    judge_pts = sum(c["pts"] for c in win["criteria"] if "juicio" in (c.get("kind") or "").lower())
    auto_pts = total_pts - judge_pts
    NW = {1: "Un", 2: "Dos", 3: "Tres", 4: "Cuatro", 5: "Cinco", 6: "Seis", 7: "Siete", 8: "Ocho", 9: "Nueve", 10: "Diez"}
    nw = lambda n: NW.get(n, str(n))  # noqa: E731
    if n_lots == 1:
        lots_h, lots_sub = "Un solo lote", f"Importe sin IVA: {eur(tot_fee)}."
    else:
        lots_h = f"{nw(n_lots)} lotes" + ("" if max_lots >= n_lots else f", elige {nw(max_lots).lower()}")
        lots_sub = f"Importe sin IVA de cada lote. Total: {eur(tot_fee)}" + (f" y {f'{tot_w / 1e6:.2f}'.replace('.', ',')} M€ de obra." if has_w else ".")
    pts_sub = f.get("points_sub") or ("Sin memoria técnica ni juicio de valor: cada punto sale de una fórmula." if not judge_pts
                                      else f"{auto_pts:g} puntos salen de una fórmula y {judge_pts:g} dependen de la valoración técnica (juicio de valor).")
    crumbs = f.get("crumbs") or ("Licitaciones › España" + "".join(" › " + e(x) for x in [(f.get("tags") or {}).get("level")] if x))
    third = (f'<b>{max_lots} de {n_lots}</b><span>lotes como máximo<br>por empresa</span>' if n_lots > 1 and max_lots < n_lots
             else f'<b>{n_lots}</b><span>lotes<br>puedes ir a todos</span>' if n_lots > 1
             else f'<b>{auto_pts:g} de {total_pts:g}</b><span>puntos con<br>fórmula</span>')
    ab = {k: d.get("label", k) for k, d in f["docs"].items()}
    n_pages = sum(d.get("pages") or 0 for d in f["docs"].values())
    files = "".join(
        f'<tr><td>{e(x["name"])}</td><td>{e(x.get("type") or "")}{" · " + str(x["pages"]) + " págs." if x.get("pages") else ""}</td><td class="num">{(x.get("bytes") or 0) / 1e3:,.0f} KB</td>'
        + ("" if pdf else f'<td><a class="dl" href="{e(local(x) if local else by_file.get(x["file"], {}).get("uri", f["official_url"]))}" target="_blank" rel="noopener">Descargar</a></td>') + "</tr>"
        for x in f["files"] if not ((x.get("type") or "").upper() == "HTML" and (x.get("bytes") or 0) < 5000))  # PLACSP placeholder pages, not documents
    MS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
    short = lambda d: f"{d.day} {MS[d.month - 1]}"  # noqa: E731
    # calendar: published -> last day for questions -> answers due -> deadline, with today's marker
    span = max((dl - pub).days, 1)
    pos = lambda d: min(max((d - pub).days / span * 100, 0), 100)  # noqa: E731
    qd = date.fromisoformat(f["questions_until"]) if f.get("questions_until") else None
    ev = [(pub, "Publicada", "first")]
    if qd:
        ev += [(qd, "Último día para preguntar", "q"), (dl - __import__("datetime").timedelta(days=6), "Respuestas a las preguntas", "")]
    ev += [(dl, "Cierre de ofertas · " + f["deadline_time"] + " h", "end")]
    marks = "".join(f'<div class="ev {c}{" past" if d < today else ""}" style="left:{pos(d):.1f}%"><i></i><b>{"Hoy, " if d == today else ""}{short(d)}</b><span>{e(t)}</span></div>' for d, t, c in ev)
    now = "" if today > dl else f'<div class="now" style="left:{pos(today):.1f}%" title="Hoy"></div>'
    cal = (f'<section class="cal"><div class="in"><h2 class="lbl">Calendario</h2><div class="track"><div class="done" style="width:{pos(today):.1f}%"></div>{now}{marks}</div>'
           f'<ol class="evl">' + "".join(f'<li class="{c}{" past" if d < today else ""}"><b>{"Hoy, " if d == today else ""}{short(d)}</b> {e(t)}</li>' for d, t, c in ev) + "</ol></div></section>")
    stack = "".join(f'<div style="width:{c["pts"] / total_pts * 100:.2f}%;background:{COLORS[i % 6]}">{c["pts"]}</div>' for i, c in enumerate(win["criteria"]))
    legend = "".join(f'<div style="border-color:{COLORS[i % 6]}"><b>{e(c["name"])} · {c["pts"]}</b><span>{e(c["how"])}</span></div>' for i, c in enumerate(win["criteria"]))
    def meta(x):
        bits = ([f'{num(x["works"])} € de obra'] if x.get("works") else []) + ([f'{x["months"]} meses'] if x.get("months") else [])
        return f'<div class="m">{ic("crane", 14) if x.get("works") else ""} {" · ".join(bits)}</div>' if bits else ""
    tiles = "".join(f'<div class="lot"><div class="lk">LOTE {e(str(x["n"]))}</div><b>{num(x["fee"])} €</b><div class="c">{e(x.get("centres") or x.get("label") or "")}</div>'
                    f'<div class="h"><i style="width:{((x.get("works") if has_w else x["fee"]) or 0) / max_w * 100:.0f}%"></i></div>{meta(x)}</div>' for x in lots["lots"])
    lvl = {"alta": "hi", "media": "mid", "baja": "lo"}
    first_err = err["items"][0] if err.get("items") else None
    btns = "" if pdf else ('<div class="cta-row"><a class="btn" href="#diagnostico">¿Te presentas? Diagnóstico gratis</a><a class="btn g" href="#pregunta">Pregunta al asistente</a>'
                           + (f'<a class="btn g" href="{e(pdf_url)}" download>Descargar ficha PDF</a>' if pdf_url else "") + "</div>")
    headline = f.get("headline") or f["title"]
    hl = e(headline)
    if f.get("headline_em") and f["headline_em"] in headline:
        hl = e(headline).replace(e(f["headline_em"]), f'<em>{e(f["headline_em"])}</em>', 1)
    return f"""
<header class="hero"><div class="in hg"><div class="l">
 {'<img class="logo" src="' + LOGO + '" alt="Ullswater Investments">' if logo else ''}
 <p class="crumbs">{crumbs}</p>
 <span class="kick">{ic("target", 14)} Oportunidad {e(v['opportunity'])} · Dificultad {e(v['difficulty'])}</span>
 <h1>{hl}</h1>
 <p class="lede">{e(f.get('lede') or f['summary'][0])}</p>
 <p class="buyer">{e(f['buyer'])} · Expte. {e(f['ref'])}</p>
 {btns}
</div><div class="r">
 <div class="big gold">{f'<b>Cerrada</b><span>plazo terminado<br>{short(dl)} · {e(f["deadline_time"])} h</span>' if dl < today and not pdf else f'<b>{days} {"día" if days == 1 else "días"}</b><span>para presentar<br>{short(dl)} · {e(f["deadline_time"])} h</span>'}</div>
 <div class="big"><b>{num(tot_fee)} €</b><span>sin IVA<br>{"lote único" if n_lots == 1 else f"en {n_lots} lotes"}</span></div>
 <div class="big last">{third}</div>
</div></div></header>
<section class="diag" id="diagnostico"><div class="in dg">
 <div class="dl1"><span class="dtag">Gratis · 5 minutos · sin compromiso</span>
  <h2>¿Te presentas? <span>Descubre si tu empresa puede ganar esta licitación.</span></h2>
  <ul class="dpts"><li><b>¿Cumples la solvencia?</b> Comparamos tus cifras con lo que exige el pliego.</li><li><b>¿Qué puntuación puedes sacar?</b> Criterio a criterio, sobre los {total_pts} puntos.</li><li><b>¿Qué precio te deja opciones?</b> Y dónde está el riesgo de baja anormal.</li></ul></div>
 <div class="dr1"><a class="dbtn" href="https://www.ullswaterinvestments.com/es/contacto/" target="_blank" rel="noopener">Pedir diagnóstico gratuito</a>
  <p>Resultado al momento y en PDF. Si quieres, después un consultor de Ullswater te ayuda a preparar la oferta.</p>
  <p class="durl">ullswaterinvestments.com · diagnóstico gratuito de licitaciones</p></div>
</div></section>
{ti_section(f.get("ti"), docs_url, pdf)}
{obras_section(f.get("obras"), docs_url, pdf)}
<!--ASK-->
{cal}
<main class="in">
 <section class="sec0"><h2>Así se ganan los {total_pts} puntos</h2><p class="sub">{e(pts_sub)} {cites(win['cite'], docs_url, pdf)}</p>
  <div class="stack">{stack}</div><div class="leg">{legend}</div>
  <p class="insight"><b>Dónde se decide.</b> {e(win.get('insight') or '')}</p></section>
 <section class="sec0"><h2>{lots_h}</h2><p class="sub">{e(f.get("lots_sub") or lots_sub)}</p>
  <div class="lots" style="grid-template-columns:repeat({min(max(n_lots, 1), 5)},minmax(0,1fr))">{tiles}</div><p class="note">{e(lots.get('note') or '')} {cites(lots.get('cite'), docs_url, pdf)}</p></section>
 {f'<div class="alert">{ic("alert", 26, "#e46a4f")}<div><b>Hemos encontrado {len(err["items"])} incoherencias en los pliegos.</b> {e(first_err[0])}: {e(first_err[1])} <a href="#incoherencias">Ver todas</a></div></div>' if first_err else ''}
 <section class="verd"><h2>Nuestra lectura</h2><div class="lights"><span class="lt {lvl[v['opportunity']]}">Oportunidad {e(v['opportunity'])}</span><span class="lt {lvl[v['difficulty']]}">Dificultad {e(v['difficulty'])}</span></div><p>{e(v['text'])}</p></section>
 <section><h2>{e(secs['what']['h'])}</h2><dl>{rows(secs['what']['items'], docs_url, pdf)}</dl></section>
 <section><h2>{e(secs['can']['h'])}</h2><dl>{rows(secs['can']['items'], docs_url, pdf)}</dl></section>
 <section><h2>{e(secs['money']['h'])}</h2><dl>{rows(secs['money']['items'], docs_url, pdf)}</dl></section>
 <section><h2>La letra pequeña de la puntuación</h2><dl>{rows(win['items'], docs_url, pdf)}</dl></section>
 <section><h2>{e(secs['when']['h'])}</h2><dl>{rows(secs['when']['items'], docs_url, pdf)}</dl></section>
 <section><h2>{e(risk['h'])}</h2><div class="rgs">{risk_html}</div></section>
 {f'<section class="errs" id="incoherencias"><h2>{e(err["h"])}</h2><dl>{rows(err["items"], docs_url, pdf)}</dl><p class="note">{e(err.get("advice") or "")}</p></section>' if err.get("items") else ''}
 <section><h2>Documentos oficiales</h2><p class="note">{DOCS_NOTE_IT if f.get("country") == "it" else DOCS_NOTE_ES}</p>
  <div class="tw"><table class="files"><thead><tr><th>Documento</th><th>Formato</th><th class="num">Tamaño</th>{'' if pdf else '<th></th>'}</tr></thead><tbody>{files}</tbody></table></div>
  <p class="note">Anuncio, pliegos y rectificaciones en la <a href="{e(f['official_url'])}" target="_blank" rel="noopener">ficha oficial de la licitación</a>{f' y en la <a href="{e(f["platform_url"])}" target="_blank" rel="noopener">plataforma de contratación</a>' if f.get("platform_url") else ""}.</p>{ONLY_NOTICE if f.get("only_notice") else ""}</section>
 {faq_section(f.get("faq"), docs_url, pdf)}
 <!--ASK2-->
</main>
<section class="diag fin" id="diagnostico-fin"><div class="in dg">
 <div class="dl1"><span class="dtag">Gratis · 5 minutos · sin compromiso</span>
  <h2>¿Te presentas? <span>Descubre si tu empresa puede ganar esta licitación.</span></h2>
  <ul class="dpts"><li><b>¿Cumples la solvencia?</b> Comparamos tus cifras con lo que exige el pliego.</li><li><b>¿Qué puntuación puedes sacar?</b> Criterio a criterio, sobre los {total_pts} puntos.</li><li><b>¿Qué precio te deja opciones?</b> Y dónde está el riesgo de baja anormal.</li></ul></div>
 <div class="dr1"><a class="dbtn" href="https://www.ullswaterinvestments.com/es/contacto/" target="_blank" rel="noopener">Pedir diagnóstico gratuito</a>
  <p>Resultado al momento y en PDF. Si quieres, después un consultor de Ullswater te ayuda a preparar la oferta.</p>
  <p class="durl">ullswaterinvestments.com · diagnóstico gratuito de licitaciones</p></div>
</div></section>
<main class="in">
 <p class="disc">Resumen elaborado con IA a partir de los {len(f['docs'])} documentos principales del expediente{f" ({n_pages} páginas)" if n_pages else ""}. {(" De los documentos largos se han leído las páginas con datos para la ficha (" + e("; ".join(f"{k}: {v}" for k, v in f["pages_selected"].items())) + "); el resto son planos, portadas y mediciones de detalle.") if f.get("pages_selected") else ""} Revisado el {fd(f['reviewed'])}. Prevalecen siempre los pliegos y el anuncio oficial. Cada dato indica el documento y la página de donde sale: {e("; ".join(f"{k} = {v}" for k, v in ab.items()))}.</p>
</main>"""


CSS = """
.ob{background:var(--soft);border-bottom:1px solid var(--line)}.ob .in{padding-top:26px;padding-bottom:22px}.ob h3{font-size:17px;margin:0 0 8px;display:flex;align-items:center;gap:10px;flex-wrap:wrap}
.obk{background:var(--bg);border:1px solid var(--line);border-radius:14px;padding:16px 18px;margin-top:14px}.obn{display:inline-flex;width:26px;height:26px;border-radius:50%;background:var(--navy);color:#fff;font-size:14px;align-items:center;justify-content:center;flex:none}
.tbs{display:grid;gap:8px}.tb{display:grid;grid-template-columns:minmax(0,1.3fr) minmax(0,1fr);gap:14px;align-items:center;border-top:1px solid var(--line);padding-top:8px}.tb:first-child{border-top:0}
.tbl b{font-size:14.5px}.tbt{display:block;font-size:13px;color:var(--muted)}.tbv{display:flex;align-items:center;gap:10px}.tbbar{flex:1;height:10px;background:var(--chip);border-radius:9px;overflow:hidden}.tbbar i{display:block;height:100%;background:var(--gold)}
.tbv .num{font-weight:700;font-size:13.5px;min-width:120px}
.clss{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin:8px 0}.cls{border:1px solid var(--gold);border-radius:10px;padding:10px 12px}.cls b{display:block;font-size:18px;color:var(--navy)}.cls span{font-size:13px;color:var(--muted)}
.rts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:10px;margin:10px 0}.rt{border-radius:10px;padding:10px 12px;border-top:4px solid var(--line);background:var(--soft)}.rt.hi{border-top-color:var(--hi)}.rt.mid{border-top-color:var(--mid)}.rt.lo{border-top-color:var(--lo)}
.rt b{font-size:15px;margin-right:6px}.rt p{margin:6px 0 0;font-size:13.5px}.tc.lt2{background:var(--chip);color:var(--ink)}
@media (max-width:760px){.tb{grid-template-columns:minmax(0,1fr)}.rts{grid-template-columns:minmax(0,1fr)}}
.fqs{display:grid;gap:8px}.fq{border:1px solid var(--line);border-radius:10px;padding:10px 14px;background:#fff}.fq summary{font-weight:600;cursor:pointer}.fq p{margin:8px 0 0}
.ti{background:var(--soft);border-bottom:1px solid var(--line)}.ti .in{padding-top:26px;padding-bottom:22px}
.ti-h{display:flex;flex-wrap:wrap;align-items:center;gap:12px}.ti-h h2{margin:0;font-size:22px}.ti-why{margin:8px 0 10px}
.tcs,.brs{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 12px}.tc{background:var(--navy);color:#fff;border-radius:999px;padding:3px 10px;font-size:13px}
.br{background:var(--chip);border:1px solid var(--line);border-radius:6px;padding:2px 8px;font-size:13px}.br.n{border-color:var(--gold);font-weight:600}
.ti-g{display:grid;grid-template-columns:1fr 1fr;gap:24px}.ti-g2{display:grid;grid-template-columns:1fr 1fr;gap:16px}.ti h3{font-size:16px;margin:14px 0 6px}
.est{background:var(--mid-bg);color:var(--mid);border-radius:4px;padding:1px 6px;font-size:12px;font-weight:600}
@media (max-width:760px){.ti-g,.ti-g2{grid-template-columns:1fr}}
:root{--navy:#233567;--navy2:#1a2850;--gold:#c9a646;--ink:#1f2937;--muted:#5b6475;--line:#e3e6ec;--bg:#ffffff;--soft:#f4f6f9;--chip:#eef1f7;
 --hi:#1f7a4d;--hi-bg:#e4f4ea;--mid:#9a6a00;--mid-bg:#fbf1d9;--lo:#b42318;--lo-bg:#fde8e6;--sans:Inter,system-ui,-apple-system,"Segoe UI",sans-serif}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--ink:#e7eaf0;--muted:#a3abba;--line:#2c3446;--bg:#12161f;--soft:#1a2030;--chip:#232b3d;
 --hi:#6fd39d;--hi-bg:#143324;--mid:#e9c15a;--mid-bg:#3a2e10;--lo:#ff8f85;--lo-bg:#3d1714;color-scheme:dark}}
:root[data-theme="dark"]{--ink:#e7eaf0;--muted:#a3abba;--line:#2c3446;--bg:#12161f;--soft:#1a2030;--chip:#232b3d;
 --hi:#6fd39d;--hi-bg:#143324;--mid:#e9c15a;--mid-bg:#3a2e10;--lo:#ff8f85;--lo-bg:#3d1714;color-scheme:dark}
body{background:var(--bg);color:var(--ink);font:15px/1.55 var(--sans);margin:0}
.in{max-width:1040px;margin:0 auto;padding-left:max(16px,env(safe-area-inset-left,0px));padding-right:max(16px,env(safe-area-inset-right,0px))}
.hero{background:var(--navy);color:#fff;margin-top:calc(-1*env(safe-area-inset-top,0px));padding-top:calc(env(safe-area-inset-top,0px) + 28px);padding-bottom:30px}
.logo{height:30px;width:auto;display:block;margin-bottom:14px}.crumbs{font-size:13px;color:#c8cfe0;margin:0 0 14px}.kicker{color:var(--gold);font-size:12px;font-weight:700;letter-spacing:.08em;text-transform:uppercase;margin:0 0 6px}
h1{font-size:clamp(22px,3.2vw,32px);line-height:1.2;margin:0 0 10px;text-wrap:balance;font-weight:800;max-width:34ch}
.buyer{margin:0 0 16px;color:#dfe4ef}
.tags{list-style:none;margin:0;padding:0;display:flex;flex-wrap:wrap;gap:6px}.tags li{border:1px solid rgba(255,255,255,.3);background:rgba(255,255,255,.07);border-radius:999px;padding:3px 11px;font-size:13px}
.key{background:var(--soft);border-bottom:1px solid var(--line)}.grid{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:12px;padding-block:16px}
.k{background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:12px 14px;display:flex;flex-direction:column;gap:2px;min-width:0}
.k small{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.05em}.k b{font-size:22px;font-variant-numeric:tabular-nums}.k span{color:var(--muted);font-size:13px}
.k.due{border-color:var(--gold)}.lights{display:flex;flex-direction:column;gap:6px;margin-top:4px}
.lt{border-radius:6px;padding:3px 8px;font-size:13px;font-weight:600}.lt::before{content:"●  "}
.lt.hi{background:var(--hi-bg);color:var(--hi)}.lt.mid{background:var(--mid-bg);color:var(--mid)}.lt.lo{background:var(--lo-bg);color:var(--lo)}
main section{padding-block:20px;border-bottom:1px solid var(--line)}h2{font-size:20px;margin:0 0 12px;color:var(--ink);text-wrap:balance}
.h2n{font-size:13px;font-weight:600;color:var(--muted);margin-left:8px}
.sum ol{margin:0;padding-left:20px;display:grid;gap:6px;max-width:75ch}.verdict,.insight{background:var(--soft);border-left:3px solid var(--gold);padding:10px 14px;margin:14px 0 0;max-width:80ch}
dl{margin:0;display:grid}.row{display:grid;grid-template-columns:220px minmax(0,1fr);gap:16px;padding:9px 0;border-top:1px solid var(--line)}.row:first-child{border-top:0}
dt{font-weight:700}dd{margin:0;max-width:75ch}
.cite{display:inline-block;font-size:11.5px;font-weight:600;color:var(--navy);background:var(--chip);border-radius:4px;padding:0 6px;margin-left:4px;text-decoration:none;white-space:nowrap}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]) .cite{color:#c9d3f0}}:root[data-theme="dark"] .cite{color:#c9d3f0}
a.cite:hover,a.cite:focus-visible{outline:2px solid var(--gold)}
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%;font-size:14px}th{text-align:left;font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--muted);border-bottom:2px solid var(--line);padding:6px 8px}
td{padding:8px;border-bottom:1px solid var(--line);vertical-align:top}td.n{font-weight:800;color:var(--gold)}.num{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}tfoot td{font-weight:700}
.note{color:var(--muted);font-size:14px;max-width:80ch}
.crits{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.crit p{margin:6px 0 0;font-size:14px;color:var(--muted)}
.ch{display:flex;justify-content:space-between;gap:8px}.pts{font-weight:800;color:var(--navy);font-variant-numeric:tabular-nums}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]) .pts{color:var(--gold)}}:root[data-theme="dark"] .pts{color:var(--gold)}
.bar{height:8px;background:var(--chip);border-radius:4px;margin-top:6px;overflow:hidden}.bar i{display:block;height:100%;background:var(--gold)}
.rgs{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:20px}.rg h3{font-size:15px;margin:0 0 4px;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}.rg .row{grid-template-columns:150px minmax(0,1fr)}
.errs dt{color:var(--lo)}
.dl{display:inline-block;background:var(--navy);color:#fff;text-decoration:none;border-radius:6px;padding:4px 12px;font-size:13px;font-weight:600}
.cta{border-bottom:0}.cta p{max-width:70ch}.btn{display:inline-block;background:var(--gold);color:#1a2850;font-weight:700;text-decoration:none;border-radius:8px;padding:10px 18px}
.btn:focus-visible,.dl:focus-visible{outline:2px solid var(--ink);outline-offset:2px}
.disc{font-size:12.5px;color:var(--muted);padding-block:18px 40px;max-width:90ch}
@media (max-width:760px){.grid{grid-template-columns:repeat(2,minmax(0,1fr))}.row,.rg .row{grid-template-columns:minmax(0,1fr);gap:2px}.crits,.rgs{grid-template-columns:minmax(0,1fr)}}
/* design B */
.hero{background:linear-gradient(90deg,#0b1f3a 50%,#1a2b5a 50%);padding:0;color:#fff}.hg{display:grid;grid-template-columns:minmax(0,1.35fr) minmax(0,1fr)}
.hero .l{background:#0b1f3a;padding:36px 36px 40px 0}.hero .r{background:none;padding:32px 0 32px 34px;display:grid;gap:14px;align-content:center}
.kick{display:inline-flex;gap:8px;align-items:center;background:#c9a227;color:#0b1f3a;font-weight:900;font-size:12px;letter-spacing:.1em;text-transform:uppercase;padding:6px 12px;border-radius:6px}
.hero h1{font-size:clamp(30px,4.4vw,46px);line-height:1.04;font-weight:900;letter-spacing:-.025em;margin:16px 0 14px;max-width:none}.hero h1 em{font-style:normal;color:#e9c75a}
.lede{color:#d3d9e8;font-size:16.5px;line-height:1.55;margin:0 0 10px;max-width:60ch}.hero .buyer{color:#9aa6c2;font-size:13.5px;margin:0}
.cta-row{display:flex;gap:12px;margin-top:24px;flex-wrap:wrap}.btn.g{background:transparent;color:#fff;border:1.5px solid rgba(255,255,255,.4)}
.big{display:flex;align-items:baseline;gap:12px;border-bottom:1px solid rgba(255,255,255,.13);padding-bottom:14px}.big.last{border:0;padding:0}
.big b{font-size:clamp(34px,4.6vw,52px);font-weight:900;letter-spacing:-.03em;line-height:1;white-space:nowrap}.big span{color:#c8cfe0;font-size:13.5px;line-height:1.3}.big.gold b{color:#e9c75a}
.cal{background:var(--bg);border-bottom:1px solid var(--line)}.cal .in{padding-top:22px;padding-bottom:22px}
.lbl{font-size:12px;letter-spacing:.12em;text-transform:uppercase;color:var(--muted);margin:0 0 16px}
.track{position:relative;height:6px;background:var(--line);border-radius:9px;margin:0 10px 62px}.track .done{position:absolute;left:0;top:0;bottom:0;background:#23356b;border-radius:9px}
.ev{position:absolute;top:-7px;margin-left:-75px;text-align:center;width:150px}.ev i{display:block;width:20px;height:20px;border-radius:50%;background:var(--bg);border:4px solid #23356b;margin:0 auto 8px;box-sizing:border-box}
.ev b{display:block;font-size:14px}.ev span{display:block;font-size:12px;color:var(--muted);line-height:1.3}.ev.end i{background:#c9a227;border-color:#c9a227}.ev.q i{border-color:#e46a4f}.ev.past i{background:#23356b}
.ev.first{margin-left:-10px;text-align:left}.ev.first i{margin-left:0}.ev.end{margin-left:-140px;text-align:right}.ev.end i{margin-right:0}
.now{position:absolute;top:-6px;width:18px;height:18px;margin-left:-9px;border-radius:50%;background:#e46a4f;box-shadow:0 0 0 6px rgba(228,106,79,.22);z-index:2}
.evl{display:none}
main section.sec0{border-bottom:0;padding-top:34px}.sec0 h2{font-size:clamp(24px,3vw,30px);font-weight:900;letter-spacing:-.02em;margin:0 0 6px}.sub{color:var(--muted);margin:0 0 20px}
.stack{display:flex;height:60px;border-radius:14px;overflow:hidden;box-shadow:0 8px 24px rgba(15,26,51,.10)}.stack div{display:flex;align-items:center;justify-content:center;color:#fff;font-weight:900;font-size:21px;min-width:0}
.leg{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:14px;margin-top:14px}.leg div{background:var(--soft);border-radius:12px;padding:14px;border-top:5px solid}.leg b{display:block;font-size:14.5px;margin-bottom:4px}.leg span{font-size:13.5px;color:var(--muted);line-height:1.45}
.lots{display:grid;grid-template-columns:repeat(5,minmax(0,1fr));gap:12px}.lot{background:var(--bg);border-radius:14px;padding:16px;border:1px solid var(--line);box-shadow:0 2px 8px rgba(15,26,51,.04)}
.lot .lk{font-size:12px;font-weight:800;color:#9a7a12;letter-spacing:.1em}.lot b{display:block;font-size:22px;font-weight:900;margin:4px 0 6px;white-space:nowrap}.lot .c{font-size:13px;color:var(--muted);line-height:1.4;min-height:54px}
.lot .h{height:6px;background:var(--chip);border-radius:9px;margin-top:10px}.lot .h i{display:block;height:100%;background:#4f7cff;border-radius:9px}.lot .m{margin-top:8px;font-size:12px;color:var(--muted);display:flex;gap:6px;align-items:center}
.alert{margin:30px 0 8px;background:#fff4f1;border:1px solid #f6cfc5;border-radius:16px;padding:18px 20px;display:flex;gap:14px;align-items:flex-start;color:#8f2f1c}.alert b{color:#0f1a33}.alert svg{flex:none}.alert a{color:#8f2f1c;font-weight:700}
.verd .lights{flex-direction:row;flex-wrap:wrap;margin:0 0 10px}.verd p{max-width:80ch;margin:0}
@media (max-width:820px){.hero{background:#0b1f3a}.hg{grid-template-columns:minmax(0,1fr)}.hero .l{padding:26px 0 28px}.hero .r{margin:0 -16px;padding:22px 16px}
.leg{grid-template-columns:repeat(2,minmax(0,1fr))}.lots{grid-template-columns:repeat(2,minmax(0,1fr))}.stack div{font-size:16px}
.track{display:none}.evl{display:grid;list-style:none;margin:0;padding:0 0 0 18px;border-left:3px solid var(--line);gap:10px}.evl li{position:relative;font-size:14px}.evl li::before{content:"";position:absolute;left:-26px;top:4px;width:13px;height:13px;border-radius:50%;background:var(--bg);border:3px solid #23356b}
.evl li.past::before{background:#23356b}.evl li.end::before{background:#c9a227;border-color:#c9a227}.evl li.q::before{border-color:#e46a4f}}
/* free diagnosis, right under the hero */
.diag{background:linear-gradient(120deg,#e9c75a 0%,#c9a227 55%,#b8901c 100%);color:#0b1f3a;border-bottom:0}
.dg{display:grid;grid-template-columns:minmax(0,1.5fr) minmax(0,1fr);gap:32px;align-items:center;padding-top:34px;padding-bottom:34px}
.dtag{display:inline-block;background:#0b1f3a;color:#e9c75a;font-weight:800;font-size:12px;letter-spacing:.1em;text-transform:uppercase;padding:6px 12px;border-radius:999px}
.diag h2{font-size:clamp(28px,3.6vw,40px);line-height:1.08;font-weight:900;letter-spacing:-.025em;margin:14px 0 16px;color:#0b1f3a}.diag h2 span{display:block;font-size:.62em;font-weight:800;letter-spacing:-.01em;margin-top:6px}
.dpts{list-style:none;margin:0;padding:0;display:grid;gap:8px}.dpts li{position:relative;padding-left:30px;font-size:15.5px;line-height:1.45}
.dpts li::before{content:"✓";position:absolute;left:0;top:0;width:21px;height:21px;border-radius:50%;background:#0b1f3a;color:#e9c75a;font-weight:900;font-size:13px;display:flex;align-items:center;justify-content:center}
.dr1{background:#0b1f3a;border-radius:18px;padding:26px;box-shadow:0 18px 40px rgba(11,31,58,.35);color:#d3d9e8}
.dbtn{display:block;text-align:center;background:#e9c75a;color:#0b1f3a;font-weight:900;font-size:19px;text-decoration:none;border-radius:12px;padding:18px 16px;box-shadow:0 6px 0 #8a6b10;transition:transform .1s}
.dbtn:hover{transform:translateY(-2px)}.dbtn:focus-visible{outline:3px solid #fff;outline-offset:3px}
.dr1 p{margin:14px 0 0;font-size:14px;line-height:1.5}.dr1 .durl{display:none}
@media (max-width:820px){.dg{grid-template-columns:minmax(0,1fr);gap:20px;padding-top:26px;padding-bottom:26px}.dr1{padding:20px}}
"""

PDF_CSS = """
.ob .in{padding:10px 0}.obk{break-inside:avoid;padding:10px 12px;margin-top:8px}.ob h3{font-size:11pt}.tb{grid-template-columns:1.4fr 1fr}.rts{grid-template-columns:repeat(3,1fr)}.tbv .num{min-width:0;font-size:8.5pt}
.diag{break-inside:avoid;border-radius:8px;margin-top:8px}.dg{padding:14px 16px;gap:14px}.diag h2{font-size:16pt;margin:8px 0}.dpts li{font-size:9pt}.dbtn{display:none}.dr1{padding:12px;box-shadow:none}.dr1 p{margin:0 0 6px;font-size:8.5pt}.dr1 .durl{display:block;color:#e9c75a;font-weight:700}
@page{size:A4;margin:16mm 15mm 16mm 15mm;@bottom-left{content:"Ullswater Investments · ficha de licitación · www.ullswaterinvestments.com";font:7.5pt Inter,sans-serif;color:#6b7280}
 @bottom-right{content:counter(page) " / " counter(pages);font:7.5pt Inter,sans-serif;color:#6b7280}}
body{font-size:9.6pt;line-height:1.45}.in{max-width:none;padding:0}.hero{margin:0;padding:14px 16px 16px;border-radius:6px}h1{font-size:17pt;max-width:none}
.key{background:none;border:0}.grid{grid-template-columns:repeat(4,1fr);padding:10px 0}.k b{font-size:14pt}
main section{padding:10px 0;break-inside:auto}h2{font-size:13pt;break-after:avoid}.row{grid-template-columns:42mm 1fr;padding:5px 0;break-inside:avoid}.rg .row{grid-template-columns:30mm 1fr}
.crits{grid-template-columns:1fr 1fr}.crit,.k,.rg h3{break-inside:avoid}.rgs{grid-template-columns:1fr}table{font-size:8.6pt}.cta .btn{display:none}.logo{height:30px;width:auto;display:block;margin-bottom:14px}.crumbs{display:none}
.hero{border-radius:8px;overflow:hidden;background:#0b1f3a}.hero .l{padding:16px 18px 18px}.hero .r{padding:16px 18px}.hero h1{font-size:22pt}.lede{font-size:10pt}.big b{font-size:20pt}.big span{font-size:8pt}.kick{font-size:7pt;display:inline-block}
.cal .in{padding:12px 0 4px}.track{margin:0 8px 46px}.ev{width:110px;margin-left:-55px}.ev.end{margin-left:-100px}.ev b{font-size:8.5pt}.ev span{font-size:7.5pt}
main section.sec0{padding-top:12px}.sec0 h2{font-size:15pt}.stack{height:34px;box-shadow:none}.stack div{font-size:12pt}.leg div{padding:8px}.leg b{font-size:9pt}.leg span{font-size:8pt}
.lots{gap:6px}.lot{padding:8px;box-shadow:none}.lot b{font-size:12pt}.lot .c{font-size:7.5pt;min-height:0}.lot .m{font-size:7pt}.alert{padding:10px 12px;font-size:9pt}.sec0,.lots,.leg,.alert,.hero{break-inside:avoid}
"""


def scoped_css(scope=".fx"):
    """Site version of the CSS: light tokens only, every selector prefixed with the scope so it cannot clash with the site shell."""
    import re
    css = re.sub(r"@media \(prefers-color-scheme: dark\)\{(?:[^{}]*\{[^{}]*\})+\}", "", CSS)
    css = re.sub(r":root\[data-theme=\"dark\"\][^{]*\{[^{}]*\}", "", css)
    css = css.replace(":root{", scope + "{").replace("body{", scope + "{")

    def fix(m):
        sels = ",".join(x.strip() if x.strip().startswith(scope) else f"{scope} {x.strip()}" for x in m.group(1).split(","))
        return f"{sels}{{{m.group(2)}}}"
    return re.sub(r"([^{}@]+)\{([^{}]*)\}", fix, css)


def main(d):
    d = Path(d)
    f = json.loads((d / "ficha.json").read_text(encoding="utf-8"))
    idx = json.loads((d / "index.json").read_text(encoding="utf-8"))
    head = f'<title>{e(f.get("headline") or f["title"])}</title><meta name="claude:viewport-fit-sides" content="cover">'
    fonts = '<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Inter:wght@400;600;700;800&display=swap">'
    (d / "ficha.html").write_text(f"{head}{fonts}<style>{CSS}</style>{body(f, idx)}", encoding="utf-8")
    html = f'<!doctype html><html lang="es"><head><meta charset="utf-8"><style>{CSS}{PDF_CSS}</style></head><body>{body(f, idx, pdf=True)}</body></html>'
    from weasyprint import HTML
    HTML(string=html).write_pdf(d / "ficha.pdf")
    print("ok", d / "ficha.html", d / "ficha.pdf")


if __name__ == "__main__":
    main(sys.argv[1])
