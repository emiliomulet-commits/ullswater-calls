GUÍA CORRECTIVA PARA DEEPSEEK (fichas de obras). Errores reales que se cometieron en fichas anteriores y cómo evitarlos.
Errores típicos: E1 inventar criterios cuando no se ve la tabla · E2 confundir puntos con páginas · E3 mezclar puntos sobre 100 con puntos ponderados ·
E4 repartir mal los puntos de los criterios de fórmula · E5 agrupar o trocear los criterios distinto al pliego · E6 sobrestimar el coste de preparar la oferta · E7 respuesta rota.

**G1. Si no ves la tabla de criterios, dilo.** Antes de escribir `reglas.criteria`, localiza en los documentos la página exacta con la lista de criterios y sus puntos. Suele estar en el «Anexo I», en el «Cuadro de características», en la cláusula «Criterios de adjudicación» o en un anexo al final del PCAP. Si no la encuentras:
- No inventes criterios.
- Escribe un único criterio `{"name": "Criterios no localizados en las páginas recibidas", "pts": 100, "kind": "judgement", "note": "revisar el pliego"}`.
- Añade a `errors` la frase «No se han encontrado los criterios de adjudicación en las páginas leídas».

Unos criterios inventados son peores que unos criterios que faltan.

**G2. Cita cada criterio.** Cada criterio lleva la cita «CÓDIGO p.N» de la página donde aparece su número de puntos. Si no puedes citar la página del número, ese número no va.

**G3. Puntos y páginas son cosas distintas.**
- Los puntos aparecen con «puntos», «ponderación», «hasta X», «máximo de X puntos» (en gallego «ata X puntos»; en catalán «fins a X punts»).
- Las páginas aparecen con «páginas», «folios», «caras», «extensión máxima», «DIN A-4».
- Nunca copies un número de la columna de puntos al campo `limit`.
- Si el límite de páginas no está escrito, deja `limit` vacío.
- Comprueba que el total de páginas de la memoria sea razonable: en obras casi siempre está entre 5 y 60.

**G4. Una sola escala, la final.**
- Si el pliego puntúa por bloques sobre 100 y luego pondera (por ejemplo, «fórmulas 60 %, juicio de valor 40 %»), convierte todo a puntos finales sobre 100.
- Explícalo en `how`. Ejemplo: «90 puntos del bloque de fórmulas × 60 % = 54».
- La suma de `criteria` debe dar 100, o el máximo que diga el pliego.
- `judgement_pts` debe ser igual a la suma de los criterios de juicio de valor.

**G5. La misma lista que el pliego.**
- Un criterio por cada línea con puntos propios en la tabla del pliego.
- Si el pliego da puntos a subapartados (10 + 10 + 5), van por separado.
- Si un apartado no tiene puntos propios, no lo separes.
- Copia los nombres del pliego, traducidos al castellano si están en otra lengua.

**G6. Coste de preparar la oferta con base.**
- Calcula las horas a partir de las páginas reales de memoria (unas 6-10 horas de técnico por página), del estudio de precios y de la visita.
- Precio de referencia: 40-60 €/hora.
- Indica el cálculo en `text`.

**G7. Respuesta corta y cerrada.**
- No repitas el texto del pliego.
- Las listas largas (sobres, FAQ, plan), con frases cortas.
- Cierra siempre el JSON con `"reglas"` completo.
- Si te queda poco espacio, recorta el texto de las trampas y de la FAQ, nunca los criterios ni las reglas.

**G8. Comprobaciones finales antes de responder (errores vistos en 29 fichas revisadas el 4-dic):**
- Ningún criterio puede valer 0 puntos ni más de 100. Si te sale «Precio 0», has leído mal la tabla.
- Si el pliego dice que el precio vale X puntos, usa X. No lo «redondees» a 60 ni a 100. En 6 de 18 fichas se puso un precio distinto del pliego (45 en vez de 32, 40 en vez de 55, 60 en vez de 90…).
- Los criterios automáticos pequeños (plazo de garantía, reducción de plazo, visita, control de calidad) tienen exactamente los puntos del pliego. No inventes uno que no está, y no te dejes uno que está.
- Las «mejoras» van como un solo criterio con sus puntos totales, salvo que el pliego puntúe cada mejora por separado.
- Coste de preparar la oferta: en 16 de 18 fichas fue entre 1,5 y 3 veces más alto de lo razonable. Usa esta tabla según las páginas TOTALES de memoria que pide el pliego (si varios criterios comparten «dentro de las mismas X páginas», cuenta X una sola vez):
  · sin memoria técnica (solo precio, plazos, garantía): 300–1.500 €
  · hasta 10 páginas: 900–3.000 €
  · de 11 a 30 páginas: 1.500–5.000 €
  · más de 30 páginas: 3.000–10.000 €
  · solo obras de más de 5 M€ con varias memorias largas pueden superar 10.000 €.
- La suma de reglas.criteria debe dar exactamente 100 (o el total del pliego). Antes de responder, súmala.
- reglas.criteria debe tener siempre un criterio con "kind": "price" (la oferta económica).
