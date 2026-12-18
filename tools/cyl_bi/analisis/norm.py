import re,unicodedata,sqlite3,collections
def strip(s):
    s=unicodedata.normalize('NFKD',s or '').encode('ascii','ignore').decode().upper()
    s=re.sub(r'[^A-Z0-9 ]',' ',s.replace('.',''))
    s=re.sub(r'\b(SOCIEDAD ANONIMA UNIPERSONAL|SOCIEDAD ANONIMA|SOCIEDAD LIMITADA UNIPERSONAL|SOCIEDAD LIMITADA|SAU|SA|SLU|SL|SLL|S A|S L|SOCIEDAD UNIP|UNIPERSONAL|SOCIEDAD|SPAIN|ESPANA|IBERICA|IBERIA|DE|LA|Y|DEL|EL)\b',' ',s)
    return re.sub(r'\s+',' ',s).strip()
def nifn(n):
    n=re.sub(r'[^0-9A-Z]','',(n or '').upper())
    if n.startswith('ES') and len(n)>9: n=n[2:]
    return n if len(n)==9 else ''
ALIAS=[  # (regex on stripped name, canonical)
 (r'^INETUM|^GFI INFORMATICA',"Inetum"),(r'^CONNECTIS',"Connectis"),(r'^ALTIA',"Altia"),(r'^TECNOLOGIAS PLEXUS|^PLEXUS',"Plexus"),
 (r'^LUCE INNOVATIVE',"Luce IT"),(r'^AYESA',"Ayesa"),(r'^TELEFONICA SOLUCIONES|^TELEFONICA SOLUC',"Telefónica Soluciones"),
 (r'^TELEFONICA ESPANA|^TELEFONICA DE ESPANA|^TELEFONICA$',"Telefónica de España"),(r'^VODAFONE',"Vodafone"),(r'^INDRA',"Indra"),(r'^MINSAIT',"Indra"),
 (r'^GMV',"GMV"),(r'^SISTEMAS AVANZADOS TECNOLOGIA|^SATEC',"SATEC"),(r'^HEWLETT PACKARD SERVICIOS',"HPE Servicios"),(r'^HP PRINTING',"HP Printing & Computing"),
 (r'^CENTRO INNOVACION SERVICIOS GESTIONADOS',"CISGA (Centro de Innovación de Servicios Gestionados Avanzados)"),(r'^CENTRO REGIONAL SERVICIOS AVANZADOS',"CSA Centro Regional de Servicios Avanzados"),
 (r'^SOLUCIONES Y SERVICIOS CASTILLA Y LEON|^SOLUCIONES SERVICIOS CASTILLA LEON',"Soluciones y Servicios de CyL"),(r'^SPECIALIST COMPUTER',"SCC"),(r'^SEIDOR',"Seidor"),
 (r'^TECNICOS ASOCIADOS INFORMATICA',"TAI Técnicos Asociados Informática"),(r'^OMEGA PERIPHERALS',"Omega Peripherals"),(r'^TEKNEI',"Teknei"),(r'^EXCELTIC',"Exceltic"),
 (r'^NTT DATA|^EVERIS',"NTT Data"),(r'^NTT SPAIN',"NTT Spain (Dimension Data)"),(r'^SOPRA',"Sopra Steria"),(r'^ACCENTURE',"Accenture"),(r'^VIEWNEXT',"Viewnext"),(r'^IBM',"IBM"),
 (r'^SISTEMAS INFORMATICOS ABIERTOS|^SIA ',"SIA (Indra)"),(r'^DEVOTEAM DRAGO|^DRAGO SOLUTIONS',"Devoteam Drago"),(r'^AXPE',"Axpe Consulting"),(r'^ALTEN',"Alten"),
 (r'^T SYSTEMS',"T-Systems"),(r'^MASTERTEC',"Mastertec"),(r'^ESPRINET',"Esprinet"),(r'^VINZEO',"Vinzeo"),(r'^RETEVISION',"Retevisión (Cellnex)"),(r'^UNIVERSITAS XXI',"Universitas XXI"),
 (r'^KYOCERA',"Kyocera"),(r'^ECOCOMPUTER',"Ecocomputer"),(r'^IECISA|^INFORMATICA EL CORTE INGLES',"IECISA (Inetum)"),(r'^GUADALTEL',"Guadaltel"),(r'^DXC',"DXC"),
 (r'^CAPGEMINI',"Capgemini"),(r'^VIEWNEXT',"Viewnext"),(r'^ATOS',"Atos"),(r'^ORANGE',"Orange"),(r'^DIGITAL SOLUTIONS EIGHT|^DATIO',"Datio"),(r'^SERVINFORM',"Servinform"),
 (r'^NUNSYS',"Nunsys"),(r'^ICA INFORMATICA|^ICA SISTEMAS',"ICA"),(r'^AIRBUS',"Airbus"),(r'^SERMICRO',"Sermicro (Inetum? no)"),(r'^IZERTIS',"Izertis"),(r'^EMERGYA',"Emergya"),
 (r'^ENCAMINA',"Encamina"),(r'^EVOLUTIO',"Evolutio"),(r'^ARSYS',"Arsys"),(r'^ISOTROL',"Isotrol"),(r'^HIBERUS',"Hiberus"),(r'^BABEL',"Babel"),(r'^SEMICROL',"Semicrol"),
 (r'^INSTRUMENTACION Y COMPONENTES|^INYCOM',"Inycom"),(r'^NOLOGIN',"Nologin"),(r'^DOMINION',"Dominion"),(r'^TELVENT|^SCHNEIDER',"Schneider"),
]
ALIAS=[(re.compile(a),b) for a,b in ALIAS if 'no)' not in b]
def canon(name):
    s=strip(name)
    if s.startswith('UTE ') or ' UTE' in ' '+s+' ' or 'UNION TEMPORAL' in s:
        return 'UTE: '+re.sub(r'^UTE ','',s)[:70]
    for rx,b in ALIAS:
        if rx.search(s): return b
    return None
