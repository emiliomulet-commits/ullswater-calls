import sqlite3,math,json
c=sqlite3.connect('/tmp/an/cyl.db')
nat=dict(c.execute("select ent,sum(cast(importe_sin_iva as real)) from es group by ent").fetchall())
def track(where):
    r=dict(c.execute(f"select ent,sum(importe) from adj where {where} group by ent").fetchall()); t=sum(r.values()); return {k:v/t for k,v in r.items()}
def tech(where):
    return dict(c.execute(f"select b.ent,avg(b.puntos_total) from licitador b join licitacion l on l.id=b.licitacion where {where} and b.puntos_total is not null group by 1").fetchall())
def scale(e):
    v=nat.get(e,0); return min(1,max(0,(math.log10(max(v,1e6))-6)/3.6))  # 1M ->0, ~4000M ->1
def model(cands,trk,tch,others,W=(0.40,0.25,0.20,0.15)):
    rows=[]
    tm=max(trk.get(e,0) for e in cands)
    for e,inc in cands.items():
        t=trk.get(e,0)/tm if tm else 0
        p=tch.get(e); q=max(0,min(1,(p-60)/30)) if p else 0.6
        s=scale(e)
        rows.append([e,inc,round(t,2),round(q,2),round(s,2),W[0]*inc+W[1]*t+W[2]*q+W[3]*s])
    tot=sum(r[-1] for r in rows)
    for r in rows: r.append(round(100*(1-others)*r[-1]/tot,1))
    return sorted(rows,key=lambda r:-r[-1])
GSS="organismo like 'Gerencia de Servicios Sociales%' and seg like 'Desarrollo%'"
A=model({'Inetum':1.0,'Plexus':0.6,'Connectis':0.5,'Altia':0.3,'Luce IT':0.2,'Ayesa':0.2,'Axpe Consulting':0.1},
        track(GSS),tech("l.organismo like 'Gerencia de Servicios Sociales%' and l.seg like 'Desarrollo%'"),0.15)
MOV="(organismo like 'Consejería de Movilidad%' or organismo like 'Consejería de Fomento%' or organismo like 'Consejería de Medio Ambiente, Vivienda%') and seg like 'Infra%'"
B=model({'CISGA (Centro de Innovación de Servicios Gestionados Avanzados)':1.0,'Telefónica Soluciones':0.3,'Indra':0.3,'CSA Centro Regional de Servicios Avanzados':0.3,
         'Plexus':0.2,'HPE Servicios':0.2,'SCC':0.2,'SATEC':0.15,'Inetum':0.15},track(MOV),tech("l.nivel='autonomico' and l.seg like 'Infra%'"),0.12)
for n,M in (('A',A),('B',B)):
    print(n)
    for r in M: print('  ',r)
json.dump({'A':A,'B':B},open('/tmp/an/model.json','w'),ensure_ascii=False)
print({k:round(nat.get(k,0)/1e6) for k in ['Axpe Consulting','Luce IT','Connectis','CISGA (Centro de Innovación de Servicios Gestionados Avanzados)','SCC','SATEC','Plexus']})
def hybrid(M,fixed,others):
    rest=[r for r in M if r[0] not in fixed]
    sc={r[0]:(0.25*r[2]+0.20*r[3]+0.15*r[4])/0.6 for r in rest}
    left=100-others-sum(fixed.values()); t=sum(sc.values())
    out=[(e,p,'ancla') for e,p in fixed.items()]+[(e,round(left*s/t,1),'modelo') for e,s in sc.items()]
    return sorted(out,key=lambda x:-x[1])+[('Otros / nuevos entrantes',others,'')]
HA=hybrid(A,{'Inetum':30,'Plexus':12},15); HB=hybrid(B,{'CISGA (Centro de Innovación de Servicios Gestionados Avanzados)':38},12)
print(HA);print(HB)
json.dump({'A':A,'B':B,'HA':HA,'HB':HB},open('/tmp/an/model.json','w'),ensure_ascii=False)
