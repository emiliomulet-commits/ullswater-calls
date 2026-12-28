"""AI factsheets for Spanish tenders: read EVERY official document of a PLACSP tender and write our ficha + diagnosis rules.

python tools/ficha_ai.py                 -> picks FICHA_N (default 10) varied open tenders from PLACSP and processes them
FICHA_IDS="123,456" python tools/ficha_ai.py  -> processes those PLACSP entry ids

For each tender it writes tenders/fichas/<id>/: index.json (documents), ficha.json (web + PDF factsheet), reglas.json
(free diagnosis, only if it passes tenders/diagnostico/check.js), ficha.pdf, ai_usage.json (tokens and cost).
The official documents are NOT stored in the repo: the ficha links to them on the Plataforma.
Same structure as the hand-made example tenders/fichas/20957771, which the model receives as the reference.
Run on GitHub Actions (PLACSP and the Claude API are not reachable from the dev container). Needs ANTHROPIC_API_KEY.
"""
import io
import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import traceback
import xml.etree.ElementTree as ET
import zipfile
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tools"))
import sample_ficha as S  # noqa: E402
sys.path.insert(0, str(ROOT / "tenders" / "ti"))
import ti_rules  # noqa: E402
sys.path.insert(0, str(ROOT / "tenders" / "obras"))
import obras_rules  # noqa: E402  (free labels of the 5 ways to read a works tender, given to the AI as hints)  (the selector's CPV/title rules keep the AI's «interés TI» score honest)  (feed reading and document download, already proven against PLACSP's WAF)
import ficha_render as R  # noqa: E402
import ficha_review  # noqa: E402  (its checks, and the arithmetic tidy_obras does before them)

EXAMPLE = ROOT / "tenders" / "fichas" / "20957771"
FICHAS = ROOT / os.environ.get("FICHA_OUT", "tenders/fichas")  # comparisons with other models go elsewhere
MODEL = os.environ.get("FICHA_MODEL", "claude-opus-5-5")
EFFORT = os.environ.get("FICHA_EFFORT", "high")
BATCH = os.environ.get("FICHA_BATCH", "") in ("1", "true", "yes")  # Message Batches API: half price, answer within hours
MAX_CHARS = int(os.environ.get("FICHA_MAX_CHARS", "2400000"))  # ~700k tokens of document text per tender (Claude: 1M context); Emilio 28-11: read long pliegos in full
PRICES = {  # $ per million tokens: input, output, cache read (cache write = 1.25 x input)
    "claude-opus-5-5": (4.0, 20.0, 0.20), "claude-sonnet-5-5": (2.0, 10.0, 0.10), "claude-haiku-5-5": (0.10, 0.50, 0.01),
}
FLUENCE = MODEL.startswith("fluence:")  # FICHA_MODEL="fluence:<catalog id>": any model through Fluence Inference (OpenAI-compatible)
FLUENCE_A = MODEL.startswith("anthropic/")  # Fluence's Anthropic-compatible API (model ids like anthropic/claude-opus-5.5): answers cut at ~20k tokens are glued together
FLUENCE_A_PRICES = {  # $ per million tokens quoted on 29-11-2026 (input, output, cache read); quoted, the bill can differ
    "anthropic/claude-opus-5.5": (0.90, 4.50, 0.045), "anthropic/claude-sonnet-5.5": (0.45, 2.25, 0.0225), "anthropic/claude-haiku-5.5": (0.0554, 0.277, 0.0055),
}
if FLUENCE or FLUENCE_A:
    BATCH = False  # the Batch API is Anthropic's; Fluence answers each request directly
LONG = {"claude-haiku-5-5": (100_000, 5.0)}  # Haiku 5.5: prompts over 100k tokens cost 5x ($0.50 / $2.50 per M)
EUR_PER_USD = float(os.environ.get("EUR_PER_USD", "0.92"))
CODE = {"Legal": "PCAP", "Technical": "PPT", "General": "ANU"}
TI = os.environ.get("FICHA_TI", "") in ("1", "true", "yes")  # add the «Servicios TI, IA y digitales» section (V-Valley partners)
TI_CATS = {"cloud": "Nube, Azure y centro de datos", "hw": "Servidores, almacenamiento y puestos", "net": "Redes, wifi y comunicaciones",
           "sec": "Ciberseguridad", "data": "Datos, analítica e IA", "sw": "Software y licencias", "dev": "Desarrollo y servicios digitales",
           "ops": "Soporte, mantenimiento y outsourcing TI", "cctv": "Videovigilancia y seguridad IP"}
# vendors seen at the V-Valley Tech Summit 2025 (press release), plus xFusion / StorONE from esprinet.com: examples, not an official catalogue
VV_BRANDS = ("Microsoft, HPE, HPE Aruba, Dell, Lenovo, xFusion, Huawei, Juniper, Alcatel, Allied Telesis, EnGenius, Synology, Hitachi, Quantum, Scality, "
             "StorONE, Syneto, ExaGrid, Object First, Veeam, Cohesity, Arctera, Acronis, Check Point, WatchGuard, Kaspersky, Trellix, CyberArk, A10, "
             "Cloudflare, Ivanti, Red Hat, Canonical, Elastic, OpenText, Adobe, Foxit, Zebra, APC, Eaton, Wasabi, Flexxible")
TI_PROMPT = f"""

SECCIÓN EXTRA «ti» (Servicios TI, IA y digitales), OBLIGATORIA en esta tanda
Esta ficha la leerán integradores y distribuidores informáticos (partners de un mayorista de tecnología). Añade a la ficha la clave «ti»:
"ti": {{
 "score": nota de interés TI de 0 a 100 (100 = todo el contrato es tecnología; 50 = una parte clara del contrato es TI; 10 = TI anecdótica; 0 = nada),
 "cats": lista de claves de categoría TI presentes, solo de: {json.dumps(TI_CATS, ensure_ascii=False)},
 "why": una frase que explica la nota,
 "share": qué parte del contrato es TI, en palabras y con % o importe si se puede (ej. «Todo el contrato», «Lote 3 de 5 (≈18 %)»),
 "buys": lista de [etiqueta, texto, cita] con la tecnología concreta que se compra o se presta: equipos y cantidades, software y licencias, consumo de nube (Azure, AWS, M365…), máquinas virtuales, redes, wifi, comunicaciones, datos, IA, ciberseguridad, servicios digitales, con requisitos técnicos mínimos (capacidades, prestaciones, niveles de servicio),
 "amounts": lista de {{"label", "eur" (número sin IVA o null), "estimate" (true si es estimación tuya, false si sale del pliego), "text" (explicación corta, con horquilla si es estimación), "cite" (cita, vacía si es estimación)}}: importe de cada bloque TI. Si el pliego no desglosa, estima un reparto razonable y márcalo estimate=true,
 "brands_named": marcas, productos o tecnologías que el pliego nombra (literal, con «o equivalente» si lo dice); lista vacía si no nombra ninguna,
 "brands_fit": fabricantes que podrían cumplir lo pedido, sin recomendar uno en exclusiva. Prioriza, si encajan, los de este ecosistema: {VV_BRANDS}; puedes añadir otros si el pliego lo exige (ej. una tecnología concreta),
 "reqs": lista de [etiqueta, texto, cita] con lo que filtra a un partner TI: solvencia y experiencia TI, certificaciones (ENS, ISO 27001, ISO 20000, partner de fabricante…), perfiles técnicos exigidos, si se permite subcontratar, UTE, plazos de entrega, garantías y SLA,
 "win": cómo se gana la parte TI (qué criterios puntúan la tecnología y dónde está la ventaja), 1–3 frases,
 "partners": oportunidad para el ecosistema de partners y para un mayorista (qué tipo de partner encaja, qué puede aportar el mayorista: precio especial de fabricante, preventa, financiación, socio para UTE), 1–3 frases
}}
Si la licitación no tiene contenido TI real, pon score bajo, explica por qué y deja listas cortas; no inventes tecnología que no está en los documentos.

CLAVE EXTRA «faq» en la ficha, OBLIGATORIA: las 8 a 10 preguntas que de verdad haría una empresa o un partner TI antes de presentarse a ESTA licitación
(qué se compra, importes por lote, solvencia y cómo se acredita, criterios y dónde se ganan los puntos, plazos y garantías, tecnología o marcas exigidas,
subcontratación o UTE, penalidades, dudas o contradicciones de los pliegos…), contestadas solo con lo que dicen los documentos.
"faq": lista de {{"q": pregunta corta, "a": respuesta clara de 1 a 4 frases con cifras exactas, "cite": cita en el formato de la ficha (ej. «PCAP 12 · PPT 3»)}}.
No repitas la misma pregunta con otras palabras. Si el pliego no lo dice, no hagas la pregunta.
"""

OBRAS = os.environ.get("FICHA_OBRAS", "") in ("1", "true", "yes", "pro")  # add the «Para quién es esta obra» section: the 5 ways (oficio, material, capacidad, tipo, tecnología)
# token saver: send only the pages that matter so the whole prompt stays under ~100k tokens (Haiku 5.5 costs 5x above 100k)
SMART = OBRAS or os.environ.get("FICHA_SMART", "") in ("1", "true", "yes")
SMART_CHARS = int(os.environ.get("FICHA_SMART_CHARS", "150000"))  # pliego text runs ~2.2 characters per token: ~70k tokens of documents + ~15k of instructions (29-11 test: 240k chars gave 120k-tokens prompts)
TRADE_KEYS = {k: v[0] for k, v in obras_rules.TRADES.items()}
TECH_KEYS = {k: v[0] for k, v in obras_rules.TECH.items()}
KIND_KEYS = ["nueva", "rehabilitacion", "reforma", "ampliacion", "urbanizacion", "carreteras", "agua", "instalaciones", "mantenimiento", "demolicion"]
GREEN_KEYS = ["eficiencia", "renovables", "accesibilidad", "patrimonio", "vivienda", "educativo", "sanitario", "deportivo", "economia_circular", "adaptacion_climatica"]
OBRAS_PROMPT = f"""

SECCIÓN EXTRA «obras» (Para quién es esta obra), OBLIGATORIA en esta tanda
Esta ficha la leerán constructoras, subcontratas, instaladores, fabricantes y distribuidores de materiales e integradores de tecnología.
Lee el presupuesto del proyecto (resumen por capítulos), las mediciones y la memoria si vienen en los documentos, y añade a la ficha la clave «obras»:
"obras": {{
 "who": lista de 3 a 6 tipos de empresa a los que interesa esta obra, en orden (ej. «Constructora general con clasificación C», «Instalador de climatización», «Fabricante de carpintería de aluminio»),
 "budget_source": de dónde salen los importes por partida (ej. «Resumen de presupuesto por capítulos, PRES p.2») o «Los documentos no incluyen el presupuesto por capítulos»,
 "pem": presupuesto de ejecución material en euros (número) o null; "pem_cite",
 "trades": FORMA 1, por oficio o partida: lista de {{"key" (solo de {json.dumps(TRADE_KEYS, ensure_ascii=False)}, o "otros"), "label" (nombre del capítulo tal como lo llama el proyecto),
   "eur" (importe del capítulo en PEM, número o null), "pct" (% sobre el PEM, número o null), "estimate" (true si es estimación tuya), "text" (qué incluye, 1 frase), "cite"}}, de mayor a menor importe.
   Si no hay presupuesto por capítulos, estima las partidas principales con estimate=true y dilo en text. No dejes la lista vacía si es una obra.
 "materials": FORMA 2, por producto o material: lista (máx. 10) de {{"label" (producto), "qty" (cantidad con unidad, texto, o «»), "eur" (número o null), "spec" (requisito técnico clave), "brands" (marcas o modelos que cita el proyecto, literal, con «o equivalente» si lo dice; lista vacía si no cita), "cite"}}: los productos que un fabricante o distribuidor querría vender (ascensores, placas solares, aerotermia, aislamiento, carpintería, luminarias, prefabricados, mezclas bituminosas, tuberías…),
 "capacity": FORMA 3, por capacidad de la empresa: {{
   "classification": lista de {{"group", "subgroup", "category", "text" (qué significa en sencillo, ej. «C2 categoría 4: estructuras de fábrica u hormigón, obras de 840.000 a 2.400.000 € al año»), "cite"}}; vacía si no se exige,
   "classification_required": true si es obligatoria, false si es alternativa a la solvencia o no se pide,
   "solvency": lista de [etiqueta, texto, cita] (volumen de negocio, obras similares en los últimos 5–10 años, jefe de obra y equipo, medios, certificados ISO),
   "routes": lista de 3 {{"route": «solo» | «UTE» | «subcontrata», "fit": «sí» | «depende» | «difícil», "text": para qué empresa es viable esa vía y por qué (1–2 frases)}},
   "subcontracting": límites y condiciones de subcontratación (porcentaje máximo, partes críticas, pagos a subcontratistas), con cita, o «El pliego no lo limita»
 }},
 "kind": FORMA 4, tipo de obra y sostenibilidad: {{"main": una de {json.dumps(KIND_KEYS)}, "tags": lista de las que apliquen de {json.dumps(GREEN_KEYS)},
   "funds": {{"source": «NextGenerationEU / PRTR» | «FEDER» | «FEADER» | «Otros fondos UE» | «Fondos propios» | «No consta», "text" (programa, obligaciones como DNSH, publicidad, etiquetado, hitos), "cite"}},
   "green": lista de [etiqueta, texto, cita] (calificación energética antes y después, ahorro de energía o CO2, residuos, criterios ambientales que puntúan), "text": 1–2 frases para un especialista en rehabilitación o eficiencia}},
 "tech": FORMA 5, tecnología dentro de la obra: {{"score" (0–100: 0 nada; 20 instalaciones básicas de telecomunicaciones; 50 una parte clara es tecnología; 80+ la obra es sobre todo tecnología),
   "items": lista de {{"key" (solo de {json.dumps(TECH_KEYS, ensure_ascii=False)}), "label", "eur" (número o null), "estimate" (bool), "text" (qué se instala, con cantidades y requisitos), "cite"}},
   "text": 1–2 frases para un integrador TI o de seguridad (qué puede ofrecer y a quién: a la constructora como subcontrata o en UTE)}}
}}
Usa solo lo que dicen los documentos; si una forma no aplica (ej. no hay tecnología), deja la lista vacía y explícalo en text. Nada de marcas que el proyecto no cite.
Los importes del presupuesto por capítulos son de ejecución material (PEM); dilo si es así.
FECHAS: escribe siempre fechas absolutas («cierra el 12 de diciembre de 2026 a las 14:00»). PROHIBIDO contar días desde hoy («quedan 5 días», «desde hoy», «solo 5 días de margen»): la ficha sigue publicada después y la web ya muestra en vivo cuántos días faltan. Las pistas «Etiquetas previas» de abajo son automáticas y pueden fallar: corrígelas.

CLAVE EXTRA «faq» en la ficha, OBLIGATORIA: las 8 a 10 preguntas que de verdad haría una constructora, una subcontrata o un fabricante antes de presentarse a ESTA obra
(clasificación y solvencia, importes por capítulo, plazo de ejecución, materiales exigidos, subcontratación, criterios y mejoras que puntúan, penalidades, revisión de precios, visita a la obra…),
contestadas solo con lo que dicen los documentos. "faq": lista de {{"q", "a" (1 a 4 frases con cifras exactas), "cite"}}. Si el pliego no lo dice, no hagas la pregunta.
"""
PRO = os.environ.get("FICHA_PRO", "") in ("1", "true", "yes") or os.environ.get("FICHA_OBRAS", "") == "pro"  # «ficha Opus»: executive report, traps, envelopes, technical-report guide, partners (Emilio 29-11)
PRO_PROMPT = """

CLAVE EXTRA «pro» en la ficha, OBLIGATORIA en esta tanda: lo que necesita quien PREPARA la oferta y el gerente que decide. Todo con cita de página.
"pro": {
 "exec": INFORME EJECUTIVO para dirección (¿vamos o no vamos?): {
   "go": «sí» | «depende» | «no» (para una empresa típica de las de «who»), "for_whom": para qué empresa es un «sí» (1 frase),
   "why": 2–3 frases con las razones decisivas (importe, competencia esperable, dónde se ganan los puntos, riesgo),
   "bid_cost": {"eur_min", "eur_max" (números: coste de preparar la oferta: horas de técnicos y estudio de costes, memoria técnica, garantía provisional si la hay, visitas; estimación tuya), "text": cómo lo has calculado (1 frase)},
   "margin": {"pct_min", "pct_max" (números: margen bruto razonable sobre el precio si se gana con una baja normal para este tipo de obra; estimación), "text": de qué depende (1 frase)},
   "top_risks": las 3 cosas que pueden hacer perder dinero o quedar excluido, frases cortas,
   "plan": lista de 4–7 {"when": fecha «AAAA-MM-DD» calculada desde hoy y el cierre, "what": tarea (decidir, visitar la obra, preguntas, pedir avales y seguros, cerrar UTE o subcontratas, firmar y presentar)}
 },
 "traps": TRAMPAS Y RIESGOS OCULTOS, 4–10 {"level": «rojo» (puede excluirte o costarte mucho dinero) | «ámbar» (vigílalo) | «verde» (mejor de lo habitual), "h": título corto, "text": qué dice el pliego y por qué importa, en 1–2 frases con cifras, "cite"}:
   penalidades altas, subrogación de personal, avales y retenciones, plazos de ejecución o de pago irreales, revisión de precios excluida, mejoras gratuitas, criterios que favorecen a quien ya conoce la obra, obligaciones caras escondidas en anexos, causas de exclusión fáciles de pisar. Ordena de rojo a verde. No repitas «errors».
 "envelopes": CHECKLIST DE LA OFERTA, los sobres o archivos electrónicos EXACTOS que pide este pliego: lista de {"name": nombre literal del sobre (ej. «Sobre 1: documentación administrativa»), "how": formato, firma electrónica y límites de páginas (1 frase),
   "docs": lista de {"name": documento, "text": qué poner y avisos (1 frase), "model": anexo o modelo del pliego que hay que usar (ej. «Anexo III») o «», "cite"}}. No mezcles en un sobre lo que el pliego prohíbe adelantar (precio en el sobre técnico = exclusión): dilo en "how".
 "memoria": GUÍA DE LA MEMORIA TÉCNICA, un objeto por cada criterio de JUICIO DE VALOR (lista vacía si no hay): {"criterion": nombre, "pts": número, "limit": páginas, letra o formato máximo («» si no lo dice),
   "outline": 4–8 apartados del índice recomendado en el orden en que el pliego los valora, "evidence": 2–5 pruebas o datos que hay que aportar (planos, cronograma, certificados, fotos, equipos), "tips": qué distingue una memoria de máxima puntuación de una normal según el pliego (1–2 frases), "cite"}.
 "partners": SOCIOS: {"needs": lista de 1–4 {"profile": qué tipo de socio o subcontrata busca una empresa que no llega sola (ej. «Empresa con clasificación G-4 cat. 5 para UTE»), "why": qué requisito o criterio cubre, "route": «UTE» | «subcontrata» | «medios externos (art. 75 LCSP)»},
   "email": {"subject", "body": correo breve (6–10 líneas, de usted, sin nombres propios, con huecos [Nombre] [Empresa]) para proponer a ese socio presentarse juntos a ESTA obra, con importe, plazo de cierre y qué aporta cada uno}}
}
Las estimaciones (coste de ofertar, margen) márcalas como tales en text; el resto, solo lo que dicen los documentos.
"""
RICH = os.environ.get("FICHA_RICH", "") in ("1", "true", "yes")  # models below Claude (DeepSeek…): add a top-quality works example made by Opus and a detailed style guide
RICH_EXAMPLE = ROOT / "tenders" / "fichas_compare" / "opus-pro" / "20705985"  # Ávila, works «pro» ficha written by Claude Opus 5.5 (Emilio liked it, 29-11)
RICH_PROMPT = """

=== GUÍA DE CALIDAD (OBLIGATORIA): cómo escribe nuestro mejor analista ===
Tu ficha se publica junto a otras escritas por nuestro mejor analista. Debe estar a su altura. Abajo tienes una ficha suya COMPLETA de otra obra
(Ávila, licitación 20705985) con las claves «obras», «pro» y «faq»: úsala como patrón de estructura, extensión, tono y detalle. NO copies sus datos: todo lo de tu ficha sale de los documentos de TU licitación.

1. EXTENSIÓN MÍNIMA (si los documentos lo permiten):
   - sections: what 5–8 filas; money 6–10; can 5–8; win una fila por criterio con sus puntos y cómo se reparten; when 5–8; risk 3–5 grupos con 2–4 filas cada uno; errors todas las contradicciones que veas.
   - pro.traps 7–10 (al menos 2 «rojo» y 1 «verde»); pro.envelopes todos los sobres con TODOS sus documentos; pro.memoria un objeto por cada criterio de juicio de valor, con 4–8 apartados; pro.exec.plan 6–7 hitos con fechas reales entre hoy y el cierre; partners 2–4 perfiles y el correo completo.
   - obras.trades 6–10 capítulos con importes y % si el presupuesto los da; obras.materials 6–10 productos con cantidades; faq 8–10.
2. CADA FRASE DICE ALGO CONCRETO: cifra, plazo, porcentaje, página. Prohibido el relleno («es importante revisar el pliego», «conviene estudiar bien la oferta»). Mal: «Hay penalidades por retraso». Bien: «0,60 € por cada 1.000 € de precio y día de retraso; a partir del 5 % del precio, el Ayuntamiento puede resolver el contrato (PCAP 24)».
3. CITAS: cada fila, trampa, documento del sobre, criterio, apartado y FAQ lleva su cita «CÓDIGO página» copiada de las marcas «--- [CÓDIGO p.N] ---». Si no encuentras la página, no inventes el dato.
4. VEREDICTO Y RESUMEN EJECUTIVO: verdict.text empieza por PARA QUIÉN es (tipo de empresa, clasificación, tamaño) y sigue con dónde se gana (puntos) y el riesgo principal, 4–6 frases. pro.exec.why da razones decisivas con números. go = «depende» si la respuesta cambia según la empresa.
5. «Dónde se decide»: explica qué criterios conseguirá casi todo el mundo (por ejemplo plazos o garantías con puntos máximos fáciles) y cuáles marcan la diferencia, con los puntos de cada uno.
6. TRAMPAS: cada una con el hecho del pliego + por qué cuesta dinero o excluye + qué hacer, en 1–2 frases. Busca en anexos y cláusulas finales: precio cerrado, sin revisión de precios, errores del proyecto a cargo del contratista, marcas sin «o equivalente», adelantar datos de un sobre en otro, plazos y garantías ofrecidos que luego son obligatorios, mano de obra publicada, visita, tramitación anticipada.
7. COHERENCIA (compruébalo antes de responder): los puntos de reglas.criteria suman 100 y coinciden con sections.win y con el gráfico; judgement_pts = suma de los criterios de juicio de valor; importes con y sin IVA cuadran; la fecha de cierre es la misma en ficha, reglas y plan; ninguna fecha del plan es posterior al cierre; las rutas de capacity coinciden con verdict y partners.
8. LENGUAJE: español de España, frases cortas, de tú en la ficha y de usted en el correo; explica las siglas la primera vez (UTE, PEM, LCSP, DEUC). Titular periodístico con verbo y cifra.
9. JSON: un único objeto válido y COMPLETO, sin comentarios, sin comas finales, comillas dobles, números sin separador de miles (7255862.55). Termina siempre de cerrar todas las llaves.
"""

PATRON = ROOT / "tenders" / "patron"  # master copy of the quality guides (mirrored in the anchor folder licitaciones-anclaje/10_PATRON_DEEPSEEK)
if (PATRON / "guia_calidad.md").exists():
    RICH_PROMPT = "\n\n" + (PATRON / "guia_calidad.md").read_text(encoding="utf-8").strip() + "\n"
RICH_FORMS = {  # one Opus ficha per «forma», to show what a top-quality «obras» block looks like (29-11 tests)
    "20934363": "FORMA 1 por oficio o partida (Elche: presupuesto por capítulos completo)",
    "20957958": "FORMA 2 por producto o material (Manzanares)",
    "21008166": "FORMA 4 tipo de obra, sostenibilidad y fondos UE (Gran Canaria, NextGenerationEU)",
    "20980211": "FORMA 5 tecnología dentro de la obra (puerto de Benalmádena)",
}
RICH_FORMS_PROMPT = """

=== LAS CINCO FORMAS DE LA SECCIÓN «obras»: reglas de calidad (OBLIGATORIAS) ===
FORMA 1, por oficio o partida (trades):
 - Copia los capítulos con su importe EXACTO de PEM tal como lo da el resumen de presupuesto o los totales de capítulo. Ordena de mayor a menor.
 - La suma de los "eur" no puede pasar del PEM. Si solo encuentras algunos capítulos, añade una fila «Resto de capítulos (…)» con PEM menos lo encontrado, estimate=true, y di en text qué incluye.
 - Nunca inventes un porcentaje sin importe: pct = eur / PEM x 100 con 2 decimales. Si no hay importe, eur=null y pct=null, estimate=true y explícalo.
FORMA 2, por producto o material (materials):
 - qty es cantidad + unidad copiada de las mediciones («1.250 m²», «6 ud», «49,335 m²»). Si no hay número, qty = «» (nunca solo la unidad).
 - spec: el requisito técnico literal más útil para el fabricante (clase, resistencia, eficiencia, RF, norma). brands: marcas literales del proyecto, con «o equivalente» si lo dice.
FORMA 3, por capacidad de la empresa (capacity):
 - classification: grupo, subgrupo y categoría exactos y en text qué significa con la horquilla anual de la categoría. classification_required según el pliego (y según el valor estimado: más de 500.000 € en obras = obligatoria para españolas).
 - routes: las tres vías (solo, UTE, subcontrata) coherentes con verdict y pro.partners. subcontracting: porcentaje máximo y condiciones con cita, o «El pliego no lo limita» si de verdad no lo dice.
FORMA 4, tipo de obra, sostenibilidad y fondos (kind):
 - funds.source solo si los documentos citan el programa (NextGenerationEU/PRTR, FEDER…); si no, «Fondos propios» o «No consta». Si hay fondos UE, explica DNSH, publicidad e hitos.
 - green: solo datos medibles del proyecto (calificación energética, kWp de fotovoltaica, ahorro, residuos), con cita.
FORMA 5, tecnología dentro de la obra (tech):
 - score según el PESO de la tecnología en el PEM: menos del 1 % → 10–20; 1–5 % → 20–35; 5–20 % → 40–60; más del 20 % → 60–80; obra casi toda tecnológica → 80–100. Sin tecnología → 0–10.
 - items: solo instalaciones de tecnología (red y cableado, BMS/KNX, CCTV, accesos, megafonía, audiovisuales, sensores). La fotovoltaica y la climatización son energía/instalaciones, no TI, salvo su control o monitorización.
 - text: qué puede ofrecer un integrador y a quién (a la constructora como subcontrata o en UTE), con los importes.
MEMORIA TÉCNICA (pro.memoria.limit): copia el límite literal (páginas, letra, formato). Si el pliego no lo dice, deja «» (cadena vacía), sin frases.
Ejemplos reales de la sección «obras» de nuestro mejor analista, una por forma (NO copies sus datos, son otras obras):
"""
if (PATRON / "cinco_formas.md").exists():
    RICH_FORMS_PROMPT = "\n\n" + (PATRON / "cinco_formas.md").read_text(encoding="utf-8").strip() + "\n"

OBRAS_HINT_WORDS = {  # page selection: words that make a page worth sending (lower case, no accents)
    "budget": r"resumen (general )?de(l)? presupuesto|presupuesto de ejecucion material|ejecucion material|resumen por capitulos|capitulo [0-9ivx]+|total capitulo|p\.?e\.?m\b|gastos generales|beneficio industrial",
    "capacity": r"clasificacion|grupo [a-k]\b|subgrupo|categoria [1-6]\b|solvencia|volumen anual de negocios|obras (de igual o similar|similares)|jefe de obra|subcontrat",
    "award": r"criterios? de adjudicacion|puntuacion|puntos|formula|oferta anormal|desproporcionad|mejoras",
    "funds": r"next ?generation|prtr|mrr|plan de recuperacion|feder|feader|fondos europeos|dnsh|danos significativos|etiquetado (verde|digital)",
    "green": r"calificacion energetica|certificado de eficiencia|demanda energetica|emisiones|co2|kwh|residuos de construccion|economia circular",
    "tech": r"domotic|bms\b|gestion tecnica|cableado estructurado|red de datos|wifi|fibra optica|videovigilancia|cctv|control de accesos|intrusion|megafonia|\bbim\b|sensor|telegestion|scada|knx|ict\b",
    "materials": r"o equivalente|marca|modelo|fabricante|ascensor|fotovolt|aerotermia|bomba de calor|aislamiento|carpinteria|luminaria|prefabricad|mezcla bituminosa|tuberia",
    "time": r"plazo de ejecucion|plazo de garantia|programa de trabajo|revision de precios|penalidad|visita",
}

AWARD_STRONG = r"criterios? de (adjudicacion|valoracion)|ponderacion|juicio de valor|xuizo de valor|cuantificables? (automaticamente|mediante formula)|\b[0-9]+(,[0-9]+)?\)? puntos\b(?! porcentua)"
CORE_NAME = r"anexo i\b|anexo 1\b|cuadro (resumen|de caracteristicas)|caratula|clausulas administrativas|\bpcap\b|administrativ"


# ---------- 1. which tenders ----------

def candidates(n):
    """Varied open tenders: every level of government, works / services / supplies, enough time to bid, with a PCAP."""
    url, picked, pages, per_type = S.FEED, [], 0, {}
    cap = max(1, math.ceil(n / 3))
    seen_buyers = set()
    vmin = float(os.environ.get("FICHA_MIN_VALUE") or 0)  # scale mode: every open tender from this amount up, no variety rule
    vmax = float("inf") if vmin else 20_000_000
    vmin = vmin or 40_000
    scale = bool(os.environ.get("FICHA_MIN_VALUE"))
    min_days = int(os.environ.get("FICHA_MIN_DAYS") or 10)
    while url and pages < (400 if scale else 25) and len(picked) < n:
        raw, _, _ = S.get(url); pages += 1
        root = ET.fromstring(raw)
        for entry in (e for e in root if S.local(e.tag) == "entry"):
            cfs = next((e for e in entry if S.local(e.tag) == "ContractFolderStatus"), None)
            if cfs is None or S.first(cfs, "ContractFolderStatusCode") != "PUB":
                continue
            eid = S.first(entry, "id").rsplit("/", 1)[-1]
            if (ROOT / "tenders" / "fichas" / eid / "ficha.json").exists():
                continue
            dl = S.first(cfs, "EndDate")[:10]
            if not dl or dl < (date.today() + timedelta(days=min_days)).isoformat():
                continue
            ds = S.docs_of(cfs)
            if "Legal" not in {d["kind"] for d in ds}:
                continue
            try:
                v = float(S.first(cfs, "TaxExclusiveAmount") or 0)
            except ValueError:
                v = 0
            if not vmin <= v <= vmax:
                continue
            tc, buyer = S.first(cfs, "TypeCode"), S.buyer_of(cfs)
            if not scale and (per_type.get(tc, 0) >= cap or buyer in seen_buyers):
                continue
            per_type[tc] = per_type.get(tc, 0) + 1
            seen_buyers.add(buyer)
            picked.append((eid, entry, cfs, ds))
            print("picked", eid, tc, round(v), buyer[:60], flush=True)
            if len(picked) >= n:
                break
        url = next((l.get("href") for l in root if S.local(l.tag) == "link" and l.get("rel") == "next"), None)
    return picked


AGG_FEED = "https://contrataciondelsectorpublico.gob.es/sindicacion/sindicacion_1044/PlataformasAgregadasSinMenores.atom"


BUDGET_END = [0.0]  # FICHA_COLLECT_MINUTES: stop looking after this long and go with what was found (the rest waits for the next run)


def over_budget():
    return bool(BUDGET_END[0]) and time.time() > BUDGET_END[0]


def by_ids_zips(want, months=int(os.environ.get("FICHA_ZIP_MONTHS") or 3)):
    """Latest entry of each wanted id from <feed>_YYYYMM.zip, newest month first; stops when all are found
    (an id found in a month keeps its newest entry of that month: later months were read before)."""
    import zipfile
    import urllib.request
    out, t0 = [], time.time()
    d = date.today().replace(day=1)
    yms = []
    for _ in range(months):
        yms.append(f"{d.year}{d.month:02d}")
        d = (d - timedelta(days=1)).replace(day=1)
    for feed in (S.FEED, AGG_FEED):
        for ym in yms:
            if not want or over_budget():
                break
            zurl = feed.replace(".atom", f"_{ym}.zip")
            try:
                with tempfile.TemporaryFile() as tmp:
                    with urllib.request.urlopen(urllib.request.Request(zurl, headers={"User-Agent": S.UA}), timeout=900) as r:
                        while True:
                            ch = r.read(1 << 20)
                            if not ch:
                                break
                            tmp.write(ch)
                    tmp.seek(0)
                    zf = zipfile.ZipFile(tmp)
                    best = {}
                    for m in (m for m in zf.namelist() if m.endswith(".atom")):
                        root = ET.fromstring(zf.read(m))
                        for entry in (e for e in root if S.local(e.tag) == "entry"):
                            eid = S.first(entry, "id").rsplit("/", 1)[-1]
                            if eid in want:
                                upd = S.first(entry, "updated")
                                if upd >= best.get(eid, ("",))[0]:
                                    best[eid] = (upd, entry)
            except Exception as e:  # noqa: BLE001  (the current month may not be zipped yet)
                print("zip", zurl.rsplit("/", 1)[-1], type(e).__name__, str(e)[:120], flush=True)
                continue
            for eid, (_, entry) in best.items():
                cfs = next((e for e in entry if S.local(e.tag) == "ContractFolderStatus"), None)
                if cfs is not None:
                    out.append((eid, entry, cfs, S.docs_of(cfs))); want.discard(eid)
            print(f"zip {feed.rsplit('/', 2)[-2]} {ym}: +{len(best)} ({len(want)} left, {time.time() - t0:.0f}s)", flush=True)
    return out


def by_ids(ids):
    """The feed entries of these ids: PLACSP profiles first, then the regional platforms (feed 1044).
    FICHA_ENTRIES=<file> reads them from a file written before by FICHA_COLLECT=<file> (one feed walk for many parallel jobs)."""
    want, found = set(ids), []
    if os.environ.get("FICHA_ENTRIES"):
        root = ET.parse(os.environ["FICHA_ENTRIES"]).getroot()
        for entry in root:
            eid = S.first(entry, "id").rsplit("/", 1)[-1]
            if eid in want:
                cfs = next(e for e in entry if S.local(e.tag) == "ContractFolderStatus")
                found.append((eid, entry, cfs, S.docs_of(cfs))); want.discard(eid)
    if want and os.environ.get("FICHA_ENTRY_URL"):
        # the entry each site build keeps for every open works tender (fetch_spain.py): seconds instead of hours of feed paging
        import urllib.request
        base, n0, t1 = os.environ["FICHA_ENTRY_URL"].rstrip("/"), len(found), time.time()
        for eid in sorted(want):
            try:
                with urllib.request.urlopen(urllib.request.Request(f"{base}/{eid}.xml", headers={"User-Agent": S.UA}), timeout=60) as r:
                    entry = ET.fromstring(r.read())
            except Exception:  # noqa: BLE001  (not kept yet: looked up in the feeds below)
                continue
            cfs = next((e for e in entry if S.local(e.tag) == "ContractFolderStatus"), None)
            if cfs is not None:
                found.append((eid, entry, cfs, S.docs_of(cfs))); want.discard(eid)
        print(f"kept entries: {len(found) - n0} found, {len(want)} left ({time.time() - t1:.0f}s)", flush=True)
    if not want or os.environ.get("FICHA_ENTRIES"):
        pass
    else:
        maxp = int(os.environ.get("FICHA_MAX_PAGES") or 25)  # recent pages: the latest state of tenders updated lately
        for feed in (S.FEED, AGG_FEED):
            url, pages = feed, 0
            t1 = time.time()
            while url and want and pages < maxp and not over_budget():
                try:
                    raw, _, _ = S.get(url); pages += 1
                except RuntimeError as e:  # official feed down (4-12: timeouts): go on with what was found
                    print("feed unreachable, skipped:", e, flush=True)
                    break
                root = ET.fromstring(raw)
                for entry in (e for e in root if S.local(e.tag) == "entry"):
                    eid = S.first(entry, "id").rsplit("/", 1)[-1]
                    if eid in want:
                        cfs = next((e for e in entry if S.local(e.tag) == "ContractFolderStatus"), None)
                        if cfs is not None:
                            found.append((eid, entry, cfs, S.docs_of(cfs))); want.discard(eid)
                url = next((l.get("href") for l in root if S.local(l.tag) == "link" and l.get("rel") == "next"), None)
                if pages % 5 == 0:
                    print(f"  page {pages}: {len(found)} found, {len(want)} left ({time.time() - t1:.0f}s, {len(raw) / 1e6:.1f} MB/page)", flush=True)
            print(f"feed {feed.rsplit('/', 2)[-2]}: {pages} pages, {len(found)} found ({time.time() - t1:.0f}s)", flush=True)
        if want:  # older ones: the monthly zips of each feed (every Atom page of the month), much faster than paging back
            found += by_ids_zips(want)
    if want:
        print(f"not found ({len(want)}):", ", ".join(sorted(want)[:50]))
    return found


# ---------- 2. documents -> text with page numbers ----------

def pdf_pages(data):
    with tempfile.TemporaryDirectory() as t:
        p = Path(t) / "d.pdf"
        p.write_bytes(data)
        out = subprocess.run(["pdftotext", "-layout", str(p), "-"], capture_output=True).stdout.decode("utf-8", "replace")
    pages = out.split("\f")
    if pages and not pages[-1].strip():
        pages = pages[:-1]
    return pages


def office_text(data):
    """.odt / .docx: plain text of the XML (no page numbers: cited as page 1)."""
    try:
        z = zipfile.ZipFile(io.BytesIO(data))
        name = "content.xml" if "content.xml" in z.namelist() else "word/document.xml" if "word/document.xml" in z.namelist() else None
        if not name:
            return None
        x = z.read(name).decode("utf-8", "replace")
        x = re.sub(r"</(text:p|w:p|text:h)>", "\n", x)
        return re.sub(r"[ \t]+", " ", re.sub(r"<[^>]+>", "", x)).strip()
    except Exception:  # noqa: BLE001
        return None


def read_doc(body):
    """-> list of (sub-name, [page texts]) for one downloaded file (a zip may hold several PDFs)."""
    if body[:4] == b"%PDF":
        return [("", pdf_pages(body))]
    if body[:2] == b"PK":
        t = office_text(body)
        if t is not None:
            return [("", [t])]
        res = []
        try:
            z = zipfile.ZipFile(io.BytesIO(body))
            for m in z.namelist()[:30]:
                b = z.read(m)
                if b[:4] == b"%PDF":
                    res.append((Path(m).name, pdf_pages(b)))
                elif m.lower().endswith((".odt", ".docx")):
                    t = office_text(b)
                    if t:
                        res.append((Path(m).name, [t]))
        except Exception:  # noqa: BLE001
            pass
        return res
    return []


def fetch(eid, entry, cfs, ds):
    """Download every document of the notice. Returns index (as tenders/fichas/<id>/index.json) and the text parts."""
    pp = next((e for e in cfs if S.local(e.tag) == "ProcurementProject"), cfs)
    idx = {"id": eid, "title": S.first(pp, "Name"), "buyer": S.buyer_of(cfs),
           "link": next((l.get("href") for l in entry if S.local(l.tag) == "link"), ""), "docs": []}
    parts, counters = [], {}
    for n, doc in enumerate(ds, 1):
        try:
            body, ctype, disp = S.get(doc["uri"])
        except RuntimeError:
            doc["error"] = "download failed"; idx["docs"].append(doc); continue
        ext = "pdf" if body[:4] == b"%PDF" else "zip" if body[:2] == b"PK" else "html" if b"<html" in body[:500].lower() else "bin"
        doc.update(file=f"{n:02d}_{doc['kind']}.{ext}", bytes=len(body), content_type=ctype, disposition=disp[:200])
        m = re.search(r'filename=(?:DOC\d{14})?([^;]+)', disp or "")
        if m and not doc.get("name"):
            doc["name"] = m.group(1).strip('" ')
        if body[:5] == b"<?xml" or "xml" in (ctype or ""):
            doc["type"] = "XML"; idx["docs"].append(doc); continue  # DEUC in xml: nothing to read
        for sub, pages in read_doc(body):
            base = CODE.get(doc["kind"], "ANX")
            counters[base] = counters.get(base, 0) + 1
            code = base if counters[base] == 1 else f"{base}{counters[base]}"
            if base == "ANX" and counters[base] == 1:
                code = "ANX"
            parts.append({"code": code, "file": doc["file"], "name": (doc.get("name") or "") + (f" › {sub}" if sub else ""), "pages": pages})
            doc.setdefault("codes", []).append(code)
            if sub == "" and ext == "pdf":
                doc["pages"] = len(pages)
        doc["type"] = {"pdf": "PDF", "zip": "ZIP"}.get(ext, ext.upper())
        idx["docs"].append(doc)
        print(eid, "doc", doc["file"], len(body), doc.get("codes"), flush=True)
    return idx, parts


def select_pages(parts, budget):
    """Token saver for long works projects: keep every page of the announcement, the PCAP and its annexes (requirements,
    criteria, money), then the pages of the rest (PPT, project: memoria, mediciones, presupuesto) that carry the facts the
    ficha needs (budget by chapters, classification, funds, technology, materials), best first, until the budget is used.
    Pages with almost no text (plans, covers) are skipped. -> {code: set(page numbers)}, and what was left out, per document."""
    keep, used, cand = {}, 0, []
    if sum(len(re.sub(r"[ \t]{2,}", " ", t)) for p in parts for t in p["pages"]) <= budget:  # small file: send it all
        return {p["code"]: set(range(1, len(p["pages"]) + 1)) for p in parts}, {}
    # short documents (1-3 pages: summary of the budget, cuadro de características, DEUC notes) always go whole: cheap and often the key numbers
    # the PCAP's own annexes («Anexo I al PCAP», cuadro de características, carátula) hold the criteria and points in many towns (4-12 check)
    core = [p for p in parts if p["code"].startswith(("PCAP", "ANU")) or len(p["pages"]) <= 3
            or re.search(CORE_NAME, obras_rules.norm(p.get("name", "")))]
    rest = [p for p in parts if p not in core]
    # pages with the award criteria / points / abnormal bids / solvency go first, then the rest in order: a long PCAP cut at
    # 60 % used to lose its criteria pages (4-12: 2 of 10 sample fichas invented criteria because of it)
    ordered = []
    for p in core:
        for i, t in enumerate(p["pages"], 1):
            n = len(re.sub(r"[ \t]{2,}", " ", t))
            if n < 150:
                continue
            tt = obras_rules.norm(t)
            pri = 0 if re.search(AWARD_STRONG, tt) else 1 if re.search(OBRAS_HINT_WORDS["capacity"], tt) else 2
            ordered.append((pri, p["code"], i, n))
    for pri, code, i, n in sorted(ordered, key=lambda x: x[0]):
        if used + n > budget * (0.75 if pri == 0 else 0.6):  # a huge PCAP never eats the whole budget: the rest competes below
            cand.append((20 if pri == 0 else 1, code, i, n))
            continue
        keep.setdefault(code, set()).add(i); used += n
    for p in rest:
        # a budget / mediciones document (most pages with «capítulo», «presupuesto»…, whatever the file is called)
        bud = sum(1 for t in p["pages"] if re.search(OBRAS_HINT_WORDS["budget"], obras_rules.norm(t)))
        budget_doc = len(p["pages"]) >= 8 and bud >= 0.3 * len(p["pages"]) or bool(re.search(r"presupuesto|medicion", obras_rules.norm(p.get("name", ""))))
        for i, t in enumerate(p["pages"], 1):
            tt = obras_rules.norm(t)
            n = len(re.sub(r"[ \t]{2,}", " ", t))
            if n < 200:
                continue
            sc = sum(6 if k == "budget" else 3 if k in ("capacity", "funds") else 2 if k in ("tech", "award", "green") else 1
                     for k, rx in OBRAS_HINT_WORDS.items() if re.search(rx, tt))
            if re.search(AWARD_STRONG, tt):
                sc += 10  # criteria and their points, wherever they are
            if re.search(r"resumen (general )?(de(l)? )?presupuesto|resumen por capitulos|resumen de capitulos|presupuesto de ejecucion material asciende", tt):
                sc += 12  # the one page with every chapter and its amount: the trades section depends on it (29-11 pilot: sent 0 of 197 budget pages)
            if budget_doc and i > len(p["pages"]) - 4:
                sc += 8  # the chapter summary is usually on the last pages of the budget document
            if i <= 3:  # first pages: index, object, summary of the project
                sc += 2
            if p["code"].startswith("PPT") and i <= 15:
                sc += 1
            if sc:
                cand.append((sc, p["code"], i, n))
    for sc, code, i, n in sorted(cand, key=lambda x: (-x[0], x[3])):
        if used + n > budget:
            continue
        keep.setdefault(code, set()).add(i); used += n
    skipped = {}
    for p in parts:
        k = keep.get(p["code"], set())
        if len(k) < len(p["pages"]):
            skipped[p["code"]] = (len(p["pages"]) - len(k), len(p["pages"]))
    return keep, skipped


def doc_block(parts):
    """All the text, page by page, inside the character budget. Anything left out is listed (never silently cut).
    With SMART, only the pages chosen by select_pages (each page keeps its real number, so citations stay right)."""
    if SMART:
        keep, skipped = select_pages(parts, min(SMART_CHARS, MAX_CHARS))
        out = []
        for p in sorted(parts, key=lambda p: (0 if p["code"].startswith("ANU") else 1 if p["code"].startswith("PCAP") else 2 if p["code"].startswith("ANX") else 3)):
            pages = sorted(keep.get(p["code"], ()))
            sk = skipped.get(p["code"])
            out.append(f'\n\n===== DOCUMENTO {p["code"]}: {p["name"]} ({len(p["pages"])} páginas'
                       + (f'; se incluyen {len(pages)}, el resto son planos, portadas o páginas sin datos para la ficha' if sk else '') + ') =====\n')
            for i in pages:
                t = re.sub(r"[ \t]{2,}", " ", p["pages"][i - 1]).strip()  # layout spaces cost tokens and say nothing
                out.append(f"\n--- [{p['code']} p.{i}] ---\n{t}")
        return "".join(out), [], {k: f"{v[1] - v[0]} de {v[1]} páginas" for k, v in skipped.items()}
    order = sorted(parts, key=lambda p: (0 if p["code"].startswith("PCAP") else 1 if p["code"].startswith("ANX") else 2 if p["code"].startswith("PPT") else 3))
    left, out, cut = MAX_CHARS, [], []
    for p in order:
        head = f'\n\n===== DOCUMENTO {p["code"]}: {p["name"]} ({len(p["pages"])} páginas) =====\n'
        out.append(head)
        for i, t in enumerate(p["pages"], 1):
            t = re.sub(r"[ \t]{3,}", "  ", t).strip()
            if len(t) > left:
                cut.append(f'{p["code"]} desde la página {i} de {len(p["pages"])}')
                out.append(f"\n[… resto de {p['code']} no incluido por tamaño …]\n")
                break
            out.append(f"\n--- [{p['code']} p.{i}] ---\n{t}")
            left -= len(t) + 20
    return "".join(out), cut, {}


# ---------- 3. the model ----------

def system_prompt():
    ex_f = json.loads((EXAMPLE / "ficha.json").read_text(encoding="utf-8"))
    ex_r = (EXAMPLE / "reglas.json").read_text(encoding="utf-8")
    reglas_md = (ROOT / "tenders" / "diagnostico" / "REGLAS.md").read_text(encoding="utf-8")
    for k in ("files",):
        ex_f.pop(k, None)
    return f"""Eres un consultor experto en contratación pública española (LCSP 9/2017) que trabaja para Ullswater Investments.
Lees TODOS los documentos oficiales de una licitación (anuncio, pliego administrativo PCAP, pliego técnico PPT, anexos) y escribes:
1) la «ficha» que publicamos en la web y en PDF, para que el gerente de una pyme entienda en 3 minutos si le interesa y qué necesita;
2) la «hoja de reglas del diagnóstico» que usa nuestra calculadora gratuita «¿puedes ganar esta licitación?».

Responde SOLO con un objeto JSON válido (sin texto antes ni después, sin ```): {{"ficha": {{...}}, "reglas": {{...}}}}

REGLAS DE CONTENIDO (obligatorias)
- Copia importes, porcentajes, plazos y fechas EXACTOS de los pliegos. No inventes nada. Si un dato no aparece, dilo («El pliego no lo indica») y no lo supongas.
- Cada dato lleva su cita: el código del documento tal como aparece en las marcas «--- [CÓDIGO p.N] ---» y la página. En la ficha, formato «PCAP 12», «ANX 3–5», varias separadas por « · » (ej. «PCAP 9 · ANX 22»). En las reglas, formato «PCAP p.12».
- Lenguaje sencillo, frases cortas, sin jerga. Explica las siglas la primera vez. Español de España.
- La estructura experta de la ficha debe cubrir siempre (aunque sea para decir «No procede»): objeto y lotes, presupuesto base y valor estimado, IVA, duración y prórrogas, revisión de precios, modificaciones previstas, subrogación de personal (con número de trabajadores y coste si lo dan), solvencia económica y técnica (con cifras y cómo se acredita), clasificación si se exige o admite, habilitaciones, criterios de adjudicación separando los automáticos (fórmula) de los de juicio de valor con sus puntos y umbrales, fórmula del precio, baja anormal o temeraria, desempate, garantía provisional y definitiva, sobres y forma de presentación, plazo para preguntas, penalidades, forma de pago, condiciones especiales de ejecución, subcontratación, riesgos y recurso especial (art. 44 LCSP, si procede por importe).
- Si encuentras contradicciones entre documentos, ponlas en la sección «errors» y en reglas.known_issues.
- El veredicto («verdict») es nuestra lectura honesta: para qué tipo de empresa es buena oportunidad, dificultad y dónde se gana. opportunity y difficulty valen «alta», «media» o «baja».
- Nada de datos personales (nombres de técnicos o firmantes) ni nombres de empresas competidoras.

ESTRUCTURA DE LA FICHA: la misma que el ejemplo de abajo (licitación 20957771), con estas claves:
- id, ref (expediente), title (título claro en lenguaje sencillo), title_official (literal), buyer, unit, place («Ciudad (Comunidad)»), deadline («AAAA-MM-DD»), deadline_time («HH:MM»), questions_until (o null), published.
- headline (titular periodístico de menos de 70 caracteres) y headline_em (un trozo literal del headline que se resalta), lede (1–2 frases), crumbs («Licitaciones › España › <nivel en plural> › <Comunidad>»).
- docs: un objeto por código de documento citado → {{"label": nombre claro del documento}}.
- tags: exactamente las 10 claves del ejemplo (level, where, contract, sector, size, deadline, procedure, funds, lots, award), con valores cortos como en el ejemplo.
- verdict, summary (4–6 frases), max_lots_per_bidder (número; si no hay límite, el número de lotes).
- sections: en este orden y con estas key: what, lots, money, can, win, when, risk, errors.
  · items = lista de [etiqueta, texto, cita].
  · lots.lots = lista de {{"n", "label" (qué incluye, corto), "fee" (importe sin IVA, número), "months" (si se sabe), "works" (solo si es dirección de obra: importe de la obra)}}. Si no hay lotes, un único lote n=1 con el importe total. lots.note y lots.cite.
  · win.criteria = lista de {{"name", "pts" (número), "kind" («fórmula» o «juicio de valor»), "how" (cómo se reparten los puntos, con umbrales)}} que sume el total del pliego (normalmente 100). win.cite, win.items (juicio de valor, baja anormal, desempate…), win.insight (dónde se decide la adjudicación, 1–2 frases).
  · risk.groups = lista de {{"h", "items"}} (cobro, penalidades, obligaciones, personal…).
  · errors.items (puede estar vacío) y errors.advice.

ESTRUCTURA DE LAS REGLAS: sigue exactamente REGLAS.md y el ejemplo. Solo puedes usar los «kind» que existen:
requirements.kind ∈ number_vs_lot | number_min | yesno | roles_vs_lot; criteria.kind ∈ price | role_excess | choice | judgement;
abnormal.kind ∈ below_mean_pp | (el más parecido del ejemplo). Los puntos de criteria deben sumar 100, judgement_pts = suma de los de juicio de valor,
lots[].budget sin IVA y que cuadre con la ficha, deadline igual que en la ficha. Si un criterio no encaja en ningún kind, usa «choice» con opciones razonables o «judgement» y explícalo en note.

=== REGLAS.md ===
{reglas_md}

=== EJEMPLO: ficha.json de la licitación 20957771 ===
{json.dumps(ex_f, ensure_ascii=False, indent=1)}

=== EJEMPLO: reglas.json de la licitación 20957771 ===
{ex_r}
""" + (TI_PROMPT if TI else "") + (OBRAS_PROMPT if OBRAS else "") + (PRO_PROMPT if PRO else "") + (rich_block() if RICH else "") + deepseek_guide()


def deepseek_guide():
    """Works fichas written by DeepSeek: add the short guide Sonnet wrote from DeepSeek's own failures (tenders/patron/guia_deepseek_prompt.md).
    FICHA_DEEPSEEK_GUIDE=no leaves it out (to measure the difference)."""
    g = PATRON / "guia_deepseek_prompt.md"
    if OBRAS and "deepseek" in MODEL.lower() and os.environ.get("FICHA_DEEPSEEK_GUIDE", "yes") != "no" and g.exists():
        return "\n\n" + g.read_text(encoding="utf-8").strip() + "\n"
    return ""


def tidy_obras(f):
    """Arithmetic the program does better than any model (5-12, DeepSeek review): trade % from amount / PEM, the amount from
    the % when only the % is given, the technology score inside the band of its weight in the PEM, and «limit» of the
    technical report literal or empty. Returns the list of fixes, kept in ai_usage.json."""
    fixes = []
    o = f.get("obras") if isinstance(f.get("obras"), dict) else None
    pem = ficha_review.num((o or {}).get("pem"))
    if o and pem:
        for t in o.get("trades") or []:
            eur, pct = ficha_review.num(t.get("eur")), ficha_review.num(t.get("pct"))
            if eur is None and pct is not None:
                t["eur"], t["estimate"] = round(pem * pct / 100, 2), True
                fixes.append(f"importe de «{str(t.get('label', ''))[:30]}» calculado del %")
            elif eur is not None and (pct is None or abs(pct - 100 * eur / pem) > 1.5):
                t["pct"] = round(100 * eur / pem, 1)
                fixes.append(f"% de «{str(t.get('label', ''))[:30]}» recalculado")
        tech = o.get("tech") if isinstance(o.get("tech"), dict) else None
        sc = ficha_review.num((tech or {}).get("score"))
        if tech and sc is not None:
            w = sum(ficha_review.num(i.get("eur")) or 0 for i in tech.get("items") or []) / pem
            if w == 0 and tech.get("items"):
                w = 0.005
            lo, hi = next(((lo, hi) for a, b, lo, hi in ficha_review.TECH_BANDS if (w == 0 and a == b == 0) or (a < w <= b)), (0, 100))
            if not lo - 5 <= sc <= hi + 5:  # the reviewer's own tolerance: only scores it would fail are moved
                tech["score"] = lo if sc < lo else hi
                fixes.append(f"tecnología {sc:.0f} → {tech['score']} (peso {100 * w:.1f} % del PEM)")
        for m in o.get("materials") or []:  # «m²» without a number says nothing: the prompt asks for «» then
            q = str(m.get("qty") or "").strip()
            if q and not re.search(r"\d", q):
                m["qty"] = ""
                fixes.append(f"cantidad sin número de «{str(m.get('label', ''))[:30]}» → vacía")
    for m in ((f.get("pro") or {}).get("memoria") or []) if isinstance(f.get("pro"), dict) else []:
        lim = str(m.get("limit") or "").strip()
        if lim and not re.search(r"\d", lim):
            m["limit"] = ""
            fixes.append("límite de la memoria sin cifra → vacío")
    return fixes


def rich_block():
    same = "20705985" in os.environ.get("FICHA_IDS", "")  # writing Ávila itself: show neither its ficha nor its rules
    ex = json.loads((RICH_EXAMPLE / "ficha.json").read_text(encoding="utf-8")) if not same else {}
    for k in ("files", "pages_selected", "reviewed", "updated"):
        ex.pop(k, None)
    skip = set(re.split(r"[,\s]+", os.environ.get("FICHA_IDS", "")))  # never show the model a ficha of the tender it is writing
    forms = ""
    for eid, what in RICH_FORMS.items():
        fp = ROOT / "tenders" / "fichas" / eid / "ficha.json"
        if eid not in skip and fp.exists():
            ob = json.loads(fp.read_text(encoding="utf-8")).get("obras")
            if ob:
                forms += f"\n--- {what} ---\n" + json.dumps(ob, ensure_ascii=False) + "\n"
    guide = (PATRON / "guia_correctiva.md").read_text(encoding="utf-8") if OBRAS and (PATRON / "guia_correctiva.md").exists() else ""
    if guide:  # 5-12: the corrective guide built from 20 DeepSeek vs Sonnet pairs, so new fichas avoid the same errors
        guide = "\n=== GUÍA CORRECTIVA (errores que cometiste antes en fichas de obras: NO los repitas) ===\n" + guide + "\n"
    return (RICH_PROMPT + guide + (RICH_FORMS_PROMPT + forms if OBRAS else "") + "\n=== FICHA DE CALIDAD MÁXIMA (obra de Ávila 20705985, mismo formato que debes devolver en «ficha») ===\n"
            + json.dumps(ex, ensure_ascii=False, indent=1)
            + ("" if same else "\n\n=== SUS REGLAS (reglas.json de Ávila 20705985) ===\n" + (RICH_EXAMPLE / "reglas.json").read_text(encoding="utf-8")))


def price(usage):
    if FLUENCE_A:
        pin, pout, pc = FLUENCE_A_PRICES.get(MODEL, FLUENCE_A_PRICES["anthropic/claude-sonnet-5.5"])
        c = usage.get("cache_read_input_tokens", 0)
        return round(((usage.get("input_tokens", 0) + usage.get("cache_creation_input_tokens", 0)) * pin + c * pc + usage.get("output_tokens", 0) * pout) / 1e6, 4)
    if FLUENCE:  # Fluence prices vary by route: FLUENCE_PRICES="in,out,cache" ($/M) for the estimate; the real spend is on the Fluence panel (Uso)
        dflt = "0.30,1.20,0.03" if "deepseek" in MODEL else "0,0,0"  # DeepSeek V4.1 Flash list price, rough ($/M): a ceiling, Fluence is cheaper
        pin, pout, pc = (float(x) for x in os.environ.get("FLUENCE_PRICES", dflt).split(","))
        c = usage.get("cache_read_input_tokens", 0)
        est = round(((usage.get("input_tokens", 0) - c) * pin + c * pc + usage.get("output_tokens", 0) * pout) / 1e6, 4)
        rep = usage.get("usd_reported")
        if rep and est and rep > 3 * est + 0.05:  # 30-11: one ficha came back as 32.86 $ for 226k+43k DeepSeek tokens and stopped the queue
            print(f"reported cost {rep} $ is not credible for these tokens (list price {est} $): using {est}", flush=True)
            return est
        return round(rep, 4) if rep else est
    if MODEL.startswith("kimi"):  # Moonshot list price, $ per million tokens (override with KIMI_PRICES="in,out,cache")
        pin, pout, pc = (float(x) for x in os.environ.get("KIMI_PRICES", "2.00,10.00,0.20").split(","))
        c = usage.get("cache_read_input_tokens", 0)
        return round(((usage.get("input_tokens", 0) - c) * pin + c * pc + usage.get("output_tokens", 0) * pout) / 1e6, 4)
    if MODEL.startswith("@cf/"):  # Workers AI: free daily allowance, then ~0.27 $/M input and 0.85 $/M output (llama-4-scout)
        return round((usage.get("input_tokens", 0) * 0.27 + usage.get("output_tokens", 0) * 0.85) / 1e6, 4)
    if "usd_calls" in usage:  # priced call by call (long-context tiers)
        return round(usage["usd_calls"] / (2 if BATCH else 1), 4)
    pin, pout, pcache = PRICES.get(MODEL, PRICES["claude-opus-5-5"])
    u = usage
    usd = (u["input_tokens"] * pin + u["cache_creation_input_tokens"] * pin * 1.25 + u["cache_read_input_tokens"] * pcache + u["output_tokens"] * pout) / 1e6
    if BATCH:
        usd /= 2
    return round(usd, 4)


def call_batch(client, params, usage):
    """One request through the Message Batches API (50 % off). Each tender runs in its own thread, so many wait in parallel."""
    import uuid
    b = client.messages.batches.create(requests=[{"custom_id": "f-" + uuid.uuid4().hex[:20], "params": params}])
    t0 = time.time()
    while True:
        time.sleep(30)
        try:
            b = client.messages.batches.retrieve(b.id)
        except Exception as e:  # noqa: BLE001
            print("batch poll retry", type(e).__name__, flush=True)
            continue
        if b.processing_status == "ended":
            break
        if time.time() - t0 > 5 * 3600:
            client.messages.batches.cancel(b.id)
            raise RuntimeError("batch took more than 5 h")
    for r in client.messages.batches.results(b.id):
        if r.result.type != "succeeded":
            raise RuntimeError(f"batch {r.result.type}: {str(getattr(r.result, 'error', ''))[:200]}")
        usage["batch_seconds"] = usage.get("batch_seconds", 0) + int(time.time() - t0)
        return r.result.message
    raise RuntimeError("batch without results")


def call_cf(system, messages, usage):
    """Cloudflare Workers AI (free tier) through the REST API, same prompts."""
    import urllib.request
    import urllib.error
    url, key = os.environ["COMPARE_URL"], os.environ["COMPARE_KEY"]
    flat = [{"role": "system", "content": system}] + [
        {"role": m["role"], "content": m["content"] if isinstance(m["content"], str) else "".join(b["text"] for b in m["content"])} for m in messages]
    body = json.dumps({"model": MODEL, "messages": flat, "max_tokens": 16000}).encode()
    for attempt in range(3):
        try:
            req = urllib.request.Request(url, data=body, headers={"x-key": key, "Content-Type": "application/json", "User-Agent": "ullswater-fichas"})
            text, u = [], {}
            with urllib.request.urlopen(req, timeout=1800) as r:
                for line in r:
                    line = line.decode("utf-8", "replace").strip()
                    if not line.startswith("data:") or line[5:].strip() == "[DONE]":
                        continue
                    try:
                        ev = json.loads(line[5:])
                    except ValueError:
                        continue
                    piece = ev.get("response")
                    text.append("" if piece is None else str(piece))
                    u = ev.get("usage") or u
            j = {"result": {"response": "".join(text), "usage": u}}
            break
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:400]
            print("workers ai error", e.code, msg, flush=True)
            if attempt == 2 or e.code in (400, 401, 403):
                raise RuntimeError(f"Workers AI {e.code}: {msg}")
            time.sleep(30)
    res = j.get("result") or {}
    u = res.get("usage") or {}
    usage["input_tokens"] = usage.get("input_tokens", 0) + (u.get("prompt_tokens") or 0)
    usage["output_tokens"] = usage.get("output_tokens", 0) + (u.get("completion_tokens") or 0)
    usage["calls"] = usage.get("calls", 0) + 1
    out = res.get("response")
    if not isinstance(out, str):
        out = json.dumps(out, ensure_ascii=False) if out is not None else ""
    return out, "end"


def oa_conf():
    """(name, key, base URL, model id, max output tokens) of the OpenAI-compatible provider: Fluence Inference or Kimi."""
    if FLUENCE:
        return ("fluence", os.environ.get("FLUENCE_API_KEY", "").strip(), os.environ.get("FLUENCE_BASE_URL", "https://api.fluence.cloud/v1"),
                MODEL.split(":", 1)[1], int(os.environ.get("FLUENCE_MAX_TOKENS") or "64000"))
    return ("kimi", os.environ.get("KIMI_API_KEY", "").strip(), os.environ.get("KIMI_BASE_URL", "https://api.moonshot.ai/v1"),
            MODEL, int(os.environ.get("KIMI_MAX_TOKENS", "32000")))


def call_kimi(system, messages, usage):
    """Kimi (Moonshot AI) or Fluence Inference through the OpenAI-compatible API, same prompts. Streamed so long answers do not time out."""
    import urllib.request
    import urllib.error
    name, key, base, model_id, max_out = oa_conf()
    flat = [{"role": "system", "content": system}] + [
        {"role": m["role"], "content": m["content"] if isinstance(m["content"], str) else "".join(b["text"] for b in m["content"])} for m in messages]
    req_body = {"model": model_id, "messages": flat, "max_tokens": max_out, "stream": True, "stream_options": {"include_usage": True}}
    if "kimi" in model_id.lower() and os.environ.get("KIMI_THINKING", "no") != "yes":
        req_body["thinking"] = {"type": "disabled"}  # Kimi K3 thinks by default and the thinking ate the whole answer (29-11 test: empty JSON, stop=length)
    req_body.update(json.loads(os.environ.get("OA_EXTRA") or "{}"))
    body = json.dumps(req_body).encode()
    for attempt in range(8):
        try:
            req = urllib.request.Request(base + "/chat/completions", data=body, headers={"Authorization": "Bearer " + key, "Content-Type": "application/json"})
            text, u, stop = [], {}, "end"
            with urllib.request.urlopen(req, timeout=1800) as r:
                for line in r:
                    line = line.decode("utf-8", "replace").strip()
                    if not line.startswith("data:") or line == "data: [DONE]":
                        continue
                    ev = json.loads(line[5:])
                    for ch in ev.get("choices") or []:
                        piece = (ch.get("delta") or {}).get("content")
                        if piece:
                            text.append(str(piece))
                        rc = (ch.get("delta") or {}).get("reasoning_content") or (ch.get("delta") or {}).get("reasoning")
                        if rc:
                            usage["reasoning_chars"] = usage.get("reasoning_chars", 0) + len(str(rc))
                        if ch.get("finish_reason"):
                            stop = ch["finish_reason"]
                            u = ch.get("usage") or u
                    u = ev.get("usage") or u
            break
        except urllib.error.HTTPError as e:
            msg = e.read()[:300].decode("utf-8", "replace")
            print(name, "http", e.code, msg, flush=True)
            if "protection_" in msg and attempt < 7:
                # Fluence's security check timed out (400 protection_unavailable, 29-11) or was full (429 protection_capacity, 30-11): wait and ask again
                print(name, "protection busy, retry", attempt + 1, flush=True)
                usage["protection_retries"] = usage.get("protection_retries", 0) + 1
                time.sleep(90 * (attempt + 1))
                continue
            if e.code in (400, 401, 402, 403, 404) or attempt >= 3:
                raise RuntimeError(f"{name} {e.code}: {msg}")
            time.sleep(30 * (attempt + 1))
        except Exception as e:  # noqa: BLE001
            print(name, "retry", attempt, type(e).__name__, str(e)[:200], flush=True)
            if attempt >= 3:
                raise
            time.sleep(30 * (attempt + 1))
    usage["input_tokens"] = usage.get("input_tokens", 0) + (u.get("prompt_tokens") or 0)
    usage["cache_read_input_tokens"] = usage.get("cache_read_input_tokens", 0) + (u.get("cached_tokens") or (u.get("prompt_tokens_details") or {}).get("cached_tokens") or 0)
    usage["output_tokens"] = usage.get("output_tokens", 0) + (u.get("completion_tokens") or 0)
    usage["calls"] = usage.get("calls", 0) + 1
    if u.get("cost") is not None:  # some OpenAI-compatible routers report the charged amount
        usage["usd_reported"] = round(usage.get("usd_reported", 0) + float(u.get("cost") or 0), 6)
    print(name, "answer:", len("".join(text)), "characters, stop =", stop, "usage =", u, "reasoning chars =", usage.get("reasoning_chars", 0), flush=True)
    return "".join(text), ("max_tokens" if stop == "length" else stop)


def call_fluence(client, system, messages, usage):
    """Fluence's Anthropic-compatible /v1/messages. No batch, no beta headers, at most 20,000 output tokens per answer:
    when an answer is cut, ask the model to go on and glue the pieces together."""
    sysb = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
    msgs, pieces, stop = list(messages), [], "end_turn"
    for part in range(int(os.environ.get("FLUENCE_PARTS", "4"))):
        for attempt in range(8):  # Fluence answers 429 «at capacity» in bursts: wait longer before giving up (4-12)
            try:
                kw = dict(model=MODEL, max_tokens=int(os.environ.get("FLUENCE_MAX_TOKENS") or "20000"), system=sysb, messages=msgs)
                if os.environ.get("FLUENCE_EFFORT", "yes") == "yes":
                    kw["extra_body"] = {"output_config": {"effort": EFFORT}}
                msg = client.messages.create(**kw)
                break
            except Exception as e:  # noqa: BLE001
                print("fluence retry", attempt, type(e).__name__, str(e)[:300], flush=True)
                if attempt == 7:
                    raise
                time.sleep(min(300, 30 * (attempt + 1)))
        u = msg.usage
        for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
            usage[k] = usage.get(k, 0) + (getattr(u, k, 0) or 0)
        usage["calls"] = usage.get("calls", 0) + 1
        if msg.stop_reason == "refusal":
            raise RuntimeError("refusal")
        piece = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
        pieces.append(piece)
        stop = msg.stop_reason
        if stop != "max_tokens":
            break
        usage["fluence_continued"] = usage.get("fluence_continued", 0) + 1
        msgs = list(messages) + [{"role": "assistant", "content": "".join(pieces)},
                                 {"role": "user", "content": "Tu respuesta se cortó. Continúa EXACTAMENTE desde el último carácter, sin repetir nada ni añadir comentarios."}]
    text = "".join(pieces)
    if stop != "max_tokens" and '"reglas"' not in text and text.rstrip().endswith("}"):
        # after a continuation Sonnet sometimes closes the JSON once the ficha is done and forgets «reglas» (4-12: 2 of 6): ask for it alone
        usage["fluence_reglas_asked"] = usage.get("fluence_reglas_asked", 0) + 1
        msgs = list(messages) + [{"role": "assistant", "content": text},
                                 {"role": "user", "content": "Falta la clave «reglas». Escribe SOLO el objeto JSON de «reglas» (empieza por { y termina por }), sin repetir la ficha ni añadir comentarios."}]
        try:
            msg = client.messages.create(model=MODEL, max_tokens=12000, system=sysb, messages=msgs)
            u = msg.usage
            for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
                usage[k] = usage.get(k, 0) + (getattr(u, k, 0) or 0)
            r = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text").strip()
            r = re.sub(r"^```(?:json)?\s*|\s*```$", "", r)
            a, b = r.find("{"), r.rfind("}")
            if a >= 0 and b > a:
                text = text.rstrip()[:-1] + ',"reglas":' + r[a:b + 1] + "}"
        except Exception as e:  # noqa: BLE001
            print("fluence reglas", type(e).__name__, str(e)[:200], flush=True)
    return text, stop


def call_oa_parts(system, messages, usage):
    """OpenAI-compatible Fluence models (DeepSeek…): when the answer is cut by the output limit, ask to go on and glue the pieces."""
    msgs, text, stop = list(messages), "", "end"
    for _ in range(int(os.environ.get("FLUENCE_PARTS", "8"))):
        piece, stop = call_kimi(system, msgs, usage)
        text = glue(text, piece)
        if stop != "max_tokens":
            break
        usage["fluence_continued"] = usage.get("fluence_continued", 0) + 1
        msgs = list(messages) + [{"role": "assistant", "content": text},
                                 {"role": "user", "content": "Tu respuesta se cortó. Sigue con el mismo JSON: empieza repitiendo LITERALMENTE los últimos 80 caracteres que escribiste "
                                  "(para que yo pueda empalmar) y continúa desde ahí, sin comentarios ni ``` ni empezar de nuevo."}]
    return text, stop


def glue(text, piece):
    """Join a continuation to the text so far: the model was asked to repeat the last characters, so find the overlap and cut it."""
    if not text:
        return piece
    piece = re.sub(r"^\s*```(?:json)?\s*", "", piece)
    tail = text[-400:]
    for n in range(min(len(tail), len(piece), 300), 11, -1):  # longest suffix of text that starts the new piece
        if tail.endswith(piece[:n]):
            return text + piece[n:]
    k = piece[:40]
    i = tail.rfind(k) if len(k) >= 12 else -1  # the repeat starts a bit earlier than the cut
    if i >= 0:
        return text[:len(text) - len(tail) + i] + piece
    return text + piece


def call(client, system, messages, usage):
    if FLUENCE:
        return call_oa_parts(system, messages, usage)
    if FLUENCE_A:
        return call_fluence(client, system, messages, usage)
    if FLUENCE or MODEL.startswith("kimi"):
        return call_kimi(system, messages, usage)
    if MODEL.startswith("@cf/"):
        return call_cf(system, messages, usage)
    params = dict(model=MODEL, max_tokens=64000, output_config={"effort": EFFORT},
                  system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}], messages=messages)
    for attempt in range(4):
        if BATCH:
            msg = call_batch(client, params, usage)
            break
        try:
            try:
                with client.beta.messages.stream(betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params) as st:
                    msg = st.get_final_message()
            except TypeError:  # older SDK without fallbacks
                with client.messages.stream(**params) as st:
                    msg = st.get_final_message()
            break
        except Exception as e:  # noqa: BLE001
            print("api retry", attempt, type(e).__name__, str(e)[:200], flush=True)
            if attempt == 3:
                raise
            time.sleep(20 * (attempt + 1))
    u = msg.usage
    for k in ("input_tokens", "output_tokens", "cache_creation_input_tokens", "cache_read_input_tokens"):
        usage[k] = usage.get(k, 0) + (getattr(u, k, 0) or 0)
    usage["calls"] = usage.get("calls", 0) + 1
    pin, pout, pcache = PRICES.get(MODEL, PRICES["claude-opus-5-5"])
    g = lambda k: getattr(u, k, 0) or 0  # noqa: E731
    prompt = g("input_tokens") + g("cache_creation_input_tokens") + g("cache_read_input_tokens")
    lim, mult = LONG.get(MODEL, (10**12, 1))
    m = mult if prompt > lim else 1
    usage["usd_calls"] = usage.get("usd_calls", 0) + m * (g("input_tokens") * pin + g("cache_creation_input_tokens") * pin * 1.25
                                                          + g("cache_read_input_tokens") * pcache + g("output_tokens") * pout) / 1e6
    if msg.stop_reason == "refusal":
        raise RuntimeError("refusal")
    text = "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")
    return text, msg.stop_reason


def parse(text):
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    a, b = t.find("{"), t.rfind("}")
    try:
        return json.loads(t[a:b + 1])
    except json.JSONDecodeError:
        if not (FLUENCE or FLUENCE_A or MODEL.startswith("kimi")):
            raise
        try:  # cheaper models sometimes drop a quote or a brace: repair, and keep it only if nothing is lost
            import json_repair
        except ImportError:
            raise
        j = json_repair.loads(t[a:b + 1])
        if isinstance(j, dict) and isinstance(j.get("ficha"), dict) and "reglas" not in j and isinstance(j["ficha"].get("reglas"), dict):
            j["reglas"] = j["ficha"].pop("reglas")  # a brace missing before «reglas» puts it inside the ficha (DeepSeek 29-11)
        if not (isinstance(j, dict) and isinstance(j.get("ficha"), dict) and j.get("reglas")):
            raise
        print("JSON repaired (json_repair)", flush=True)
        j["_repaired"] = True
        return j


# ---------- 4. checks ----------

def finish_ficha(f, eid, idx, entry, cfs, parts, cut):
    f["id"] = eid
    f["reviewed"] = date.today().isoformat()
    f["official_url"] = idx["link"] or f.get("official_url", "")
    f["updated"] = S.first(entry, "updated")[:10]
    try:  # the model sometimes writes it as dd/mm/yyyy or leaves it empty: the feed has the real date
        date.fromisoformat(f.get("published") or "")
    except ValueError:
        iss = sorted(x.text[:10] for x in cfs.iter() if S.local(x.tag) == "IssueDate" and x.text and re.match(r"\d{4}-\d{2}-\d{2}", x.text))
        f["published"] = iss[0] if iss else f["updated"]
    file_of = {p["code"]: p for p in parts}
    docs = {}
    for k, v in (f.get("docs") or {}).items():
        if k in file_of:
            docs[k] = {"label": v.get("label", k) if isinstance(v, dict) else str(v), "file": file_of[k]["file"], "pages": len(file_of[k]["pages"])}
    for k, p in file_of.items():  # every document read, even if never cited
        docs.setdefault(k, {"label": p["name"] or k, "file": p["file"], "pages": len(p["pages"])})
    f["docs"] = docs
    lab = {}
    for k, d in docs.items():
        lab.setdefault(d["file"], d["label"])
    f["files"] = [{"name": lab.get(x.get("file"), x.get("name") or x.get("file")), "file": x.get("file"), "type": x.get("type", ""),
                   "pages": x.get("pages"), "bytes": x.get("bytes", 0)} for x in idx["docs"] if x.get("file")]
    if cut:
        f["not_read"] = cut
    if TI and isinstance(f.get("ti"), dict):
        pp = next((e for e in cfs if S.local(e.tag) == "ProcurementProject"), cfs)
        cpvs = list(dict.fromkeys((e.text or "").strip()[:8] for e in S.deep(pp, "ItemClassificationCode") if (e.text or "").strip()))
        vals = []
        for n in ("TaxExclusiveAmount", "EstimatedOverallContractAmount"):
            try:
                vals.append(float(S.first(pp, n) or 0))
            except ValueError:
                pass
        ti_rules.adjust(f["ti"], S.first(pp, "Name") or f.get("title_official") or f.get("title"), cpvs, max(vals or [0]) or None)
    return f


def check_ficha(f, idx):
    errs = []
    keys = {s.get("key") for s in f.get("sections", [])}
    for k in ("what", "lots", "money", "can", "win", "when", "risk"):
        if k not in keys:
            errs.append(f"falta la sección {k}")
    if len(f.get("tags") or {}) != 10:
        errs.append("tags debe tener exactamente 10 claves")
    if (f.get("verdict") or {}).get("opportunity") not in ("alta", "media", "baja") or (f.get("verdict") or {}).get("difficulty") not in ("alta", "media", "baja"):
        errs.append("verdict.opportunity y verdict.difficulty deben ser alta, media o baja")
    for k in ("deadline", "published"):
        try:
            date.fromisoformat(f.get(k) or "")
        except ValueError:
            errs.append(f"{k} no es una fecha AAAA-MM-DD")
    if TI:
        t = f.get("ti")
        if not isinstance(t, dict) or not isinstance(t.get("score"), (int, float)) or not isinstance(t.get("buys"), list):
            errs.append("falta la sección ti (score numérico y buys como lista)")
        else:
            t["cats"] = [c for c in (t.get("cats") or []) if c in TI_CATS]
        fq = f.get("faq")
        if not isinstance(fq, list) or len(fq) < 4 or not all(isinstance(x, dict) and x.get("q") and x.get("a") for x in fq):
            errs.append("falta faq: lista de al menos 4 objetos con q, a y cite")
    if OBRAS:
        o = f.get("obras")
        if not isinstance(o, dict) or not isinstance(o.get("trades"), list) or not isinstance(o.get("capacity"), dict) \
                or not isinstance(o.get("kind"), dict) or not isinstance(o.get("tech"), dict) or not isinstance(o.get("materials"), list):
            errs.append("falta la sección obras (trades y materials como listas; capacity, kind y tech como objetos)")
        else:
            for x in o["trades"]:
                if isinstance(x, dict) and x.get("key") not in TRADE_KEYS:
                    x["key"] = "otros"
            o["tech"]["items"] = [x for x in (o["tech"].get("items") or []) if isinstance(x, dict) and x.get("key") in TECH_KEYS]
        fq = f.get("faq")
        if not isinstance(fq, list) or len(fq) < 4 or not all(isinstance(x, dict) and x.get("q") and x.get("a") for x in fq):
            errs.append("falta faq: lista de al menos 4 objetos con q, a y cite")
    if PRO:
        pr = f.get("pro")
        if not isinstance(pr, dict) or not isinstance(pr.get("exec"), dict) or not isinstance(pr.get("traps"), list) or not isinstance(pr.get("envelopes"), list):
            errs.append("falta la clave pro (exec como objeto; traps y envelopes como listas; memoria y partners)")
        else:
            pr["traps"] = [x for x in pr["traps"] if isinstance(x, dict) and x.get("h")]
            for x in pr["traps"]:
                x["level"] = {"rojo": "rojo", "red": "rojo", "ámbar": "ámbar", "ambar": "ámbar", "amarillo": "ámbar", "verde": "verde", "green": "verde"}.get(str(x.get("level") or "").lower(), "ámbar")
            pr["traps"].sort(key=lambda x: ["rojo", "ámbar", "verde"].index(x["level"]))
    if not errs:
        try:
            R.body(f, idx)
        except Exception:  # noqa: BLE001
            errs.append("la ficha no se puede maquetar: " + traceback.format_exc(limit=2)[-400:])
    return errs


def check_rules(eid):
    r = subprocess.run(["node", str(ROOT / "tenders" / "diagnostico" / "check.js"), eid], capture_output=True, text=True, env=dict(os.environ, FICHAS_DIR=str(FICHAS)))
    return r.returncode == 0, (r.stdout + r.stderr).strip()


# ---------- 5. one tender ----------

def process(client, system, item):
    eid, entry, cfs, ds = item
    t0 = time.time()
    d = FICHAS / eid
    usage = {"model": MODEL, "effort": EFFORT}
    try:
        idx, parts = fetch(eid, entry, cfs, ds)
        if not parts:
            return {"id": eid, "status": "sin documentos legibles"}
        text, cut, sel = doc_block(parts)
        usage["doc_chars"] = len(text)
        if sel:
            usage["pages_sent"] = sel
        usage["doc_pages"] = sum(len(p["pages"]) for p in parts)
        meta = (f"Licitación PLACSP id {eid}. Título oficial: {idx['title']}. Órgano: {idx['buyer']}. Enlace: {idx['link']}. "
                f"Fecha de hoy: {date.today().isoformat()}. Datos del anuncio: plazo {S.first(cfs, 'EndDate')} {S.first(cfs, 'EndTime')}, "
                f"importe sin IVA {S.first(cfs, 'TaxExclusiveAmount')} €, valor estimado {S.first(cfs, 'EstimatedOverallContractAmount')} €, "
                f"CPV {S.first(cfs, 'ItemClassificationCode')}, tipo {S.first(cfs, 'TypeCode')}, procedimiento {S.first(cfs, 'ProcedureCode')}.")
        if OBRAS:
            pp = next((e for e in cfs if S.local(e.tag) == "ProcurementProject"), cfs)
            cpvs = list(dict.fromkeys((e.text or "").strip()[:8] for e in S.deep(pp, "ItemClassificationCode") if (e.text or "").strip()))
            try:
                val = float(S.first(cfs, "TaxExclusiveAmount") or 0)
            except ValueError:
                val = 0
            pre = obras_rules.labels(idx["title"], cpvs, val)
            usage["obras_pre"] = pre
            meta += " Etiquetas previas automáticas (pistas, corrígelas): " + json.dumps(pre, ensure_ascii=False) + "."
        user = [{"type": "text", "text": "DOCUMENTOS OFICIALES:" + text, "cache_control": {"type": "ephemeral"}},
                {"type": "text", "text": meta + "\nEscribe ahora el JSON {\"ficha\": …, \"reglas\": …} de esta licitación."}]
        msgs = [{"role": "user", "content": user}]
        out, stop = call(client, system, msgs, usage)
        problems = []
        for rnd in range(2):
            try:
                j = parse(out)
                if j.pop("_repaired", False):
                    usage["json_repaired"] = usage.get("json_repaired", 0) + 1
                f, rules = j["ficha"], j.get("reglas")
            except Exception as e:  # noqa: BLE001
                problems = [f"el JSON no es válido ({e}; stop={stop})"]
                f, rules = None, None
            if f is not None:
                f = finish_ficha(f, eid, idx, entry, cfs, parts, cut)
                if OBRAS:
                    tf = tidy_obras(f)
                    if tf:
                        usage.setdefault("tidy", []).extend(tf)
                if sel:
                    f["pages_selected"] = sel  # shown in the disclaimer: which part of each long document was read
                problems = check_ficha(f, idx)
                if OBRAS and os.environ.get("FICHA_OBRAS") == "pro" and not problems:  # the reviewer checklist (5 ways, traps, memoria): its hard failures go back to the model
                    try:
                        import ficha_review
                        rv = ficha_review.review(f)
                        usage.setdefault("review", []).append({"score": rv["score"], "bad": rv["bad"], "warn": rv["warn"]})
                        problems = [b for b in rv["bad"] if not b.startswith("estado")]
                    except Exception as e:  # noqa: BLE001
                        print(eid, "review skipped:", type(e).__name__, e, flush=True)
                if rules and not problems:
                    d.mkdir(parents=True, exist_ok=True)
                    rules.update(id=eid, reviewed=date.today().isoformat(), official_url=f["official_url"])
                    (d / "reglas.json").write_text(json.dumps(rules, ensure_ascii=False, indent=1), encoding="utf-8")
                    (d / "ficha.json").write_text(json.dumps(f, ensure_ascii=False, indent=1), encoding="utf-8")
                    ok, log = check_rules(eid)
                    usage["rules_check"] = log
                    if not ok:
                        problems = ["la hoja de reglas no pasa el control automático: " + log]
            if not problems or rnd == 1:
                break
            print(eid, "repair:", problems, flush=True)
            usage["correction_rounds"] = usage.get("correction_rounds", 0) + 1
            msgs = msgs[:1] + [{"role": "assistant", "content": out},
                               {"role": "user", "content": "Corrige estos problemas y devuelve el JSON completo otra vez, igual de detallado:\n- " + "\n- ".join(problems)}]
            out, stop = call(client, system, msgs, usage)
        status = "ok"
        if f is None or any(p.startswith(("falta", "tags", "verdict", "deadline", "published", "la ficha", "el JSON")) for p in problems):
            status = "error: " + "; ".join(problems)[:300]
            for x in ("ficha.json", "reglas.json"):
                (d / x).unlink(missing_ok=True)
            if FICHAS != ROOT / "tenders" / "fichas":  # comparison: keep what the model wrote, to show it
                d.mkdir(parents=True, exist_ok=True)
                (d / "raw_output.txt").write_text(out or "", encoding="utf-8")
        else:
            d.mkdir(parents=True, exist_ok=True)
            if problems:  # ficha fine, diagnosis rules not: publish the ficha without the diagnosis
                (d / "reglas.json").unlink(missing_ok=True)
                status = "ok sin diagnóstico (reglas no superan el control)"
            (d / "ficha.json").write_text(json.dumps(f, ensure_ascii=False, indent=1), encoding="utf-8")
            (d / "index.json").write_text(json.dumps(idx, ensure_ascii=False, indent=1), encoding="utf-8")
            R.main(d)
            (d / "ficha.html").unlink(missing_ok=True)
            if f.get("pro"):  # design B «panel de decisión»: page-by-page PDF (the site uses ficha-b.pdf when it exists)
                import ficha_render_b as B
                B.main(d)
                for x in ("ficha-b.html", "ficha-b-pdf.html"):
                    (d / x).unlink(missing_ok=True)
        usage.update(cost_usd=price(usage), seconds=round(time.time() - t0), status=status, problems=problems, not_read=cut)
        usage["cost_eur"] = round(usage["cost_usd"] * EUR_PER_USD, 4)
        if d.exists():
            (d / "ai_usage.json").write_text(json.dumps(usage, ensure_ascii=False, indent=1), encoding="utf-8")
        print(eid, status, usage.get("cost_usd"), "USD", flush=True)
        return dict(usage, id=eid, title=idx["title"], buyer=idx["buyer"])
    except Exception as e:  # noqa: BLE001
        traceback.print_exc()
        usage.update(status=f"error: {type(e).__name__}: {str(e)[:200]}", id=eid)
        if usage.get("calls"):
            usage["cost_usd"] = price(usage)
        return usage


def push_progress(msg):
    """Commit and push the fichas written so far (the queue publishes a few at a time, so a stopped job loses nothing)."""
    try:
        subprocess.run(["git", "add", "-A", "tenders"], cwd=ROOT, check=True)
        if subprocess.run(["git", "diff", "--cached", "--quiet"], cwd=ROOT).returncode == 0:
            return
        subprocess.run(["git", "commit", "-q", "-m", msg], cwd=ROOT, check=True)
        for _ in range(5):
            br = os.environ.get("GITHUB_REF_NAME", "main")
            pl = subprocess.run(["git", "pull", "--rebase", "--autostash", "-q", "origin", br], cwd=ROOT, capture_output=True, text=True)
            ps = subprocess.run(["git", "push", "-q", "origin", "HEAD:" + br], cwd=ROOT, capture_output=True, text=True) if pl.returncode == 0 else pl
            print(f"push {'ok' if ps.returncode == 0 else 'failed: ' + (ps.stderr or ps.stdout).strip()[:300]}", flush=True)
            if pl.returncode == 0 and ps.returncode == 0:
                if os.environ.get("GH_TOKEN"):  # a push made with the Actions token does not start other workflows: ask for the site rebuild
                    subprocess.run(["gh", "workflow", "run", "update-tenders.yml", "--ref", br], cwd=ROOT)
                return
            time.sleep(20)
    except Exception as e:  # noqa: BLE001
        print("push skipped:", type(e).__name__, e, flush=True)


def paced(client, system, items):
    """The works queue: one tender at a time, a new one every FICHA_PACE_SECONDS (Fluence copes badly with bursts, 29-11),
    stop starting new ones after FICHA_STOP_AFTER_MIN minutes (the job has 6 h) or when the month's spend or count
    reaches FICHA_MONTH_MAX_USD / FICHA_MONTH_MAX (ledger tenders/obras/cola_gasto.json), push every FICHA_PUSH_EVERY fichas."""
    pace = float(os.environ["FICHA_PACE_SECONDS"])
    stop_after = float(os.environ.get("FICHA_STOP_AFTER_MIN") or 330) * 60
    max_usd = float(os.environ.get("FICHA_MONTH_MAX_USD") or 0)
    max_n = int(os.environ.get("FICHA_MONTH_MAX") or 0)
    every = int(os.environ.get("FICHA_PUSH_EVERY") or 0)
    led_p = ROOT / "tenders" / "obras" / "cola_gasto.json"
    led = json.loads(led_p.read_text(encoding="utf-8")) if led_p.exists() else {}
    month = date.today().strftime("%Y-%m")
    m = led.setdefault(month, {"usd": 0.0, "fichas": 0, "ok": 0})
    start, res = time.time(), []
    for k, it in enumerate(items):
        if time.time() - start > stop_after:
            print("queue: time limit, next run continues", flush=True)
            break
        if (max_usd and m["usd"] >= max_usd) or (max_n and m["fichas"] >= max_n):
            print(f"queue: monthly limit reached ({m}), stopping", flush=True)
            break
        t0 = time.time()
        r = process(client, system, it)
        res.append(r)
        m["usd"] = round(m["usd"] + (r.get("cost_usd") or 0), 4)
        m["fichas"] += 1
        m["ok"] += str(r.get("status", "")).startswith("ok")
        if not str(r.get("status", "")).startswith("ok"):  # the queue skips a tender after 2 failed attempts
            fp = ROOT / "tenders" / "obras" / "cola_fallos.json"
            fa = json.loads(fp.read_text(encoding="utf-8")) if fp.exists() else {}
            fa[str(r.get("id"))] = fa.get(str(r.get("id")), 0) + 1
            why_p = ROOT / "tenders" / "obras" / "cola_fallos_motivo.json"
            why = json.loads(why_p.read_text(encoding="utf-8")) if why_p.exists() else {}
            why[str(r.get("id"))] = f'{date.today().isoformat()} {str(r.get("status", ""))[:300]}'
            why_p.write_text(json.dumps(why, ensure_ascii=False, indent=1), encoding="utf-8")
            fp.write_text(json.dumps(fa, ensure_ascii=False, indent=1), encoding="utf-8")
        led_p.write_text(json.dumps(led, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"queue: {k + 1}/{len(items)} {r.get('id')} {r.get('status')} {time.time() - t0:.0f}s · month {m}", flush=True)
        if every and len(res) % every == 0:
            push_progress(f"fichas: cola de obras, {len(res)} más")
        wait = pace - (time.time() - t0)
        if wait > 0 and k + 1 < len(items):
            time.sleep(wait)
    return res


def main():
    global MAX_CHARS
    if os.environ.get("FICHA_REVISAR", "") in ("1", "true", "yes") and not os.environ.get("FICHA_COLLECT"):  # check published criteria (tools/revisar_criterios.py)
        import revisar_criterios
        return revisar_criterios.main()
    if os.environ.get("ASESOR_TEST", "") in ("1", "true", "yes"):  # free-advisor chat test: same questions, two models (tools/asesor_test.py)
        import asesor_test
        return asesor_test.main()
    client = None
    ids = [x.strip() for x in os.environ.get("FICHA_IDS", "").split(",") if x.strip()]
    if os.environ.get("FICHA_IDS_FILE"):  # a JSON list of ids; FICHA_SHARD="i/n" keeps every n-th one from i
        ids = [str(x) for x in json.loads(Path(os.environ["FICHA_IDS_FILE"]).read_text(encoding="utf-8"))]
        if all(os.environ.get(k, "") not in ("1", "true", "yes") for k in ("FICHA_REVISAR", "FICHA_REDO", "FICHA_CORREGIR")):
            ids = [x for x in ids if not ((FICHAS / x / "ficha.json").exists() and (FICHAS / x / "ficha.pdf").exists())]
        if os.environ.get("FICHA_SHARD"):
            i, n = map(int, os.environ["FICHA_SHARD"].split("/"))
            ids = ids[i::n]
        print(len(ids), "ids to do", flush=True)
    if os.environ.get("FICHA_COLLECT"):  # only walk the feeds once and save the entries for the parallel jobs
        BUDGET_END[0] = time.time() + 60 * float(os.environ.get("FICHA_COLLECT_MINUTES") or 25)
        items = by_ids(ids)
        root = ET.Element("entries")
        root.extend(e for _, e, _, _ in items)
        ET.ElementTree(root).write(os.environ["FICHA_COLLECT"], encoding="utf-8")
        print("saved", len(items), "entries to", os.environ["FICHA_COLLECT"])
        return
    if MODEL.startswith("@cf/"):  # free comparison: Cloudflare Workers AI reads at most ~131k tokens
        MAX_CHARS = min(MAX_CHARS, int(os.environ.get("FICHA_CF_MAX_CHARS", "280000")))
    elif FLUENCE:  # context depends on the model: FICHA_FLUENCE_MAX_CHARS (default ~170k tokens, fits a 256k model with room to answer)
        if not os.environ.get("FLUENCE_API_KEY", "").strip():
            sys.exit("FLUENCE_API_KEY is empty: add it in GitHub › Settings › Secrets › Actions")
        print("FLUENCE_API_KEY: set", flush=True)
        import urllib.request
        import urllib.error
        _, key, base, model_id, _ = oa_conf()
        try:  # the models this key can call, so a wrong name shows up in the log before any download
            req = urllib.request.Request(base + "/models", headers={"Authorization": "Bearer " + key})
            data = json.load(urllib.request.urlopen(req, timeout=60)).get("data", [])
            names = [m["id"] for m in data]
            print(f"fluence: {len(names)} models; {model_id} {'listed' if model_id in names else 'NOT listed'}", flush=True)
            entry = next((m for m in data if m.get("id") == model_id), {})
            print("fluence model entry:", json.dumps({k: v for k, v in entry.items() if k != "description"}, ensure_ascii=False)[:600], flush=True)
            pr = entry.get("pricing") or {}
            if pr and not os.environ.get("FLUENCE_PRICES"):  # per-token prices (OpenRouter style) -> $ per million, so ai_usage.json shows a real estimate
                try:
                    # Fluence lists $ per million ("0.026"); OpenRouter-style lists $ per token ("2.6e-08"). One unit for the whole entry,
                    # decided on the input price: 30-11 the cache price 0.00078 $/M was taken as per token (780 $/M) and one ficha "cost" 32.86 $
                    f = 1e6 if 0 < float(pr.get("prompt") or pr.get("input") or 0) < 1e-5 else 1

                    def per_m(v):
                        return float(v or 0) * f
                    pin = per_m(pr.get("prompt") or pr.get("input"))
                    pout = per_m(pr.get("completion") or pr.get("output"))
                    pc = per_m(pr.get("input_cache_read") or pr.get("cache_read")) or pin
                    if pin or pout:
                        os.environ["FLUENCE_PRICES"] = f"{pin},{pout},{pc}"
                        print("fluence prices $/M (in,out,cache):", os.environ["FLUENCE_PRICES"], flush=True)
                except (TypeError, ValueError):
                    pass
            if model_id not in names:
                near = [n for n in names if n.split("/")[0] == model_id.split("/")[0]] or sorted(names)[:40]
                sys.exit(f"Fluence does not list {model_id} for this key. Similar ids: {', '.join(sorted(near)[:80])}")
        except urllib.error.HTTPError as e:
            sys.exit(f"Fluence rejects FLUENCE_API_KEY or is unreachable: {e.code} {e.read()[:200]!r}")
        MAX_CHARS = min(MAX_CHARS, int(os.environ.get("FICHA_FLUENCE_MAX_CHARS", "520000")))
    elif MODEL.startswith("kimi"):  # 256k-token context
        if not os.environ.get("KIMI_API_KEY", "").strip():
            sys.exit("KIMI_API_KEY is empty: add it in GitHub › Settings › Secrets › Actions")
        print("KIMI_API_KEY: set", flush=True)
        import urllib.request
        try:  # list the models this key can use, so the log shows the right name
            req = urllib.request.Request(os.environ.get("KIMI_BASE_URL", "https://api.moonshot.ai/v1") + "/models", headers={"Authorization": "Bearer " + os.environ["KIMI_API_KEY"].strip()})
            names = [m["id"] for m in json.load(urllib.request.urlopen(req, timeout=60)).get("data", [])]
            print("kimi models:", ", ".join(sorted(names)), flush=True)
        except Exception as e:  # noqa: BLE001
            sys.exit(f"Kimi rejects KIMI_API_KEY or is unreachable: {type(e).__name__} {str(e)[:200]}")
        MAX_CHARS = min(MAX_CHARS, int(os.environ.get("FICHA_KIMI_MAX_CHARS", "520000")))
    elif FLUENCE_A:
        import anthropic
        key = os.environ.get("FLUENCE_API_KEY", "").strip()
        print("FLUENCE_API_KEY:", "set" if key else "NOT SET", flush=True)
        if not key:
            sys.exit("FLUENCE_API_KEY is empty: add it in GitHub › Settings › Secrets › Actions")
        client = anthropic.Anthropic(api_key=key, base_url=os.environ.get("FLUENCE_BASE_URL", "https://api.fluence.cloud"), max_retries=4, timeout=1800)
        try:
            client.messages.create(model=MODEL, max_tokens=16, messages=[{"role": "user", "content": "ok"}])
        except anthropic.AuthenticationError:
            sys.exit("Fluence rejects FLUENCE_API_KEY (401): the key in GitHub secrets is not valid")
        try:  # which Claude models this key can use, so the log shows the right names
            import urllib.request
            req = urllib.request.Request(os.environ.get("FLUENCE_BASE_URL", "https://api.fluence.cloud") + "/v1/models", headers={"Authorization": "Bearer " + key})
            names = [m["id"] for m in json.load(urllib.request.urlopen(req, timeout=60)).get("data", []) if "claude" in m.get("id", "")]
            print("fluence claude models:", ", ".join(sorted(names)), flush=True)
        except Exception as e:  # noqa: BLE001
            print("fluence /v1/models:", type(e).__name__, str(e)[:200], flush=True)
    else:
        import anthropic
        key = os.environ.get("ANTHROPIC_API_KEY", "").strip()
        print("ANTHROPIC_API_KEY:", "set" if key else "NOT SET", flush=True)
        if not key:
            sys.exit("ANTHROPIC_API_KEY is empty: add it in GitHub › Settings › Secrets › Actions")
        client = anthropic.Anthropic(api_key=key, max_retries=4, timeout=1800)
        try:  # one tiny call first, so a bad key stops the run before any download
            client.messages.create(model=MODEL, max_tokens=16, messages=[{"role": "user", "content": "ok"}])
        except anthropic.AuthenticationError:
            sys.exit("The Claude API rejects ANTHROPIC_API_KEY (401): the key in GitHub secrets is not valid")
    if ids and os.environ.get("FICHA_COLLECT_MINUTES"):  # do not spend the whole run looking for tenders: go with what was found
        BUDGET_END[0] = time.time() + 60 * float(os.environ["FICHA_COLLECT_MINUTES"])
    if os.environ.get("FICHA_CORREGIR", "") in ("1", "true", "yes"):  # DeepSeek corrects its old fichas (tools/corregir_deepseek.py)
        import corregir_deepseek
        return corregir_deepseek.main()
    items = by_ids(ids) if ids else candidates(int(os.environ.get("FICHA_N", "10")))
    system = system_prompt()
    if os.environ.get("FICHA_PACE_SECONDS"):
        res = paced(client, system, items)
    else:
        with ThreadPoolExecutor(int(os.environ.get("FICHA_WORKERS", "3"))) as ex:
            res = list(ex.map(lambda it: process(client, system, it), items))
    tot = sum(r.get("cost_usd") or 0 for r in res)
    ok = [r for r in res if str(r.get("status", "")).startswith("ok")]
    rep = {"date": date.today().isoformat(), "model": MODEL, "effort": EFFORT, "batch": BATCH, "tenders": len(res), "ok": len(ok),
           "cost_usd": round(tot, 2), "cost_eur": round(tot * EUR_PER_USD, 2),
           "avg_cost_eur_per_ok": round(tot * EUR_PER_USD / max(len(ok), 1), 3), "results": res}
    out = ROOT / "tenders" / "fichas_batches"
    out.mkdir(exist_ok=True)
    (out / f"{date.today().isoformat()}_{MODEL.replace('/', '_').replace(':', '_').lstrip('@_')}_{int(time.time())}.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
    lines = [f"## Fichas IA: {len(ok)} de {len(res)} hechas · modelo {MODEL} ({EFFORT}{', por lotes -50 %' if BATCH else ''})", "",
             f"Coste total: **{rep['cost_eur']} €** ({rep['cost_usd']} $) · media por ficha: **{rep['avg_cost_eur_per_ok']} €**", "",
             "| id | órgano | págs. | tokens entrada | tokens salida | € | estado |", "|---|---|---|---|---|---|---|"]
    for r in res:
        tin = (r.get("input_tokens") or 0) + (r.get("cache_creation_input_tokens") or 0) + (r.get("cache_read_input_tokens") or 0)
        lines.append(f"| {r.get('id')} | {(r.get('buyer') or '')[:50]} | {r.get('doc_pages', '')} | {tin} | {r.get('output_tokens', '')} | "
                     f"{round((r.get('cost_usd') or 0) * EUR_PER_USD, 3)} | {r.get('status')} |")
    md = "\n".join(lines)
    print(md)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(md + "\n")


if __name__ == "__main__":
    main()
