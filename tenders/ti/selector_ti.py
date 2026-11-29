"""IT tender selector for V-Valley partners: CPV codes + title keywords over spain.json.

python tenders/ti/selector_ti.py spain.json ti.json -> counts, and the IT tenders with categories and a signal score
(3 = IT CPV is the main one, 2 = IT CPV secondary (mixed tender), 1 = title keywords only). The AI reading of the pliegos
(tools/ficha_ai.py with FICHA_TI=yes) confirms it and gives the 0-100 interes TI score.
"""
import json, re, sys, collections, unicodedata
d = json.load(open(sys.argv[1]))
sys.path.insert(0, __import__('os').path.dirname(__file__))
from ti_rules import CATS, signal  # noqa: E402
res = []
for x in d:
    s, cats = signal(x['title'], x.get('cpv') or [])
    if s:
        res.append(dict(x, cats=cats, score=s))
print('total', len(d), 'TI', len(res))
c=collections.Counter(r['score'] for r in res); print('por señal', c)
def money(v): return f'{v/1e6:,.0f} M€'
for s in (3,2,1):
    rs=[r for r in res if r['score']==s]; print(s, len(rs), money(sum(r.get('value') or 0 for r in rs)))
cc=collections.Counter(k for r in res for k in r['cats'])
for k,n in cc.most_common(): 
    rs=[r for r in res if k in r['cats']]
    print(CATS[k][0], n, money(sum(r.get('value') or 0 for r in rs)))
sz=collections.Counter()
for r in res:
    v=r.get('value') or 0
    b='<100k' if v<1e5 else '100k-1M' if v<1e6 else '1-5M' if v<5e6 else '>5M'
    sz[b]+=1
print(sz)
print(collections.Counter(r['level'] for r in res))
print(collections.Counter(r['nature'] for r in res))
json.dump(res, open(sys.argv[2],'w'), ensure_ascii=False)
