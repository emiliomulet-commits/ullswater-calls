"""Automatic quality review of works fichas (the reviewer checklist of the DeepSeek pattern, done by the program).

python tools/ficha_review.py <folder with <id>/ficha.json> [out.json]
Prints one line per ficha and writes the full report (checks, warnings, score 0-10) to out.json.
Rules: tenders/patron/cinco_formas.md and guia_calidad.md (trades add up to the PEM, quantities with a number,
technology score by its weight in the PEM, traps red/green with citation, empty memoria limit when the pliego says nothing).
"""
import datetime
import json
import re
import sys
from pathlib import Path

TECH_BANDS = [(0, 0, 0, 10), (0, 0.01, 10, 20), (0.01, 0.05, 20, 35), (0.05, 0.20, 40, 60), (0.20, 0.6, 60, 80), (0.6, 9, 80, 100)]
FILLER = re.compile(r"\b(sin duda|cabe destacar|es importante señalar|en definitiva|de vital importancia|amplia experiencia)\b", re.I)


def num(x):
    try:
        return float(x)
    except (TypeError, ValueError):
        return None


def review(f, usage=None):
    ok, warn, bad = [], [], []
    o = f.get("obras") or {}
    pro = f.get("pro") or {}
    pem = num(o.get("pem"))
    # 1. verdict: for whom, where it is won, main risk
    v = (f.get("verdict") or {}).get("text", "")
    (ok if len(v) > 200 and re.search(r"\bpara\b", v, re.I) and re.search(r"gana|punt", v, re.I) else warn).append("veredicto: para quién, dónde se gana, riesgo")
    # 2. trades add up to the PEM, % = amount / PEM
    tr = o.get("trades") or []
    if tr and pem:
        s = sum(num(t.get("eur")) or 0 for t in tr)
        (ok if s <= pem * 1.01 else bad).append(f"partidas suman {s:,.0f} € de un PEM de {pem:,.0f} €")
        badpct = [t.get("label", "")[:40] for t in tr if num(t.get("eur")) and num(t.get("pct")) is not None and abs(num(t["pct"]) - 100 * num(t["eur"]) / pem) > 1.5]
        (bad if badpct else ok).append("porcentajes = importe / PEM" + (": " + "; ".join(badpct) if badpct else ""))
        nopct = [t.get("label", "")[:40] for t in tr if num(t.get("eur")) is None and num(t.get("pct"))]
        if nopct:
            bad.append("porcentaje sin importe: " + "; ".join(nopct))
        est = sum(1 for t in tr if t.get("estimate"))
        if est > len(tr) / 2:
            warn.append(f"{est} de {len(tr)} partidas son estimación (falta presupuesto por capítulos)")
    elif tr:
        warn.append("partidas sin PEM con el que comprobarlas")
    # 3. materials: quantity = number + unit, or empty
    mats = o.get("materials") or []
    unit_only = [m.get("label", "")[:40] for m in mats if (m.get("qty") or "").strip() and not re.search(r"\d", m["qty"])]
    (bad if unit_only else ok).append("cantidades con número" + (": " + "; ".join(unit_only) if unit_only else ""))
    # 4. technology score coherent with its weight in the PEM
    tech = o.get("tech") or {}
    sc = num(tech.get("score"))
    if sc is not None and pem:
        w = sum(num(i.get("eur")) or 0 for i in tech.get("items") or []) / pem
        if w == 0 and tech.get("items"):
            w = 0.005  # technology present but without amount: counted as under 1 % of the PEM
        band = next(((lo, hi) for a, b, lo, hi in TECH_BANDS if (w == 0 and a == b == 0) or (a < w <= b)), (0, 100))
        (ok if band[0] - 5 <= sc <= band[1] + 5 else bad).append(f"tecnología {sc:.0f} con peso {100 * w:.1f} % (esperado {band[0]}–{band[1]})")
        if any(re.search(r"fotovolt|climatiz", i.get("label", ""), re.I) and not re.search(r"monitor|control|gesti", i.get("label", ""), re.I) for i in tech.get("items") or []):
            bad.append("cuenta fotovoltaica o climatización como tecnología")
    # 5. traps: 7-10, at least 2 red and 1 green, each with citation
    traps = pro.get("traps") or []
    lv = [t.get("level") for t in traps]
    nocite = sum(1 for t in traps if not (t.get("cite") or "").strip())
    good = 7 <= len(traps) <= 10 and lv.count("rojo") >= 2 and lv.count("verde") >= 1 and not nocite
    (ok if good else warn).append(f"trampas {len(traps)} (rojas {lv.count('rojo')}, verdes {lv.count('verde')}, sin cita {nocite})")
    # 6. memoria limit: literal or empty
    for m in pro.get("memoria") or []:
        lim = (m.get("limit") or "").strip()
        if lim and not re.search(r"\d", lim):
            bad.append(f"límite de la memoria sin cifra: «{lim[:60]}»")
    # 7. exec: go, plan 6-7 milestones with real dates up to the deadline
    ex = pro.get("exec") or {}
    if ex.get("go") not in ("sí", "si", "depende", "no"):
        bad.append(f"informe ejecutivo sin «go» válido ({ex.get('go')!r})")
    plan = ex.get("plan") or []
    dl = f.get("deadline") or ""
    late = [p.get("when") for p in plan if dl and (p.get("when") or "") > dl]
    (ok if 5 <= len(plan) <= 8 and not late else warn).append(f"plan de {len(plan)} hitos" + (f", {len(late)} después del cierre" if late else ""))
    bc = ex.get("bid_cost") or {}
    if pem and num(bc.get("eur_max")) and num(bc["eur_max"]) < pem * 0.0012:
        warn.append(f"coste de ofertar bajo ({bc.get('eur_min')}–{bc.get('eur_max')} €) para {pem / 1e6:.1f} M€")
    # 8. envelopes, partners, faq
    env = pro.get("envelopes") or []
    (ok if env and all(e.get("docs") for e in env) else bad).append(f"sobres {len(env)} con documentos")
    (ok if (pro.get("partners") or f.get("partners")) else warn).append("socios")
    (ok if len(f.get("faq") or []) >= 5 else warn).append(f"preguntas frecuentes {len(f.get('faq') or [])}")
    # 9. citations and filler
    cited = [x for x in tr + mats if not (x.get("cite") or "").strip() and num(x.get("eur"))]
    if cited:
        warn.append(f"{len(cited)} cifras sin cita")
    txt = json.dumps(f, ensure_ascii=False)
    fill = FILLER.findall(txt)
    if fill:
        warn.append("frases de relleno: " + ", ".join(sorted(set(x.lower() for x in fill))))
    if f.get("not_read"):
        warn.append(f"no leído: {len(f['not_read'])} documento(s)")
    u = usage or {}
    if u.get("status") not in (None, "ok"):
        bad.append(f"estado {u.get('status')}: {'; '.join(map(str, u.get('problems') or []))[:200]}")
    score = max(0.0, 10 - 2.0 * len(bad) - 0.5 * len(warn))
    return {"ok": ok, "warn": warn, "bad": bad, "score": round(score, 1), "pass": not bad and score >= 7}


def main():
    root = Path(sys.argv[1])
    rep = {"date": datetime.date.today().isoformat(), "fichas": {}}
    for fp in sorted(root.glob("*/ficha.json")):
        try:
            f = json.loads(fp.read_text(encoding="utf-8"))
        except ValueError as e:
            rep["fichas"][fp.parent.name] = {"bad": [f"JSON roto: {e}"], "warn": [], "ok": [], "score": 0, "pass": False}
            continue
        up = fp.parent / "ai_usage.json"
        u = json.loads(up.read_text(encoding="utf-8")) if up.exists() else {}
        r = review(f, u)
        r.update(title=f.get("title", ""), calls=u.get("calls"), seconds=u.get("seconds"), cost_usd=u.get("cost_usd"), repaired=bool(u.get("json_repaired") or u.get("repaired")), corrected=bool(u.get("correction_round") or u.get("fix_round")))
        rep["fichas"][fp.parent.name] = r
        print(f"{fp.parent.name} {r['score']:>4} {'OK ' if r['pass'] else 'MAL'} {len(r['bad'])} fallos {len(r['warn'])} avisos · {r['title'][:60]}")
        for b in r["bad"]:
            print("   ✗", b)
    n = len(rep["fichas"])
    rep["passed"] = sum(r["pass"] for r in rep["fichas"].values())
    print(f"\n{rep['passed']} de {n} correctas")
    if len(sys.argv) > 2:
        Path(sys.argv[2]).write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
