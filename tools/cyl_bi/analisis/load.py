import csv,gzip,sqlite3,glob,os,sys
csv.field_size_limit(10**9)
c=sqlite3.connect('/tmp/an/cyl.db')
for t in ['licitacion','resultado','lote','criterio']:
    c.execute(f'drop table if exists {t}')
    first=True
    for tag in ['hist','2026']:
        f=f'/home/claude/ullswater-calls/tools/cyl_bi/data/cyl_{t}_{tag}.csv.gz'
        r=csv.reader(gzip.open(f,'rt',encoding='utf-8')); h=next(r)
        if first: c.execute(f'create table {t} (origen,'+','.join(f'[{x}]' for x in h)+')'); cols=h; first=False
        idx=[h.index(x) if x in h else None for x in cols]
        c.executemany(f'insert into {t} values ({",".join("?"*(len(cols)+1))})',([tag]+[row[i] if i is not None else None for i in idx] for row in r))
c.execute('drop table if exists es'); first=True
for tag in ['hist','2026']:
    r=csv.reader(gzip.open(f'/home/claude/ullswater-calls/tools/cyl_bi/data/es_adjudicaciones_{tag}.csv.gz','rt',encoding='utf-8')); h=next(r)
    if first: c.execute('create table es (origen,'+','.join(h)+')'); first=False
    c.executemany(f'insert into es values ({",".join("?"*(len(h)+1))})',([tag]+row for row in r))
c.commit()
for t in ['licitacion','resultado','lote','criterio','es']: print(t,c.execute(f'select origen,count(*) from {t} group by 1').fetchall())
