import json,os,sqlite3,glob,re
c=sqlite3.connect('/tmp/an/cyl.db')
ids={r[0] for r in c.execute('select id from licitacion')}
c.execute('drop table if exists licitador')
c.execute('create table licitador (licitacion, lote, empresa, nif, admitida, posicion, oferta, baja_pct, puntos_tecnicos, puntos_economicos, puntos_total, anormal)')
def find(o):
    if isinstance(o,dict):
        for k,v in o.items():
            if k=='licitadores' and isinstance(v,list): return v
            x=find(v)
            if x: return x
    if isinstance(o,list):
        for v in o:
            x=find(v)
            if x: return x
seen=set()
for d in ['extract','extract_hist']:
    for f in glob.glob(f'/tmp/bi/tenders/bi/{d}/*.json'):
        i=os.path.basename(f)[:-5]
        if i not in ids or i in seen: continue
        L=find(json.load(open(f)))
        if not L: continue
        seen.add(i)
        for x in L:
            if not isinstance(x,dict) or not x.get('empresa'): continue
            c.execute('insert into licitador values (?,?,?,?,?,?,?,?,?,?,?,?)',(i,str(x.get('lote') or ''),x.get('empresa'),(x.get('nif') or '').upper().replace('-','').replace(' ',''),x.get('admitida'),x.get('posicion'),x.get('oferta'),x.get('baja_pct'),x.get('puntos_tecnicos'),x.get('puntos_economicos'),x.get('puntos_total'),x.get('anormalmente_baja')))
c.commit()
print(c.execute('select count(distinct licitacion), count(*) from licitador').fetchone())
