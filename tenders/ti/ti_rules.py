"""IT signal of a tender from its title and CPV codes (the rules of the V-Valley selector), shared by
selector_ti.py and tools/ficha_ai.py (which uses it to keep the AI's «interés TI» score honest).

signal(title, cpvs) -> (s, cats): s = 3 IT CPV is the main one, 2 IT CPV secondary (mixed tender),
1 IT words in the title only, 0 nothing; cats = IT categories found.
adjust(ti, title, cpvs, value) -> the ti block with the score capped by those rules (see adjust)."""
import re, collections, unicodedata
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


def signal(title, cpvs):
    t = norm(title or ""); cp = [str(c) for c in (cpvs or [])]
    cats = collections.OrderedDict()
    for k, (lab, pref, rx) in CATS.items():
        why = []
        for i, c in enumerate(cp):
            if any(c.startswith(p) for p in pref) and not c.startswith(OFFICE):
                why.append('cpv1' if i == 0 else 'cpv2')
        if re.search(rx, t) and not (k == 'net' and NEG.search(t) and not re.search(r'wi-?fi|fibra|telecom|datos', t)):
            why.append('kw')
        if why:
            cats[k] = why
    if not cats:
        return 0, []
    s = 3 if any('cpv1' in w for w in cats.values()) else 2 if any('cpv2' in w for w in cats.values()) else 1
    if s == 1 and list(cats) == ['sw'] and not re.search(r'software|licencia|microsoft|aplicacion', t):
        return 0, []
    if s == 1 and list(cats) == ['hw'] and re.search(r'\bmonitores?\b|\bpc\b', t) and not re.search(r'informatic', t):
        return 0, []
    return s, list(cats)


def detail(title, cpvs):
    """signal plus whether the title itself talks about technology (a CPV alone can be loose, e.g. 35125 sensors)."""
    s, cats = signal(title, cpvs)
    t = norm(title or "")
    kw = any(re.search(rx, t) for k, (lab, pref, rx) in CATS.items())
    return s, cats, kw


CAP = {3: 100, 2: 80, 1: 60, 0: 30}  # highest score each signal allows


def adjust(ti, title, cpvs, value):
    """The model reads the pliegos, but small models overrate IT interest. The published score is the model's,
    capped by: the CPV/title signal (CAP), the IT share of the budget from the model's own amounts, and the
    amounts are scaled down when they add up to more than the budget. Keeps the model's score in score_ai."""
    if not isinstance(ti, dict) or not isinstance(ti.get("score"), (int, float)):
        return ti
    s, cats, kw = detail(title, cpvs)
    ai = ti.get("score_ai", ti["score"])
    notes, cap = [], CAP[s]
    if s == 3 and not kw and cats == ["cctv"]:  # 35125/3512/32235 also cover sensors and alarms: IT only if the title says so
        cap = 40
    if cap < ai:
        notes.append("el código CPV es de sensores o vigilancia y el título no habla de tecnología" if s == 3 and cats == ["cctv"] and not kw else
                     {2: "la TI es una parte del contrato (código CPV secundario)", 1: "solo el título habla de tecnología (el código CPV no es TI)",
                      0: "ni el código CPV ni el título son de TI"}[s])
    am = [a for a in (ti.get("amounts") or []) if isinstance(a, dict) and isinstance(a.get("eur"), (int, float)) and a["eur"] > 0]
    tot = sum(a["eur"] for a in am)
    if value and tot > value * 1.05:
        k = value / tot
        for a in am:
            a["eur"] = round(a["eur"] * k)
        notes.append(f"los importes TI sumaban {round(tot / value * 100)} % del presupuesto y se han ajustado a escala")
        tot = value
    if value and am:
        share = tot / value
        if share < 0.05:
            cap = min(cap, 25); notes.append("la parte TI es menos del 5 % del presupuesto")
        elif share < 0.2:
            cap = min(cap, 50); notes.append("la parte TI es menos del 20 % del presupuesto")
        ti["share_pct"] = round(share * 100)
    ti["score_ai"] = ai
    ti["signal"] = s
    ti["score"] = int(min(ai, cap))
    ti["score_note"] = "; ".join(n for n in notes if n) if ti["score"] < ai else ""
    return ti
