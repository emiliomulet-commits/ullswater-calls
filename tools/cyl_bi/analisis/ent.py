import sys; sys.path.insert(0,'/tmp/an')
from norm import *
c=sqlite3.connect('/tmp/an/cyl.db')
# name per NIF from national + cyl winners
names=collections.defaultdict(collections.Counter)
for n,nif in c.execute("select ganador,ganador_nif from es union all select ganador,ganador_nif from resultado union all select empresa,nif from licitador"):
    k=nifn(nif)
    if k and n: names[k][n]+=1
nif_of_name={}
for k,cn in names.items():
    for n in cn: nif_of_name.setdefault(strip(n),k)
def key(name,nif):
    if not name or name.strip().lower() in ('persona física','persona fisica'): return None
    a=canon(name)
    k=nifn(nif) or nif_of_name.get(strip(name))
    if a: return a
    if k:
        best=names[k].most_common(1)[0][0] if names.get(k) else name
        a=canon(best)
        return a or best.strip().rstrip(',').title()[:60]
    return name.strip().rstrip(',').title()[:60]
for t,nc,fc in (('resultado','ganador','ganador_nif'),('licitador','empresa','nif'),('es','ganador','ganador_nif')):
    try: c.execute(f'alter table {t} add column ent')
    except Exception: pass
    rows=c.execute(f'select rowid,{nc},{fc} from {t}').fetchall()
    c.executemany(f'update {t} set ent=? where rowid=?',[(key(n,f),r) for r,n,f in rows])
c.commit()
print(c.execute("select ent,count(*) from resultado group by 1 order by 2 desc limit 40").fetchall())
