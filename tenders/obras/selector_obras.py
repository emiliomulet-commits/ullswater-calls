"""Works tender selector (no AI): spain.json -> obras.json with the free labels of the 5 ways, and the counts.

python tenders/obras/selector_obras.py spain.json obras.json [min_value]
The AI reading (tools/ficha_ai.py with FICHA_OBRAS=yes) confirms the labels and fills amounts, quantities and citations.
"""
import collections
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from obras_rules import TRADES, TECH, is_works, labels  # noqa: E402

d = json.load(open(sys.argv[1], encoding="utf-8"))
vmin = float(sys.argv[3]) if len(sys.argv) > 3 else 0
res = []
for x in d:
    if not is_works(x) or x.get("concession") or (x.get("value") or 0) < vmin:
        continue
    res.append(dict(x, obras=labels(x.get("title"), x.get("cpv"), x.get("value"), x.get("funds"))))
m = lambda v: f"{v / 1e6:,.0f} M€"  # noqa: E731
print("total", len(d), "obras", len(res), m(sum(r.get("value") or 0 for r in res)))
print("por tamaño", collections.Counter(r["obras"]["band"] for r in res))
print("con clasificación probable (>=500k)", sum(r["obras"]["classification_likely"] for r in res))
for key, names in (("trades", {k: v[0] for k, v in TRADES.items()}), ("kind", None), ("materials", None), ("tech", {k: v[0] for k, v in TECH.items()}), ("funds", None)):
    c = collections.Counter(k for r in res for k in (r["obras"][key] if isinstance(r["obras"][key], list) else [r["obras"][key]]))
    print(f"\n{key}:", ", ".join(f"{(names or {}).get(k, k)} {n}" for k, n in c.most_common()))
json.dump(res, open(sys.argv[2], "w", encoding="utf-8"), ensure_ascii=False)
