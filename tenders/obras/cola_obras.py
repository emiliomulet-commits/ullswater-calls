"""The works queue: which open works tenders get a ficha next (no AI).

python tenders/obras/cola_obras.py spain.json N [kept.json] > ids.txt
Open works tenders (not concessions) without a ficha in tenders/fichas, closing in 4 days or more, not failed twice
(tenders/obras/cola_fallos.json), biggest first. Prints N ids, comma separated.
kept.json (/data/es/obras-entries/index.json): tenders whose feed entry the site already keeps go first, because their
documents are found in seconds; the others need the slow PLACSP feed.
"""
import datetime
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(HERE))
from obras_rules import is_works  # noqa: E402

d = json.load(open(sys.argv[1], encoding="utf-8"))
n = int(sys.argv[2]) if len(sys.argv) > 2 else 55
fichas = ROOT / "tenders" / "fichas"
fp = HERE / "cola_fallos.json"
failed = json.loads(fp.read_text(encoding="utf-8")) if fp.exists() else {}
soon = (datetime.date.today() + datetime.timedelta(days=4)).isoformat()
todo = [x for x in d if is_works(x) and not x.get("concession") and (x.get("deadline") or "") >= soon
        and not (fichas / str(x["id"]) / "ficha.json").exists() and failed.get(str(x["id"]), 0) < 2]
kept = set()
if len(sys.argv) > 3:
    try:
        kept = set(map(str, json.load(open(sys.argv[3], encoding="utf-8"))))
    except Exception:  # noqa: BLE001
        pass
todo.sort(key=lambda x: (str(x["id"]) not in kept, -(x.get("value") or 0)))
print(f"cola: {len(todo)} obras sin ficha ({sum(str(x['id']) in kept for x in todo)} con entrada guardada); "
      f"siguientes {min(n, len(todo))}", file=sys.stderr)
print(",".join(str(x["id"]) for x in todo[:n]))
