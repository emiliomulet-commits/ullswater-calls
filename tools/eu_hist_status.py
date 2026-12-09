#!/usr/bin/env python3
"""EU history: how far the AI reading has gone and whether the workflow should relaunch itself.

  python tools/eu_hist_status.py <list.json> <readings dir> <run_hist.json> <relaunch number> <readings before this run>

Prints a summary and, as the last line, RELANZAR or PARAR with the reason. Relaunches only if tenders are still unread,
the real spend is under tope_usd, relanzados_max is not reached, and the last run read something (no endless loops).
"""
import json
import sys
from pathlib import Path

FACTOR = 1.7  # same as EU_COST_FACTOR in the workflow: readings before v2.5.1 kept only the list estimate


def main(list_path, out_dir, run_path, vuelta, before):
    todo = {e["n"] for e in json.load(open(list_path))}
    out = Path(out_dir)
    done, spent = set(), 0.0
    for p in out.glob("*.json"):
        r = json.load(open(p))
        u = r.get("uso", {})
        spent += u.get("usd", 0) if "factor_coste" in u else u.get("usd", 0) * FACTOR
        done.add(r.get("n", p.stem))
    errs = list((out / "_errores").glob("*.json")) if (out / "_errores").exists() else []
    spent += sum(json.load(open(p)).get("uso", {}).get("usd", 0) for p in errs)
    run = json.load(open(run_path))
    cap, top = float(run.get("tope_usd", 0)), int(run.get("relanzados_max", 0))
    pending = len(todo - done)
    print(f"Leídas {len(todo & done)} de {len(todo)} · pendientes {pending} · con error {len(errs)} · gasto real estimado {spent:.2f} $ de {cap} $")
    print(f"LEIDAS={len(done)}")
    if pending == 0:
        print("PARAR: histórico terminado")
    elif spent >= cap * 0.98:
        print("PARAR: tope de gasto alcanzado")
    elif vuelta >= top:
        print(f"PARAR: {vuelta} relanzamientos de {top} permitidos")
    elif vuelta > 0 and len(done) <= before:
        print("PARAR: la última ejecución no leyó nada nuevo")
    else:
        print(f"RELANZAR: vuelta {vuelta + 1}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), int(sys.argv[5]) if len(sys.argv) > 5 else -1)
