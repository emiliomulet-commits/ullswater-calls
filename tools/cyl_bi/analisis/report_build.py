import json,sqlite3,html
c=sqlite3.connect('/tmp/an/cyl.db')
S=json.load(open('/tmp/an/stats.json')); M=json.load(open('/tmp/an/model.json')); R=json.load(open('/tmp/an/renew.json'))
def q(s,*a): return c.execute(s,a).fetchall()
E=html.escape
NAVY='#0f2747'; GOLD='#c9a227'; GREY='#9aa5b4'
def fmt(x,d=1): return f"{x:,.{d}f}".replace(',','X').replace('.',',').replace('X','.')
def eur(x): return fmt(x,0)+' €'
def short(n):
    return {'CISGA (Centro de Innovación de Servicios Gestionados Avanzados)':'CISGA','CSA Centro Regional de Servicios Avanzados':'CSA'}.get(n,n)
def hbar(rows,unit='M€',w=640,hl=(),dec=1,lab=210,bh=22):
    gap=8 if bh>18 else 5;h=len(rows)*(bh+gap)+10;mx=max(v for _,v,*_ in rows) or 1;pw=w-lab-150
    o=[f'<svg viewBox="0 0 {w} {h}" width="100%" role="img" font-family="Inter" font-size="11">']
    for i,(n,v,*extra) in enumerate(rows):
        y=i*(bh+gap)+4; bw=max(2,pw*v/mx); col=GOLD if n in hl else NAVY
        o.append(f'<text x="{lab-8}" y="{y+bh-6}" text-anchor="end" fill="#1d2433">{E(short(n))[:46]}</text>')
        o.append(f'<path d="M{lab},{y} h{bw-4} a4,4 0 0 1 4,4 v{bh-8} a4,4 0 0 1 -4,4 h-{bw-4} z" fill="{col}"/>')
        t=fmt(v,dec)+(' '+unit if unit else '')+(f' · {extra[0]}' if extra else '')
        o.append(f'<text x="{lab+bw+6}" y="{y+bh-6}" fill="#1d2433">{E(t)}</text>')
    o.append('</svg>'); return ''.join(o)
def vbar(rows,w=640,h=200,unit='M€',note=None):
    n=len(rows);mx=max(v for _,v in rows);bw=(w-40)/n-14
    o=[f'<svg viewBox="0 0 {w} {h+30}" width="100%" font-family="Inter" font-size="11">',f'<line x1="20" y1="{h}" x2="{w-10}" y2="{h}" stroke="#c8ced8"/>']
    for i,(k,v) in enumerate(rows):
        x=28+i*(bw+14); bh=(h-30)*v/mx; col=GREY if note and k==note else NAVY
        o.append(f'<path d="M{x},{h} v-{bh-4} a4,4 0 0 1 4,-4 h{bw-8} a4,4 0 0 1 4,4 v{bh-4} z" fill="{col}"/>')
        o.append(f'<text x="{x+bw/2}" y="{h-bh-6}" text-anchor="middle" fill="#1d2433">{fmt(v)}</text><text x="{x+bw/2}" y="{h+16}" text-anchor="middle" fill="#4a5568">{k}</text>')
    o.append('</svg>');return ''.join(o)
def table(head,rows,cls=''):
    t=f'<table class="{cls}"><thead><tr>'+''.join(f'<th>{E(h)}</th>' for h in head)+'</tr></thead><tbody>'
    for r in rows: t+='<tr>'+''.join(f'<td>{x if isinstance(x,str) and x.startswith("<") else E(str(x))}</td>' for x in r)+'</tr>'
    return t+'</tbody></table>'

tot=S['tot'][0]
yrs=[(a,v) for a,_,v,_ in S['by_year']]
segs=[(s,v,f"{fmt(o,1)} ofertas de media") for s,n,v,o,_,_ in S['by_seg']]
top=[(e,v) for e,n,v,*_ in S['top_all'][:15]]
js=q("select ent,round(sum(importe)/1e6,2),count(*) from adj where nivel='autonomico' and seg in ('Desarrollo y mantenimiento de aplicaciones','Infraestructura, operación y soporte') group by 1 order by 2 desc limit 15")
jrows=[(e,v,f"{n} contratos") for e,v,n in js]
size=q("select case when importe<100000 then 'Menos de 100.000 €' when importe<500000 then '100.000 – 500.000 €' when importe<2000000 then '0,5 – 2 M€' else '2 M€ o más' end b, count(*), round(avg(ofertas),2), round(100.0*sum(ofertas=1)/count(*),1), round(avg(case when ofertas>=2 then baja end),1) from adj where nivel='autonomico' and seg in ('Desarrollo y mantenimiento de aplicaciones','Infraestructura, operación y soporte') group by 1 order by min(importe)")
gss=q("select anio,titulo,lote,ent,cast(ofertas as int),importe,baja from adj where organismo like 'Gerencia de Servicios Sociales%' and seg like 'Desarrollo%' and importe>=90000 order by fecha_adjudicacion")
gssb=q("select b.ent, count(*), sum(b.posicion=1), round(avg(b.posicion),1), round(avg(b.puntos_total),1) from licitador b join licitacion l on l.id=b.licitacion where l.organismo like 'Gerencia de Servicios Sociales%' and l.seg like 'Desarrollo%' group by 1 order by 2 desc, 3 desc")
mov=q("select anio,titulo,lote,ent,cast(ofertas as int),importe,baja from adj where (organismo like 'Consejería de Movilidad%' or organismo like 'Consejería de Fomento%' or organismo like 'Consejería de Medio Ambiente, Vivienda%') and seg like 'Infra%' and importe>=250000 order by fecha_adjudicacion")
HA=M['HA'];HB=M['HB']
def ptab(H,M_):
    det={r[0]:r for r in M_}
    rows=[]
    for e,p,k in H:
        d=det.get(e)
        rows.append([short(e), f"{fmt(p,0)} %", 'Ancla empírica' if k=='ancla' else ('Modelo' if k else '—'),
                     (fmt(d[1],2) if d else '—'),(fmt(d[2],2) if d else '—'),(fmt(d[3],2) if d else '—'),(fmt(d[4],2) if d else '—')])
    return rows
def rng(p): lo=max(1,round(p*0.7)); hi=round(p*1.3); return f"{lo}–{hi} %"
parts={}
parts['ha_chart']=hbar([(e,p) for e,p,_ in HA],unit='%',dec=0,hl=('Inetum',),bh=15,w=760)
parts['hb_chart']=hbar([(e,p) for e,p,_ in HB],unit='%',dec=0,hl=('CISGA (Centro de Innovación de Servicios Gestionados Avanzados)',),bh=15,w=760)
tpl=open('/tmp/rep/tpl.html').read()
ctx=dict(
 years=vbar(yrs,note='2026'), segs=hbar(segs,lab=270), top=hbar(top,hl=('Inetum','CISGA (Centro de Innovación de Servicios Gestionados Avanzados)')), junta=hbar(jrows,hl=('Inetum','Connectis','Altia','Plexus','Ayesa','Luce IT','CISGA (Centro de Innovación de Servicios Gestionados Avanzados)')),
 size=table(['Tamaño del contrato','Adjudicaciones','Ofertas de media','Con una sola oferta','Baja media si compiten'],[[a,b,fmt(c_,1),f"{fmt(d,0)} %",f"{fmt(e,1)} %"] for a,b,c_,d,e in size]),
 levels=table(['Nivel de la administración','Adjudicaciones','Importe (M€)','Ofertas de media','Con una sola oferta'],[[{'autonomico':'Junta y su sector público','nacional':'Estado (en CyL)','ayuntamiento':'Ayuntamientos','diputacion':'Diputaciones','otros':'Universidades y otros','otros_local':'Otros entes locales','comarca':'Comarcas'}.get(a,a),b,fmt(c_,1),fmt(d,1),f"{fmt(e,0)} %"] for a,b,c_,d,e in S['by_level']]),
 renew=table(['Tipo de renovación','Pares de contratos','Repite el adjudicatario','Tasa'],[
   ['Todas las renovaciones de servicios TI en CyL',*R['all'][:2],f"{fmt(R['all'][2],0)} %"],
   ['Solo Junta de Castilla y León',*R['junta'][:2],f"{fmt(R['junta'][2],0)} %"],
   ['Junta, contratos de 500.000 € o más',*R['junta_big'][:2],f"{fmt(R['junta_big'][2],0)} %"],
   ['Con una sola oferta',*R['single_bid_rep'][:2],f"{fmt(R['single_bid_rep'][2],0)} %"],
   ['Con dos o más ofertas',*R['multi_bid_rep'][:2],f"{fmt(R['multi_bid_rep'][2],0)} %"],
   ['Con dos o más ofertas y 500.000 € o más',*R['multi_bid_big'][:2],f"{fmt(R['multi_bid_big'][2],0)} %"]]),
 gss=table(['Año','Contrato','Lote','Adjudicatario','Ofertas','Importe','Baja'],[[a,t[:95]+('…' if len(t)>95 else ''),l or '—',short(e),o,eur(i),f"{fmt(b,1)} %"] for a,t,l,e,o,i,b in gss],'small'),
 gssb=table(['Empresa','Lotes a los que se presentó','Lotes ganados','Posición media','Puntuación media'],[[short(e),n,w or 0,fmt(p,1),fmt(s_,1)] for e,n,w,p,s_ in gssb]),
 mov=table(['Año','Contrato','Lote','Adjudicatario','Ofertas','Importe','Baja'],[[a,t[:95]+('…' if len(t)>95 else ''),l or '—',short(e),o,eur(i),f"{fmt(b,1)} %"] for a,t,l,e,o,i,b in mov],'small'),
 pa=table(['Empresa','Probabilidad','Origen','Incumbencia','Historial GSS','Calidad técnica','Escala'],ptab(HA,M['A'])),
 pb=table(['Empresa','Probabilidad','Origen','Incumbencia','Historial DG','Calidad técnica','Escala'],ptab(HB,M['B'])),
 **parts)
for k,v in ctx.items(): tpl=tpl.replace('{{'+k+'}}',v)
open('/tmp/rep/informe.html','w').write(tpl)
print('ok')
