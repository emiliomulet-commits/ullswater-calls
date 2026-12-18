import sqlite3,json,collections,statistics as st
c=sqlite3.connect('/tmp/an/cyl.db')
c.execute('drop view if exists adj')
c.execute("""create view adj as select l.id, r.lote, l.origen, substr(l.fecha_publicacion,1,4) anio, l.organismo, l.nivel, l.provincia, l.seg, l.cpv_principal, l.titulo,
 cast(r.num_ofertas as real) ofertas, cast(r.importe_sin_iva as real) importe, cast(r.baja_pct as real) baja, r.ent, r.ganador_pyme pyme, r.fecha_adjudicacion
 from resultado r join licitacion l on l.id=r.licitacion where r.resultado in ('Adjudicado','Formalizado') and r.ent is not null and cast(r.importe_sin_iva as real)>0 and l.seg is not null""")
def q(s,*a): return c.execute(s,a).fetchall()
out={}
out['tot']=q("select count(distinct id), count(*), round(sum(importe)/1e6,1), count(distinct ent) from adj")
out['by_year']=q("select anio,count(distinct id),round(sum(importe)/1e6,1),round(avg(ofertas),2) from adj group by 1")
out['by_seg']=q("select seg,count(*),round(sum(importe)/1e6,1),round(avg(ofertas),2),round(100.0*sum(ofertas=1)/count(*),1),round(avg(baja),1) from adj group by 1 order by 3 desc")
out['by_level']=q("select nivel,count(*),round(sum(importe)/1e6,1),round(avg(ofertas),2),round(100.0*sum(ofertas=1)/count(*),1) from adj group by 1 order by 3 desc")
tot=q("select sum(importe) from adj")[0][0]
out['top_all']=q("select ent,count(*),round(sum(importe)/1e6,2),count(distinct organismo),round(avg(ofertas),1),round(avg(baja),1) from adj group by ent order by 3 desc limit 30")
J="nivel='autonomico'"
for s in ['Desarrollo y mantenimiento de aplicaciones','Infraestructura, operación y soporte']:
    out['junta_'+s[:5]]=q(f"select ent,count(*),round(sum(importe)/1e6,2),count(distinct organismo),round(avg(ofertas),1),round(avg(baja),1),group_concat(distinct anio) from adj where {J} and seg=? group by ent order by 3 desc limit 20",s)
    out['junta_tot_'+s[:5]]=q(f"select count(*),round(sum(importe)/1e6,2),round(avg(ofertas),2),round(100.0*sum(ofertas=1)/count(*),1),round(avg(baja),1) from adj where {J} and seg=?",s)
    out['junta_big_'+s[:5]]=q(f"select ent,count(*),round(sum(importe)/1e6,2),round(avg(ofertas),1) from adj where {J} and seg=? and importe>=500000 group by ent order by 3 desc limit 15",s)
    out['junta_bigtot_'+s[:5]]=q(f"select count(*),round(sum(importe)/1e6,2),round(avg(ofertas),2),round(100.0*sum(ofertas=1)/count(*),1),round(avg(baja),1) from adj where {J} and seg=? and importe>=500000",s)
# ofertas distribution for Junta services >=500k
out['ofertas_dist']=q(f"select cast(ofertas as int),count(*) from adj where {J} and seg in ('Desarrollo y mantenimiento de aplicaciones','Infraestructura, operación y soporte') and importe>=500000 group by 1")
# GSS & Movilidad history
out['gss']=q("select anio,substr(titulo,1,90),lote,ent,ofertas,round(importe),baja from adj where organismo like 'Gerencia de Servicios Sociales%' and seg like 'Desarrollo%' order by anio")
out['mov']=q("select anio,substr(titulo,1,90),lote,ent,ofertas,round(importe),baja from adj where (organismo like 'Consejería de Movilidad%' or organismo like 'Consejería de Fomento%') and seg like 'Infra%' order by anio")
# incumbency: consecutive awards same organismo & same cpv8 in services segments (Junta + all)
def incumb(where):
    rows=q(f"select organismo,cpv_principal,id,lote,ent,anio,fecha_adjudicacion from adj where {where} and seg in ('Desarrollo y mantenimiento de aplicaciones','Infraestructura, operación y soporte') order by organismo,cpv_principal,fecha_adjudicacion")
    g=collections.defaultdict(list)
    for o,cp,i,lo,e,a,f in rows: g[(o,cp)].append((i,e))
    pairs=rep=0
    for k,v in g.items():
        # collapse by tender: set of winners per tender
        ten=[];
        for i,e in v:
            if ten and ten[-1][0]==i: ten[-1][1].add(e)
            else: ten.append((i,{e}))
        for a,b in zip(ten,ten[1:]):
            pairs+=1; rep+= bool(a[1]&b[1])
    return pairs,rep,round(100*rep/max(pairs,1),1)
out['incumb_junta']=incumb(J); out['incumb_all']=incumb('1=1')
# national scale of key firms
out['nat']=q("select ent,count(*),round(sum(cast(importe_sin_iva as real))/1e6,1) from es where ent in (select ent from adj where nivel='autonomico' and seg in ('Desarrollo y mantenimiento de aplicaciones','Infraestructura, operación y soporte') group by ent order by sum(importe) desc limit 25) group by ent order by 3 desc")
# bidders
out['bid_n']=q("select count(distinct licitacion),count(*) from licitador")
out['bidders']=q("""select b.ent, count(*) part, sum(b.posicion=1) wins, round(100.0*sum(b.posicion=1)/count(*),0), group_concat(distinct l.seg)
  from licitador b join licitacion l on l.id=b.licitacion where l.seg in ('Desarrollo y mantenimiento de aplicaciones','Infraestructura, operación y soporte','Ciberseguridad y datos','Consultoría TI','Otros servicios TI') and b.ent is not null group by b.ent having part>=3 order by part desc limit 40""")
out['bidders_junta']=q("""select b.ent, count(*) part, sum(b.posicion=1) wins from licitador b join licitacion l on l.id=b.licitacion where l.nivel='autonomico' and l.seg in ('Desarrollo y mantenimiento de aplicaciones','Infraestructura, operación y soporte') and b.ent is not null group by b.ent having part>=2 order by part desc limit 40""")
json.dump(out,open('/tmp/an/stats.json','w'),ensure_ascii=False,indent=0)
for k,v in out.items():
    print('==',k); 
    for r in (v if isinstance(v,list) else [v]): print('  ',r)
