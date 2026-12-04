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
