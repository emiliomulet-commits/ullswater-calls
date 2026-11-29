"""Works tenders (obras) without AI: which tenders are works, and a first free labelling for the 5 ways to read them.

Shared by selector_obras.py (counts and the list of tenders to read) and tools/ficha_ai.py (FICHA_OBRAS=yes: the labels
go into the prompt as hints and the AI confirms or corrects them after reading the pliegos and the project).

The 5 ways (Emilio, 29-11):
 1 trades    por oficio o partida (capítulos del presupuesto: electricidad, climatización, cubiertas…)
 2 materials por producto o material (ascensores, placas solares, aislamiento, carpintería, marcas)
 3 capacity  por capacidad de la empresa (clasificación grupo/subgrupo/categoría, solvencia, solo / UTE / subcontrata)
 4 kind      por tipo de obra y sostenibilidad (nueva, rehabilitación, eficiencia, accesibilidad, fondos UE)
 5 tech      tecnología dentro de la obra (domótica/BMS, cableado y redes, videovigilancia y accesos, BIM, sensores)
"""
import re
import sys
import unicodedata
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "ti"))
import ti_rules  # noqa: E402


def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFD', (s or "").lower()) if unicodedata.category(c) != 'Mn')


# 1. trades: key -> (label, CPV prefixes, title words)
TRADES = {
    "tierras": ("Movimiento de tierras y demoliciones", ["4511", "4510"], r"movimiento de tierras|excavaci|demolici|derribo"),
    "estructura": ("Cimentación y estructura", ["45223", "45262", "4525"], r"estructura|cimentaci|forjado|hormig"),
    "albanileria": ("Albañilería y tabiquería", ["45262500", "45410"], r"albanil|tabiquer|fabrica de ladrillo"),
    "cubiertas": ("Cubiertas e impermeabilización", ["4526"], r"cubierta|tejado|impermeabiliz"),
    "fachadas": ("Fachadas y aislamiento", ["45443", "45320", "45321"], r"fachada|aislamiento|sate\b|envolvente"),
    "carpinteria_ext": ("Carpintería exterior y vidrio", ["45421", "45441"], r"carpinteria (exterior|de aluminio|metalica)|ventana|acristala|vidrio"),
    "carpinteria_int": ("Carpintería interior y cerrajería", ["45421", "45420"], r"carpinteria (interior|de madera)|puertas|cerrajer"),
    "acabados": ("Pavimentos, revestimientos y pintura", ["4543", "4544", "4545"], r"pavimento interior|solado|alicatado|revestimiento|pintura|falsos? techos?"),
    "electricidad": ("Electricidad e iluminación", ["4531", "45316"], r"electric|alumbrado|iluminaci|baja tension|media tension|centro de transformacion"),
    "fontaneria": ("Fontanería y saneamiento", ["45332", "45330", "45232"], r"fontaner|saneamiento|abastecimiento|alcantarillado|red de agua|pluviales"),
    "climatizacion": ("Climatización y ventilación", ["45331", "4533"], r"climatiz|calefacci|ventilaci|aerotermia|geotermia|caldera|enfriadora|bomba de calor|acs\b"),
    "renovables": ("Energías renovables", ["45315300", "45261215", "4525112"], r"fotovolt|solar|autoconsumo|renovable|biomasa"),
    "incendios": ("Protección contra incendios", ["45343"], r"incendio|pci\b|rociadores"),
    "telecom": ("Telecomunicaciones (ICT)", ["45314", "4523222"], r"telecomunicaci|ict\b|fibra"),
    "ascensores": ("Ascensores y elevación", ["45313"], r"ascensor|elevador|plataforma elevadora|escalera mecanica"),
    "urbanizacion": ("Urbanización, firmes y viales", ["4523", "45233"], r"urbaniz|pavimentaci|asfalt|firme|acera|calle|carretera|camino|vial"),
    "jardineria": ("Jardinería y paisajismo", ["45112700", "4511271"], r"jardin|zona verde|parque|arbolado|paisaj"),
    "hidraulica": ("Obra hidráulica y marítima", ["4524", "45252"], r"depuradora|edar|etap|deposito|presa|encauzamiento|puerto|dique|muelle"),
}

# 2. materials / products (title words; the AI fills quantities and brands from the project)
MATERIALS = {
    "ascensor": r"ascensor|elevador", "fotovoltaica": r"fotovolt|placas solares|paneles solares", "aerotermia": r"aerotermia|bomba de calor",
    "aislamiento": r"aislamiento|sate\b", "carpinteria": r"carpinteria|ventanas", "cubierta": r"cubierta|panel sandwich|teja",
    "luminarias_led": r"\bled\b|luminaria", "prefabricados": r"prefabricad|modular", "mobiliario_urbano": r"mobiliario urbano|juegos infantiles",
    "cesped_artificial": r"cesped artificial", "asfalto": r"asfalt|mezcla bituminosa|aglomerado", "tuberias": r"tuberia|colector",
}

# 4. kind of works and sustainability
KINDS = {
    "nueva": r"construccion de|nueva planta|nuevo (edificio|centro|pabellon|colegio)|ejecucion de (un|una) (nuevo|nueva)",
    "rehabilitacion": r"rehabilita|restaura|recuperacion",
    "reforma": r"reforma|adecuacion|acondicionamiento|remodelacion|mejora",
    "ampliacion": r"ampliacion",
    "eficiencia": r"eficiencia energetica|mejora energetica|rehabilitacion energetica|descarboniz|ahorro energetico",
    "accesibilidad": r"accesibilidad|barreras arquitectonicas|ascensor",
    "urbanizacion": r"urbaniz|pavimentaci|calle|plaza|acera",
    "carreteras": r"carretera|autovia|firme|\bp\.?k\.?\b|travesia",
    "agua": r"abastecimiento|saneamiento|depuradora|edar|pluviales|riego",
    "patrimonio": r"patrimonio|bic\b|iglesia|castillo|muralla|historico",
    "vivienda": r"vivienda|vpo|vpp|vpnc",
    "educativo": r"colegio|ceip|ies\b|escuela|instituto|guarderia|educacion infantil",
    "sanitario": r"hospital|centro de salud|consultorio|sanitari",
    "deportivo": r"polideportivo|pabellon|piscina|campo de futbol|pista|deportiv",
}
FUNDS_RX = r"next ?generation|prtr|mrr|plan de recuperacion|feder|feader|fse|fondos europeos|edificant|pirep"

# 5. technology inside the works (what an IT / electrical integrator can sell)
TECH = {
    "bms": ("Domótica y gestión técnica del edificio (BMS)", r"domotic|bms\b|gestion tecnica|scada|telegestion|control centralizado|knx"),
    "red": ("Cableado estructurado, redes y wifi", r"cableado estructurado|red de datos|wifi|wi-fi|fibra optica|rack|voz y datos|ict\b|telecomunicaci"),
    "seguridad": ("Videovigilancia, accesos e intrusión", r"videovigilancia|cctv|control de accesos|intrusion|camaras|lectura de matriculas"),
    "audiovisual": ("Audiovisuales y megafonía", r"megafonia|audiovisual|pantallas|sonorizacion|proyector"),
    "bim": ("BIM y gemelo digital", r"\bbim\b|gemelo digital|modelado de informacion"),
    "sensores": ("Sensores, telemedida y smart city", r"sensor|telemedida|smart|inteligente|iot\b|monitoriz"),
    "energia_digital": ("Contadores, recarga y gestión energética", r"punto de recarga|recarga de vehiculos|contadores|gestion energetica|monitorizacion energetica"),
}
TECH_CPV = ("45314", "4531431", "32", "48", "72", "35125", "4532")


def is_works(rec):
    cpv = [str(c) for c in rec.get("cpv") or []]
    return rec.get("nature") == "works" or any(c.startswith("45") for c in cpv)


def labels(title, cpvs, value=None, funds=None):
    """Free first labelling from the title and CPV codes. -> dict with the 5 ways (lists of keys) and the size band."""
    t, cp = norm(title), [str(c) for c in cpvs or []]
    trades = [k for k, (_, pref, rx) in TRADES.items() if any(c.startswith(p) for c in cp for p in pref) or re.search(rx, t)]
    mats = [k for k, rx in MATERIALS.items() if re.search(rx, t)]
    kinds = [k for k, rx in KINDS.items() if re.search(rx, t)]
    tech = [k for k, (_, rx) in TECH.items() if re.search(rx, t)]
    s, ti_cats = ti_rules.signal(title, cp)
    if s or any(c.startswith(TECH_CPV) for c in cp[1:]):
        tech = tech or ["red"]
    v = value or 0
    # LCSP art. 77: works from 500.000 € need the contractor classification (or the equivalent solvency); categories by annual value
    band = "<200k" if v < 2e5 else "200k-500k" if v < 5e5 else "500k-1M" if v < 1e6 else "1-5M" if v < 5e6 else ">5M"
    f = funds if funds and funds != "none" else ("eu" if re.search(FUNDS_RX, t) else "none")
    return {"trades": trades, "materials": mats, "kind": kinds, "tech": tech, "funds": f, "band": band,
            "classification_likely": v >= 5e5}
