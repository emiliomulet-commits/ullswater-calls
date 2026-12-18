import sqlite3
c=sqlite3.connect('/tmp/an/cyl.db')
def seg(cpv):
    p=(cpv or '')
    if p.startswith('7231'): return 'Ciberseguridad y datos'
    if p.startswith(('722','7221','7226','7227','728','72000','72810')) or p in ('72000000',): return 'Desarrollo y mantenimiento de aplicaciones'
    if p.startswith(('725','726','5031','5032','7254','7251','727','7231','724','7252')): return 'Infraestructura, operación y soporte'
    if p.startswith(('721','7222','7224')): return 'Consultoría TI'
    if p.startswith('72'): return 'Otros servicios TI'
    if p.startswith('48'): return 'Software y licencias'
    if p.startswith(('302','3021','3023','3012','3019')): return 'Hardware y equipos'
    if p.startswith(('322','323','324','325','642','6421')): return 'Telecomunicaciones'
    return None
c.create_function('seg',1,seg)
for col in ['seg']:
    try: c.execute('alter table licitacion add column seg')
    except Exception: pass
c.execute('update licitacion set seg=seg(cpv_principal)')
c.commit()
print(c.execute("select seg,count(*),round(sum(cast(presupuesto_sin_iva as real))/1e6,1) from licitacion group by 1 order by 2 desc").fetchall())
