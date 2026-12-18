import sqlite3,re,unicodedata,collections,json
c=sqlite3.connect('/tmp/an/cyl.db')
def toks(t):
    t=unicodedata.normalize('NFKD',t or '').encode('ascii','ignore').decode().lower()
    w=re.findall(r'[a-z0-9]{4,}',t)
    stop={'para','contrato','objeto','servicio','servicios','castilla','leon','junta','comunidad','administracion','presente','contratacion','suministro','gerencia','consejeria','mediante','sobre','entre','desde','todos','necesarios','llevar','cabo','establecer','condiciones','tecnicas','procedimiento','abierto','regir','lote','lotes','dicho','este','esta','como','tanto'}
    return set(x for x in w if x not in stop)
rows=c.execute("""select l.id,l.organismo,l.titulo,l.fecha_publicacion,l.seg,l.nivel,r.ent,cast(r.importe_sin_iva as real),cast(r.num_ofertas as real) from licitacion l join resultado r on r.licitacion=l.id
 where r.resultado in ('Adjudicado','Formalizado') and r.ent is not null and l.seg in ('Desarrollo y mantenimiento de aplicaciones','Infraestructura, operación y soporte','Ciberseguridad y datos') order by l.fecha_publicacion""").fetchall()
T=collections.OrderedDict()
for i,o,t,f,s,n,e,imp,of in rows:
    d=T.setdefault(i,dict(o=o,t=t,f=f,s=s,n=n,w=set(),imp=0,of=of,tk=toks(t)))
    d['w'].add(e); d['imp']+=imp or 0
ids=list(T)
pairs=[]
for k,j in enumerate(ids):
    b=T[j]
    best=None
    for i in ids[:k]:
        a=T[i]
        if a['o']!=b['o'] or a['s']!=b['s'] or a['f'][:10]>=b['f'][:10]: continue
        u=a['tk']|b['tk']
        if not u: continue
        jac=len(a['tk']&b['tk'])/len(u)
        if jac>=0.5 and (best is None or a['f']>best[1]['f']): best=(i,a,jac)
    if best: pairs.append((best[0],j,best[1],b))
def summ(P):
    n=len(P); rep=sum(bool(a['w']&b['w']) for _,_,a,b in P)
    return n,rep,round(100*rep/max(n,1),1)
out={}
out['all']=summ(pairs)
out['junta']=summ([p for p in pairs if p[3]['n']=='autonomico'])
out['junta_big']=summ([p for p in pairs if p[3]['n']=='autonomico' and p[3]['imp']>=500000])
out['big_all']=summ([p for p in pairs if p[3]['imp']>=500000])
out['single_bid_rep']=summ([p for p in pairs if p[3]['of']==1])
out['multi_bid_rep']=summ([p for p in pairs if (p[3]['of'] or 0)>=2])
out['multi_bid_big']=summ([p for p in pairs if (p[3]['of'] or 0)>=2 and p[3]['imp']>=500000])
print(out)
for _,_,a,b in [p for p in pairs if p[3]['n']=='autonomico' and p[3]['imp']>=500000]:
    print(b['f'][:4],b['o'][:40],'|',b['t'][:70],'|',sorted(a['w']),'->',sorted(b['w']),b['of'])
json.dump(out,open('/tmp/an/renew.json','w'))
