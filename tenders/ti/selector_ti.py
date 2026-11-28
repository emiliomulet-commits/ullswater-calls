"""IT tender selector for V-Valley partners: CPV codes + title keywords over spain.json.

python tenders/ti/selector_ti.py spain.json ti.json -> counts, and the IT tenders with categories and a signal score
(3 = IT CPV is the main one, 2 = IT CPV secondary (mixed tender), 1 = title keywords only). The AI reading of the pliegos
(tools/ficha_ai.py with FICHA_TI=yes) confirms it and gives the 0-100 interes TI score.
"""
import json, re, sys, collections, unicodedata
d = json.load(open(sys.argv[1]))
def norm(s): return ''.join(c for c in unicodedata.normalize('NFD', s.lower()) if unicodedata.category(c) != 'Mn')
CATS = {
 'cloud': ('Nube, Azure y centro de datos', ['72317','72318','72400','72410','72415','72416','72510','72514'],
   r'\b(nube|cloud|azure|aws|amazon web|google cloud|hosting|alojamiento (web|de servicios|de sistemas|de aplicaciones|en)|housing|virtualiz\w*|maquinas? virtuales?|vmware|hyper-?v|centro de (proceso|procesamiento) de datos|\bcpd\b|iaas|paas|saas|microsoft 365|office 365|m365)\b'),
 'hw': ('Servidores, almacenamiento y puestos', ['302','3021','3023','48820','30233'],
   r'\b(servidor(es)?|ordenador(es)?|(ordenador(es)? )?portatil(es)? (informatic\w*|para)|equipos? informaticos?|equipamiento informatico|hardware|cabina de almacenamiento|almacenamiento|copias? de seguridad|backup|tablets?|chromebooks?|pc|puestos? de trabajo informaticos?|pantallas? interactivas?|paneles? interactivos?|monitores?)\b'),
 'net': ('Redes, wifi y comunicaciones', ['324','3241','3242','3244','3250','3252','3255','45314','4531431','51300','64200','64210','64216','6422','72700','72710','72720'],
   r'\b(wi-?fi|wlan|routers?|switch(es)?|conmutadores?|cableado estructurado|red(es)? (de datos|lan|wan|informatica|corporativa|de comunicaciones|de telecomunicaciones|multiservicio|inalambrica|de fibra)|fibra optica|telecomunicaciones|telefonia|centralita|voz ?ip|voip|conectividad|acceso a internet|internet|sd-?wan|5g|radioenlaces?|comunicaciones (moviles|fijas|unificadas))\b'),
 'sec': ('Ciberseguridad', ['48730','48760','72212730'],
   r'\b(ciberseguridad|seguridad (informatica|de la informacion|ti|tic|perimetral|de red)|firewall|antivirus|edr|xdr|siem|\bsoc\b|esquema nacional de seguridad|\bens\b|pentest\w*|nis ?2)\b'),
 'data': ('Datos, analítica e IA', ['72316','72319','72320','72321','72322','48610','48611','48612'],
   r'\b(inteligencia artificial|\bia\b|machine learning|aprendizaje automatico|big data|analitica (de datos|web|avanzada)|analisis de datos|business intelligence|cuadros? de mando|datos abiertos|open data|gemelo digital|chatbot|asistente virtual|ia generativa|data lake|almacen de datos|plataforma de datos|gobierno del dato)\b'),
 'sw': ('Software y licencias', ['48'],
   r'\b(licencias?|software|microsoft|oracle|sap|erp|crm|aplicacion(es)? informaticas?|programas? informaticos?|suscripcion(es)?)\b'),
 'dev': ('Desarrollo y servicios digitales', ['72000','722','7221','7222','7223','7224','7225','72413','72420','72421','72212'],
   r'\b(transformacion digital|digitalizacion|administracion electronica|sede electronica|portal web|pagina web|sitio web|aplicacion movil|app movil|plataforma (digital|tecnologica|web|electronica)|gestor de expedientes|smart ?city|ciudad inteligente|ciudades inteligentes|desarrollo de software|implantacion de (un|una) (sistema|herramienta|plataforma|solucion))\b'),
 'ops': ('Soporte, mantenimiento y outsourcing TI', ['50312','5032','5033','5034','51600','51610','51611','51612','725','726','7250','72510','72511','72512','72513','72514','7259','7261'],
   r'\b(mantenimiento (de los )?(sistemas|equipos|aplicaciones|infraestructura)s? (informatic|tic|de informacion)\w*|soporte (tecnico|informatico|tic)|microinformatica|centro de atencion a usuarios|\bcau\b|help ?desk|servicios? (informaticos?|tic|de tecnologias de la informacion)|outsourcing|externalizacion de servicios tic|asistencia tecnica informatica)\b'),
 'cctv': ('Videovigilancia y seguridad IP', ['32323500','35125','3512','32235'],
   r'\b(videovigilancia|camaras? (de seguridad|ip|de vigilancia|lectoras)|cctv|control de accesos|lectura de matriculas|sistema de vigilancia)\b'),
}
# avoid false positives on title keywords for non-IT contexts
NEG = re.compile(r'\b(red de (saneamiento|abastecimiento|agua|riego|alcantarillado|pluviales|distribucion de agua|caminos|carreteras)|internet de las cosas)\b')
OFFICE = ('301',)
res=[]
for x in d:
    t = norm(x['title']); cp = x.get('cpv') or []
    cats=collections.OrderedDict(); main=None
    for k,(lab,pref,rx) in CATS.items():
        why=[]
        for i,c in enumerate(cp):
            if any(c.startswith(p) for p in pref) and not c.startswith(OFFICE):
                why.append('cpv1' if i==0 else 'cpv2')
        if re.search(rx, t) and not (k=='net' and NEG.search(t) and not re.search(r'wi-?fi|fibra|telecom|datos',t)):
            why.append('kw')
        if why: cats[k]=why
    if not cats: continue
    # score
    s = 0
    if any('cpv1' in w for w in cats.values()): s = 3
    elif any('cpv2' in w for w in cats.values()): s = 2
    else: s = 1
    if s==1 and list(cats)==['sw'] and not re.search(r'software|licencia|microsoft|aplicacion', t): continue
    if s==1 and list(cats)==['hw'] and re.search(r'\bmonitores?\b|\bpc\b', t) and not re.search(r'informatic',t): continue
    res.append(dict(x, cats=list(cats), score=s))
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
