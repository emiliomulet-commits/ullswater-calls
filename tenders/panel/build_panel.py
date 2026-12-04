"""Data for the client panel (panel-ti, Azure Static Web Apps): the open IT tenders in Spain.

python tenders/panel/build_panel.py spain.json tenders/panel/data/ti.json
spain.json is https://tenders.ullswaterinvestments.com/data/es/spain.json; the IT signal and categories come
from tenders/ti/ti_rules.py (the same rules as the V-Valley selector). Only tenders still open are kept.
"""
import datetime, html, json, os, sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'ti'))
from ti_rules import CATS, signal  # noqa: E402

src, out = sys.argv[1], sys.argv[2]
today = datetime.date.today().isoformat()
rows = []
for x in json.load(open(src)):
    s, cats = signal(x.get('title'), x.get('cpv') or [])
    if not s or (x.get('deadline') or '9999') < today:
        continue
    rows.append({
        'id': x.get('id'), 'ref': x.get('ref'), 'title': html.unescape(x.get('title') or '').strip(),
        'buyer': x.get('buyer'), 'level': x.get('level'), 'region': x.get('region'),
        'nature': x.get('nature'), 'procedure': x.get('procedure'), 'cpv': x.get('cpv') or [],
        'published': x.get('published'), 'deadline': x.get('deadline'), 'time': x.get('time'),
        'value': x.get('value'), 'lots': x.get('lots'), 'funds': x.get('funds'), 'url': x.get('url'),
        'score': s, 'cats': cats,
    })
rows.sort(key=lambda r: (r['deadline'] or '', -(r['value'] or 0)))
os.makedirs(os.path.dirname(out) or '.', exist_ok=True)
json.dump({'updated': today, 'cats': {k: v[0] for k, v in CATS.items()}, 'tenders': rows},
          open(out, 'w'), ensure_ascii=False, separators=(',', ':'))
print('open IT tenders', len(rows))
