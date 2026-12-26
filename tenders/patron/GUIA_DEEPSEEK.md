# Guía maestra: fichas de obra con DeepSeek

> **Cómo usar este documento.** Las secciones 1, 2, 7 y 8 son para nosotros (equipo de calidad y de proceso). Las secciones 3, 4, 5 y 6 se escriben para DeepSeek, en imperativo y de tú, y pueden pegarse tal cual en su prompt de sistema. Cada cifra sale de la estadística y de los análisis de parejas. Donde infiero algo, lo marco como «inferencia».

---

## 1. Resumen en 10 líneas

1. De 417 lotes procesados, DeepSeek publicó 296 fichas (71 %). Se descartaron unos 120 (29 %), casi todos por causas ajenas a la lectura del modelo: 45 sin documentos legibles, 32 por saldo agotado, 12 con JSON cortado y 9 por red.
2. De las 296 publicadas, 115 (39 %) necesitaron una ronda de corrección. Por inferencia, 181 pasaron a la primera.
3. El fallo dominante es la **puntuación de tecnología fuera de banda**: 33 de las 63 incidencias de primer borrador (52 %). Se arregla con una fórmula de tres pasos que Sonnet aplica sin decirlo.
4. Después vienen el límite de memoria con texto en vez de cifra (9), cantidades sin número (6), partidas por encima del PEM (4), fotovoltaica o climatización contada como tecnología (4) y porcentajes sin importe (4).
5. Casi todo esto es **tipo (a)**: lectura y razonamiento. Un método de lectura y siete comprobaciones aritméticas lo corrigen.
6. En las cinco parejas analizadas, tres ejecuciones agotaron 145.600 tokens de salida con 16 continuaciones y 437.000–463.000 caracteres de razonamiento sin entregar JSON válido. Una guía solo atenúa esto (el exceso de razonamiento es en parte hábito del modelo). Lo resuelven **cambios de proceso (c)**: salida por secciones, tope de continuaciones y esfuerzo bajo.
7. Parte del castigo es culpa nuestra **(b)**: el revisor penaliza varias veces el mismo límite de memoria, la guía no define PEM frente a presupuesto base, y el check de tecnología es ciego cuando `pem` es `null`.
8. Hay un riesgo opuesto: algunas fichas «corregidas» pasan el revisor con cifras inventadas. Un ejemplo es la 20854473, con estimaciones al 75/10/8/4/3 % que suman exactamente el PEM y cuentan dos veces la tierra y la estructura. Pasar el revisor no basta, y esta guía prohíbe maquillar para aprobar.
9. Lo que la guía **no** arregla: 45 lotes sin documentos legibles, 32 por saldo, la selección de páginas que dejó fuera el reparto de puntos (Anexo 8A en la 21021530) y los fallos de red.
10. Objetivo realista: bajar el 39 % de fichas corregidas a menos del 15 %, y los descartes por JSON cortado de 12 a casi 0. Esto exige aplicar la guía y los cambios de la sección 7 a la vez.

**Limitaciones de los datos.** Tres de los análisis de pareja (21038573, 21021530 y 21017986) llegan cortados. La estadística no explica por qué se corrigieron unas 52 fichas más de las que suman los fallos listados (63 incidencias para 115 fichas). Parte puede estar en las 19 reglas de la calculadora marcadas «(sin detalle)». Hay que enriquecer ese registro (sección 7).

---

## 2. Mapa de fallos

Los recuentos son de la estadística (asumo una incidencia por ficha) y de las parejas.

| Fallo | Fichas | Causa | Solución |
|---|---|---|---|
| Tecnología con puntuación fuera de banda según el peso en el PEM | 33 (de 115 corregidas) | **(a)**, con (b) en las bandas mal documentadas y en el caso `pem = null` | §4.1: fórmula peso → banda → interpolación |
| Fotovoltaica o climatización contada como tecnología | 4 | **(a)**; regex del revisor sobre la etiqueta (b) | §4.2 |
| Límite de memoria sin cifra («Sin límite propio», «El pliego no indica límite…») | 9 | **(a)**: la guía ya dice «cadena vacía»; **(b)** el revisor suma 2 puntos de penalización por cada criterio afectado | §4.3 y §7 |
| Partidas que suman más que el PEM (1.212.031 € sobre 1.170.521 €; 309.264 € sobre 237.021 €) | 4 | **(a)**: confunde PEM con presupuesto base o suma capítulos y subtotales; (b) por falta de definición | §4.4 |
| Porcentajes ≠ importe / PEM | 1 | **(a)** | §4.4 |
| Porcentaje sin importe | 4 | **(a)** | §4.5 |
| Estimaciones inventadas que cuadran con el PEM | No cuantificado (visto en 20854473 y 20780006) | **(a)** + **(b)**: el revisor no lo detecta | §4.5 |
| Cantidad sin número («m²») | 6 | **(a)** | §4.6 |
| Sobres sin documentos | 2 | **(a)** | §4.7 |
| Falta sección obligatoria / ficha no maquetable (`KeyError: 'pts'`) / criterios mal formados | 13 + ~4 | **(a)** con agravante **(c)** (salida cortada) | §4.7 y §4.8 |
| Reglas de la calculadora (criterios que no suman 100, falta precio, falta baja anormal, lote sin presupuesto) | ~6 con detalle y 19 «sin detalle» | **(a)**; la parte «sin detalle» es **(b)** de registro | §4.8 y §7 |
| Errores de fondo en el veredicto (plazo, garantía, clasificación, solvencia, puntos) | Visto en 21021530; el revisor no los detecta | **(a)** | §4.9 |
| «No consta» cuando sí consta, o ausencias dadas por hechos con medio pliego leído | Visto en 21038573 y 20767875 | **(a)**, con **(c)** por la cobertura | §4.10 |
| JSON cortado o inválido (`stop=max_tokens`, 16 continuaciones) | 12 descartadas + 3 parejas | **(c)** sobre un hábito **(a)** de sobre-razonar | §5 y §7 |
| Sin documentos legibles | 45 | **(c)** | §7 (no guía) |
| Saldo agotado (402) | 32 | **(c)** | §7 |
| Red o capacidad de Fluence (5xx/429/400) | 9 | **(c)** | §7 |
| Error de maquetación o `AssertionError` | ~9 | **(c)/(a)**, según el caso | §4.7, §7 |

---

## 3. Cómo lee los pliegos Sonnet: el método paso a paso

Sonnet no lee más que tú. En las parejas con `pages_sent` idénticos (20767875: PCAP 33 de 87, ANX 8 de 26, ANX4 13 de 22), ambos modelos vieron lo mismo. La diferencia está en el orden y en la disciplina: primero localiza los datos ancla, los copia con su cita y solo entonces escribe. Haz lo mismo.

### 3.0 Reglas previas

- **Cada documento viene marcado con `--- [CÓDIGO p.N] ---`.** Cada dato que copies lleva su cita «CÓDIGO N» tomada de esa marca.
- **Anota qué páginas tienes.** Si ves 36 de 73 páginas del PCAP, la ausencia de un dato en lo leído no significa que el pliego no lo diga. Escribe «No consta en las páginas leídas» y añade un hito para conseguirlo (así lo hizo Sonnet en 21026999: «Descargar el Anexo I completo», 2026-12-07).
- **Una nota por dato.** Mientras lees, apunta en una lista breve `dato → valor → cita`. Cuando ya tengas el dato, no lo vuelvas a buscar ni a deducir.

### 3.1 Orden de lectura

**Paso 1. Cuadro de características del PCAP (o Anexo I).** Suele estar en las primeras 5–15 páginas, a veces como anexo. Copia de ahí:

- presupuesto base de licitación (PBL), valor estimado, IVA;
- plazo de ejecución;
- clasificación exacta (grupo-subgrupo-categoría);
- garantía provisional y definitiva;
- revisión de precios (sí/no);
- límite de subcontratación;
- criterios de solvencia y quién debe acreditarlos;
- lotes, variantes, visita, fondos europeos.

**El cuadro manda sobre los modelos de anexos.** En 21021530 el cuadro decía «sin garantía provisional» y los anexos 3A y 3B traían modelos de aval al 3 %. Sonnet puso «sin garantía provisional (PCAP 2)» y anotó la incoherencia en `errors`. DeepSeek escribió «garantía provisional del 3 % (739.697,81 €)».

**Paso 2. Criterios de adjudicación.** Búscalos con estos términos: «criterios de adjudicación», «juicio de valor», «mediante fórmula», «umbral mínimo», «puntuación máxima», «oferta anormalmente baja», «valores anormales». De ahí salen `win.criteria`, `reglas.criteria` y la regla de baja anormal. Para cada criterio copia: nombre, puntos, si es fórmula o juicio de valor, la fórmula literal o el desglose de subcriterios, y el umbral. Suma al final. Debe dar 100.

**Paso 3. Sobres y documentación.** Busca «sobre», «archivo electrónico», «DEUC», «documentación administrativa», «proposición económica». Anota para cada sobre todos los documentos que se piden. En esas páginas suelen aparecer los límites de extensión por documento (por ejemplo, memoria 40 p. A4, rendimientos 30 p. A4, gráficos 20 p. A3).

**Paso 4. Presupuesto del proyecto.** Es lo que alimenta `obras.pem` y `obras.trades`. Busca «Resumen de presupuesto», «Presupuesto de ejecución material», «Capítulo» y «13 % gastos generales», «6 % beneficio industrial». Estructura habitual:

```
PEM  (suma de capítulos)
+ 13 % gastos generales
+ 6 % beneficio industrial
= presupuesto base sin IVA
+ 21 % IVA
= presupuesto base de licitación con IVA
```

Ejemplo comprobado con Sonnet (21026999): 13 % de gastos generales = 13.680,25 € → PEM = 13.680,25 / 0,13 = **105.232,69 €**. El PEM de su ficha es 105.232,68 €. La diferencia de un céntimo es redondeo.

Si el documento solo da el presupuesto base, divide por 1,19 y, si hay IVA, por 1,21 antes. Marca el resultado como derivado en el texto. **El PEM es la suma de los capítulos, no el presupuesto base.** Si no tienes ni los capítulos ni los porcentajes, `pem` va a `null` y lo explicas.

**Paso 5. Mediciones y PPT.** Para `obras.materials` busca «mediciones», «unidades», «m²», «ud», «ml». Copia cantidad y unidad juntas («1.250 m²») y el requisito técnico literal más útil para el fabricante (clase, RF, eficiencia, norma). Para la parte tecnológica busca: cableado estructurado, CCTV, control de accesos, megafonía, audiovisuales, BMS, KNX, sensores, telecomunicaciones.

**Paso 6. Memoria técnica.** Para cada criterio de juicio de valor busca:

- «extensión máxima», «páginas», «DIN A4», «tamaño de letra», «interlineado», «formato»;
- la frase literal que el pliego usa para los tramos altos («pormenorizado y muy completo»).

Copia esa frase en `tips`. El límite va en `limit` solo si el pliego lo dice con cifra.

**Paso 7. Cruces entre documentos.** Haz una pasada fija sobre estos cinco cruces antes de escribir `errors`:

1. solvencia exigida frente a presupuesto (¿60 %, 100 %, 1,5 × anualidad media?);
2. fórmula del precio frente al texto que la describe;
3. plazo de revisión de precios o de pago frente a la LCSP;
4. anexos citados en el PCAP frente al índice real de anexos;
5. anualidades frente a presupuesto y plazo.

Sonnet encontró cinco contradicciones en 20767875 (fórmula del precio que no cuadra con el texto, Anexo 15 inexistente en el índice, presupuesto «en cómputo anual», Anexo BIM con redacción de Adif reutilizada, revisión de precios a 20 meses contra el art. 103 LCSP). DeepSeek encontró una sola y la escondió en una trampa.

### 3.2 Orden de escritura

Escribe siempre en este orden y no cambies:

1. **Datos duros**: `pem`, `deadline`, plazo, clasificación, criterios (con `pts` en cada uno).
2. **Tablas**: `trades`, `materials`, `capacity`, `tech`.
3. **Sobres, trampas, hitos, memoria**.
4. **Prosa**: veredicto y titular, escritos a partir de lo ya fijado.
5. **Comprobación final** (sección 6).

La prosa va al final porque se construye con datos ya anotados. En 20767875 DeepSeek escribió «Se gana con el precio (40 puntos) y con tres mejoras…» en el veredicto y nunca construyó el array `criteria`. La ficha no se pudo maquetar.

---

## 4. Una sección por cada fallo de tipo (a)

### 4.1 Tecnología con puntuación fuera de banda (33 fichas)

**Qué pasa.** El `tech.score` no corresponde al peso de la tecnología en el PEM. Ejemplos reales del revisor:

- `tecnología 45 con peso 0.5 % (esperado 10–20)`: puntúa de más.
- `tecnología 20 con peso 6.2 % (esperado 40–60)`: puntúa de menos.
- `tecnología 30 con peso 13.2 % (esperado 40–60)`: igual.
- `tecnología 55 con peso 91.9 % (esperado 80–100)`: una obra casi toda tecnológica con un 55.

El error va en las dos direcciones. Eso indica que el modelo pone una nota «de sensación» y no la calcula.

**Por qué le pasa a DeepSeek.**

- Puntúa la presencia de tecnología («hay BMS, hay red, hay BIM → 55») en vez de su peso en euros.
- Cuando no hay importe en los ítems, el revisor asume un 0,5 % del PEM, que cae en la banda 10–20. Aun así el modelo da 35 o 45 (en 20698029, primer borrador: telecomunicaciones y control sin importe, score 35 con peso 0,5 %).
- Mezcla conceptos: un *máximo ofertable* (La Paz: «hasta un 0,6 % del PEM para ampliar puntos de control y monitorización») con un importe que se puede contratar. Esa posibilidad es una mejora ofertable, no una partida del presupuesto. En La Paz el primer borrador le puso `score: 55`. Con un BMS de 3.800.185,58 € sobre un presupuesto de cientos de millones, el peso real ronda el 0,6 % y la banda es 10–20 (o 20–35 si añades BIM, datos y sensores con importe). Además, ese caso tiene `pem: null` y el revisor se salta el check de tecnología, así que el 55 pasó sin ser verificado.

**La técnica de búsqueda y razonamiento.** Calcula la nota con estos pasos y apúntalos antes de escribir `tech.score`:

1. **Lista los ítems tecnológicos** (solo TI y control: red y cableado, BMS/KNX, CCTV, accesos, megafonía, audiovisuales, sensores). Busca su importe en el capítulo de instalaciones, telecomunicaciones o control del presupuesto.
2. **Suma sus `eur`** y divide entre el PEM. Es el peso `w`. Si ningún ítem tiene importe, el revisor trata el peso como 0,5 %: la banda es 10–20. Si no hay ítems, la banda es 0–10.
3. **Busca tu banda y elige un punto dentro de ella**:

| Peso en el PEM | Banda | Dónde caer |
|---|---|---|
| 0 (sin tecnología) | 0–10 | 0–5; 10 si hay una mención menor |
| < 1 % | 10–20 | 10 si es una sola partida pequeña, 15 con dos o tres, 20 si roza el 1 % |
| 1–5 % | 20–35 | 20 cerca del 1 %, 35 cerca del 5 % |
| 5–20 % | 40–60 | 40 cerca del 5 %, 60 cerca del 20 % |
| 20–60 % | 60–80 | interpola |
| > 60 % | 80–100 | interpola |

4. **Escribe en `tech.text` el cálculo**: «Peso: 63.440 € / 6.097.363,49 € = 1,04 %; banda 20–35; nota 25».
5. Si el peso se queda en un 4,9 % o un 5,1 %, cae en el borde. El revisor admite ±5 puntos de margen, pero no lo uses para elegir la nota: elige la mitad de la banda y listo.

**Casos que no son un peso.**

- *Máximo ofertable.* Si el pliego dice «hasta un 0,6 % del PEM para ampliar el BMS», es una mejora que puntúa en la adjudicación. Úsalo en `tech.text` para explicar la oportunidad. Como importe del ítem solo vale si el presupuesto base lo contiene.
- *Obligación sin importe (BIM).* Un requisito esencial (ISO 19650, LOD 350) pesa en el contrato, pero no en el presupuesto. Puede ir como ítem con `eur: null`, y entonces cuenta como un 0,5 % (banda 10–20). Si no hay otros ítems con importe, la nota no puede pasar de 20 por ese motivo.
- *PEM `null`.* El revisor no comprueba nada, pero tú sí: usa el presupuesto base derivado o el total de la tabla de capítulos para calcular el peso, y di en `text` que es una estimación.
- *Obra casi toda tecnológica.* El caso real de 91,9 % con score 55 se resuelve igual: calculas 91,9 % → banda 80–100 → pones 90.

**Comprobación final.** Escribe en una línea: «Σ eur ítems = X; PEM = Y; w = X/Y = Z %; banda = A–B; score = N». Si N no está entre A y B, corrígelo.

**Mal → Bien.**

- Mal (21017986): `tech.score: 55` y `pro.tech.text`: «parte tecnológica clara pero no dominante». Las partidas son red 15.642,31 € + audiovisual 19.439,29 € + fotovoltaica 28.358,85 € ≈ 63.440 € sobre 6.097.363,49 € = 1,04 %.
- Bien: quitas la fotovoltaica (energía, ver 4.2): quedan 35.081,60 €, el 0,58 % y la banda es 10–20. Pones `score: 15` y escribes el cálculo en el texto. (Sonnet puso 25 con peso 0,6 % y el revisor no lo marcó, aunque la banda de arriba daba 10–20: está dentro del margen de ±5, pero no lo imites.)
- Mal (20698029, primer borrador): `score: 35` con telecomunicaciones y control sin importe.
- Bien (versión corregida): `score: 15`, con los dos ítems en `estimate: true`, `eur: null`, y el texto «alrededor del 0,5 % del PEM (estimación nuestra)».

### 4.2 Fotovoltaica o climatización contadas como tecnología (4 fichas)

**Qué pasa.** Un ítem de `tech.items` se llama «Instalación fotovoltaica» o «Climatización» y suma peso tecnológico. El revisor busca `fotovolt|climatiz` en el `label` y falla si no aparece también `monitor|control|gesti`.

**Por qué le pasa a DeepSeek.** Las dos palabras suenan «técnicas» y aparecen en el capítulo de instalaciones junto a la red de datos. Además, el modelo quiere que `tech` tenga más de dos o tres ítems. En 21017986 la fotovoltaica (28.358,85 €) casi duplicaba al resto de ítems.

**La técnica.**

1. Para cada ítem pregúntate: ¿qué compraría un integrador de sistemas (TI, control, datos)? Un panel fotovoltaico lo compra un instalador eléctrico. Una bomba de calor, un instalador de clima.
2. Lo que sí es tecnología es **su control o monitorización**: «Monitorización de la planta fotovoltaica», «Control y regulación de climatización (BMS)». El `label` debe decirlo y el importe, si lo hay, debe ser solo el de ese control.
3. La fotovoltaica y la climatización van en `trades` (como «Instalación eléctrica y fotovoltaica» o «Climatización») y en `kind.green` (kWp, calificación energética), no en `tech`.

**Comprobación final.** Recorre `tech.items`: ningún `label` con «fotovoltaic», «climatiz» o «HVAC» sin «control», «monitoriz» o «gestión». Después recalcula el peso (4.1) sin ellos.

**Mal → Bien.**

- Mal: `{"key": "energia", "label": "Instalación fotovoltaica", "eur": 28358.85}` dentro de `tech.items`.
- Bien: la fila va a `trades` como «Instalación fotovoltaica (kWp indicados en el proyecto)», y en `tech` solo queda, si el presupuesto lo da, «Monitorización de la instalación fotovoltaica» con su importe, o ninguna fila.

### 4.3 Límite de la memoria sin cifra (9 fichas)

**Qué pasa.** En `pro.memoria[].limit` escribe frases como «Sin límite propio» (dos fichas), «Relación tipo tabla; el PCAP no fija límite de páginas ni fo…», «El pliego no indica límite de páginas.» o «Sin límite de páginas» (20780006). El revisor falla cualquier `limit` no vacío sin dígitos.

**Por qué le pasa a DeepSeek.** Nuestra regla («copia el límite literal; si el pliego no lo dice, deja «» sin frases») tiene dos mitades y el modelo cumple la primera con una frase y se olvida de la segunda. Además tiende a justificar la ausencia, y la justificación va al campo equivocado. Es un fallo de hábito, no de lectura.

**La técnica.**

1. Busca el límite por criterio. Términos: «extensión máxima», «páginas», «DIN A4», «A3», «caras», «tamaño de letra», «Arial», «interlineado». A menudo está en la cláusula de contenido de cada sobre, no en los criterios.
2. Si lo encuentras, cópialo literal con el número: «50 páginas (sin la documentación complementaria)», «10 páginas», «Máximo 6 páginas en total».
3. Si no lo encuentras tras revisar cláusulas de criterios, sobres y modelos de anexo, `limit` es `""`. El «el pliego no lo fija» va en `tips`, donde sí es útil («El pliego no fija límite máximo de páginas para este documento», como en 20780006, criterio Seguridad y salud).
4. Si solo tienes la mitad de las páginas del pliego, no digas «el pliego no fija»: di en `tips` «no consta en las páginas leídas», y `limit` queda vacío.
5. Distingue límites distintos: memoria 40 pág. A4, rendimientos 30 pág. A4, gráficos 20 pág. A3. Un criterio, un límite, con su cita.

**Comprobación final.** Recorre `memoria[]`: cada `limit` o es `""` o contiene un dígito. Cualquier palabra «sin», «no», «el pliego» en `limit` es un error.

**Mal → Bien.**

- Mal (20767875, `memoria[4].limit`): «El pliego no lo indica».
- Bien: `"limit": ""` y en `tips` «El pliego no fija extensión para la propuesta BIM; sí fija 40 páginas A4 para la memoria».
- Mal (primer borrador de 20780006): «Sin límite de páginas».
- Bien (la versión corregida de esa ficha): `"limit": ""` en Seguridad y salud y la frase en `tips`.

### 4.4 Partidas que suman más que el PEM y porcentajes mal calculados (4 + 1 fichas)

**Qué pasa.** Casos del revisor: «partidas suman 1.212.031 € de un PEM de 1.170.521 €» (+3,5 %), «43.545 € de 41.633 €» (+4,6 %), «1.888.891 € de 1.868.891 €» (+1,07 %: justo por encima de la tolerancia del 1 %) y «309.264 € de 237.021 €» (+30 %). Además, una ficha con `pct` ≠ `eur`/PEM en cinco capítulos (03 Red de media tensión, 08 Firmes, 06 Alumbrado, 02 Saneamiento, 05 Baja tensión).

**Por qué le pasa a DeepSeek.** Inferencia, porque las parejas de estas fichas no están entre las analizadas. Hay tres causas probables:

- Copia importes de la tabla del presupuesto que ya incluyen gastos generales y beneficio industrial (un +19 % sobre el PEM) y compara con el PEM sin ellos. La diferencia de 1,1 %–4,6 % apunta más a un subtotal o capítulo repetido.
- Suma capítulos y subcapítulos a la vez.
- Calcula el `pct` sobre el presupuesto base y no sobre el PEM.

**La técnica.**

1. Fija el PEM primero (paso 4 de la sección 3). Escribe su cita.
2. Copia solo las filas del mismo nivel (capítulos, no subcapítulos). Si el documento da «Capítulo 03 … 245.000 €» y debajo «03.01 …», copia el capítulo.
3. Suma al terminar. Si la suma pasa del PEM, busca el motivo: un subtotal copiado como capítulo, un capítulo duplicado, importes con gastos generales. Corrige la fila, no el PEM.
4. Si solo encuentras algunos capítulos, añade «Resto de capítulos (…)» con PEM menos la suma, `estimate: true`, y di en `text` qué incluye.
5. `pct = eur / PEM × 100`, con dos decimales. Calcúlalo por separado para cada fila.
6. Presta atención al orden: de mayor a menor.

**Comprobación final.** Anota: «Σ eur = X ≤ PEM = Y». Para cada fila, «eur / PEM × 100 = pct». Si la suma de `pct` es 100,00 ± 0,5 y todas las filas son medidas reales, comprueba que no has completado un hueco con una cifra inventada (4.5).

**Mal → Bien.**

- Mal: filas que suman 309.264 € con PEM 237.021 €.
- Bien: detectas que la suma es un 30 % superior, miras si el PEM es el de otro lote o si has contado GG+BI; si el PEM es correcto, retiras la fila que duplica y compruebas que ya es ≤ 237.021 €.
- Caso de PEM confundido con presupuesto base (20780006, versión corregida): `pem: 51538518.31` y una última fila «Gastos generales y beneficio industrial incluidos en el presupuesto base», 9.838.518,31 € (19,09 %), con texto «no son un oficio». Si el PEM es 51,5 M€, esa fila no puede existir: el 13 % + 6 % se suman al PEM, no están dentro. O el 51,5 M€ es el presupuesto base y el PEM es menor (≈ 43,3 M€ si no incluye IVA ni GG ni BI), o la fila está mal. Resuélvelo antes de escribirla.

### 4.5 Porcentaje sin importe e importes inventados (4 + varias fichas)

**Qué pasa.** Dos variantes que merecen el mismo tratamiento.

*Variante 1, la que el revisor ve.* `eur: null` y `pct` con valor: «Estructuras 30 %, Albañilería 12 %, Revestimientos 8 %, Cubiertas 7 %» (21017986), o «Movimiento de tierras y excavación (estimación)» y «Seguridad y salud…» en la 20854473 (primer borrador).

*Variante 2, la que no ve.* Rellenas `eur` aplicando un porcentaje inventado al PEM para que el revisor lo acepte. En 20854473 la versión corregida es: depósito y conducciones 75 % + tierras 10 % + estructura 8 % + equipos 4 % + varios 3 % = 100 %, con `estimate: true`. El primer ítem ya dice que incluye «movimiento de tierras, estructura e impermeabilización», y luego aparecen otra vez tierras y estructura. Es doble contabilidad, y se llegó a 100 % exacto con unos pesos que el pliego no da. En 20780006 las seis filas son estimaciones redondas (24 M€, 6,5 M€, 5,5 M€…), y la última se calcula por diferencia.

**Por qué le pasa a DeepSeek.** El check de arriba (`pct` sin `eur`) se corrige borrando el `pct`, pero el modelo prefiere «arreglar» el dato rellenando el `eur` con una cuenta. Pasa el revisor, pero publicamos cifras que nadie ha leído. Nuestra regla («nunca inventes un porcentaje sin importe», «añade una fila Resto») tiene una puerta de escape que el modelo usa demasiado.

**La técnica.**

1. Orden de preferencia para `trades`: (a) capítulos con importe real del presupuesto; (b) el proyecto da porcentajes o ratios reales (por ejemplo «13 % GG»); (c) no hay importes.
2. En el caso (c): `eur: null`, `pct: null`, `estimate: true`, y en `text` «sin importe porque el presupuesto por capítulos no se publica» (como la ficha de La Paz). Sin cifras. Ordena por relevancia cualitativa, no por importe.
3. Si hay unos pocos capítulos reales y el resto no, copia los reales y añade «Resto de capítulos»: es la única fila con importe calculado por diferencia, y debe decir qué incluye.
4. **Prohibido aplicar un porcentaje «típico» a todo el PEM.** Si lo haces, el texto ha de decir «estimación nuestra, no hay desglose» y el resultado debe llevar `estimate: true`. Y nunca debe sumar 100 % exacto con cinco filas redondas: es la señal de que has repartido el PEM por intuición.
5. No cuentes dos veces. Si una fila dice «incluye X», X no tiene fila propia.
6. Si tras aplicar 1–5 la ficha tiene más del 50 % de filas con `estimate`, el revisor da un aviso (−0,5). Es un coste menor que publicar cifras falsas. Acéptalo.

**Comprobación final.** Para cada fila con `estimate: true`: ¿hay en `text` una frase que dice de dónde sale el número? ¿Se puede rastrear a una página? Si no, pasa a `eur: null`.

**Mal → Bien.**

- Mal (21017986): `{"key": "estructura", "label": "Estructuras", "eur": null, "pct": 30, "estimate": true}` con el texto «el proyecto no da el total del capítulo en las páginas recibidas» (PPT 1093). El mismo texto dice que no hay dato y la fila da 30 %.
- Bien: `{"key": "estructura", "label": "Estructuras", "eur": null, "pct": null, "estimate": true, "text": "El proyecto no da el total del capítulo en las páginas recibidas (PPT 1093)."}`.
- Mal (20854473): cinco filas al 75/10/8/4/3 % con importes calculados y el primer ítem incluyendo tierras y estructura.
- Bien: una fila «Depósito y conducciones» con `eur: null` (en el borrador no hay desglose) y una frase que lo explique, o dos o tres filas reales si el PPT las trae. Si el PEM de 8.440.078,56 € es dato, está en `pem`; las filas, no.

### 4.6 Cantidades sin número (6 fichas)

**Qué pasa.** `qty: "m²"`, `qty: "ud"`. Casos: «Mortero de cal hidráulica NHL-5», «Camión grúa y retrocargo», «Juntas y tornillería», «Contenedores y gestión de fr…». El revisor falla cualquier `qty` no vacío sin dígito, y lo cita por etiqueta.

**Por qué le pasa a DeepSeek.** Sabe la unidad por el tipo de producto y no tiene la medición. En 21017986 las tres partidas (pavimento deportivo, revestimiento vinílico y trasdosado) vienen en el PPT con precio por m² y la medición total está en otro capítulo. DeepSeek escribió la unidad. Sonnet leyó el precio de proyecto (51,36 €/m², 31,94 €/m², 30,74 €/m²), lo puso en `spec` y dejó `qty: ""`.

**La técnica.**

1. Busca la medición en el presupuesto desglosado: la columna «Cantidad» o «Medición» de la partida. Cópiala con su unidad: «1.250 m²», «6 ud», «49,335 m²».
2. Si el producto aparece en el pliego sin medición (solo una descripción, o un precio unitario), `qty` es `""`. Nunca solo la unidad.
3. Los medios auxiliares (camión grúa, contenedores, juntas y tornillería) no son un producto con medición: o no los metas en `materials`, o ponlos con `qty` vacío. Un fabricante no los vende por el proyecto. Prefiere productos de los capítulos de mayor peso.
4. Usa `spec` para lo que sí tienes: clase, resistencia, norma, precio unitario, marcas literales (con «o equivalente» si lo dice).

**Comprobación final.** Recorre `materials`: cada `qty` o es `""` o empieza por un número. Después comprueba que la cifra procede de la medición, no de un total que has calculado.

**Mal → Bien.**

- Mal: `{"label": "Pavimento deportivo", "qty": "m²"}`.
- Bien: `{"label": "Pavimento deportivo", "qty": "", "spec": "Precio de proyecto: 51,36 €/m² (PPT 1305)"}`.

### 4.7 Sobres sin documentos y secciones obligatorias que faltan (2 + 13 fichas)

**Qué pasa.** `pro.envelopes` con tres sobres y alguno con `docs` vacío («sobres 3 con documentos» fallan dos fichas). Trece fichas se descartaron por «falta una sección obligatoria». Inferencia: son las mismas secciones que la guía exige (`envelopes`, `traps`, `plan`, `faq`) y que DeepSeek omite o deja vacías.

**Por qué le pasa a DeepSeek.** Los sobres se escriben tarde, cuando el razonamiento ya está agotado. La ficha de Sonnet para 21026999 tiene sobres completos aunque solo vio parte del pliego. En DeepSeek, cuando la salida se corta, lo primero que falta es lo último que se escribe.

**La técnica.**

1. Localiza la cláusula de presentación de ofertas («sobre», «archivo electrónico», «Documentación administrativa», «Criterios sujetos a juicio de valor», «Criterios evaluables mediante fórmulas»).
2. Para cada sobre escribe todos los documentos, cada uno con cita: DEUC, declaración responsable, compromiso de UTE, solvencia, memoria, programa de trabajo, proposición económica, mejoras. Suelen ser 3–8 por sobre.
3. Si el pliego sigue el modelo de dos sobres (administrativa + oferta), no inventes un tercero. Si hay uno solo electrónico, usa uno. «3 sobres» no es obligatorio; «todos los que hay, cada uno con sus documentos» sí.
4. Escribe los sobres **antes** que las trampas y el veredicto.
5. Si no puedes leer los documentos de un sobre (el Anexo no está en lo leído), escribe un documento «Por confirmar en el Anexo I (no incluido en lo leído)» con cita de donde se remite. No dejes `docs: []`.

**Comprobación final.** `len(envelopes) ≥ 1` y para cada uno `len(docs) ≥ 1`.

**Mal → Bien.**

- Mal: `{"name": "Sobre 3", "docs": []}`.
- Bien: `{"name": "Sobre 3 · Oferta económica y criterios de fórmula", "docs": [{"name": "Proposición económica (modelo del Anexo 7)", "cite": "PCAP 38"}, …]}`. (El nombre de los campos debe ser el que usa el esquema real. Aquí es solo ilustrativo.)

### 4.8 Criterios de adjudicación mal formados (ficha no maquetable) y reglas de la calculadora

**Qué pasa.**

- En 20767875 el renderizador falla con `KeyError: 'pts'` en `sum(c["pts"] for c in win["criteria"])`, porque `sections["win"].criteria` no se construyó. DeepSeek dejó los puntos repartidos en `verdict.text`, `summary` y `faq`.
- En 21038573 el primer criterio sale como «Oferta económica», 6 puntos, «juicio de valor», con el texto de los criterios ambientales: mezcla dos criterios. Los 40 puntos del precio se perdieron.
- En la calculadora aparecen: «los criterios suman N puntos ≠ N» (2 fichas), «falta el criterio de precio» (2 fichas más una con la regla de baja anormal), «algún lote no tiene presupuesto» (1), y 19 casos «(sin detalle)».

**Por qué le pasa a DeepSeek.** Escribe la prosa antes que la estructura, y los números quedan en la prosa. Cuando la salida es larga, un objeto mal cerrado rompe todo lo posterior (21038573: el error aparece en el carácter 9.378, con `},{` dentro de una cadena).

**La técnica.**

1. Antes de escribir nada, **haz la tabla de criterios** en tus notas: nombre | pts | fórmula o juicio de valor | subcriterios | umbral | cita. Suma los puntos. Debe dar 100.
2. Cada criterio debe tener precio aparte, con su fórmula literal (por ejemplo `Px = Pmáx × [1 − ((Pof − Pb) / PBL) × (1/VP)]`, VP = 1,50). Si la fórmula no se lee, di «La expresión exacta no se lee bien» y añade una pregunta para la Plataforma, como Sonnet en 21038573.
3. La regla de baja anormal tiene su campo: umbral literal («10 puntos porcentuales por debajo de la media»), no una paráfrasis.
4. Si el contrato tiene lotes, cada lote lleva su presupuesto.
5. Cada objeto de `criteria` cierra antes de abrir el siguiente. Escribe el JSON de un criterio, ciérralo, y solo entonces el siguiente. Las comillas dentro de una cadena van escapadas o, mejor, reformuladas con comillas angulares «».
6. `reglas.criteria`, `sections.win` y el gráfico llevan los mismos puntos.

**Comprobación final.** Suma `pts` (= 100), `judgement_pts` = suma de criterios de juicio de valor, hay un criterio de precio con fórmula, hay regla de baja anormal. Cada elemento de `criteria` tiene `name`, `pts`, `kind`, `how`.

**Mal → Bien.**

- Mal (20767875): «Se gana con el precio (40 puntos) y con tres mejoras… (15)… (12)… (8)» en `verdict.text`, sin array.
- Bien: nueve objetos (precio 40, mantenimiento 15, garantía 12, control de calidad 8, memoria 10, estudio 6, complementaria 4, calidad 3, BIM 2; suma 100) y luego el veredicto, que los resume.

### 4.9 Errores de fondo en el veredicto (21021530)

**Qué pasa.** El único texto que DeepSeek escribió en 21021530 tenía cinco errores: «24 meses (el pliego no fija plazo…)» cuando son 22 meses (PCAP 2); garantía provisional del 3 % cuando el cuadro dice que no hay; clasificación «grupo E» sin E-7-6; solvencia «facturar más de 20 M€» que es solo para empresas UE/EEE no clasificadas (PCAP 25); «50 de 100 puntos en juicio de valor» con el CO₂ incluido, cuando es de fórmula (3 sobre 8). El revisor dio OK al veredicto porque solo mira longitud y palabras clave.

**Por qué le pasa a DeepSeek.** Escribe el veredicto desde la memoria de lo que ha deliberado, no desde datos ya anotados. Aplica una condición alternativa a todos los casos. Reúne un total que no ha visto.

**La técnica.**

1. Un dato, un valor, una cita. Nunca una cifra con «no consta» al lado.
2. Plazo, garantías, importes y clasificación se copian del cuadro de características. Si un modelo de anexo dice otra cosa, el cuadro manda y la diferencia va a `errors`.
3. La clasificación se escribe completa: grupo-subgrupo-categoría («E-7-6»).
4. Antes de generalizar una condición, lee a quién se dirige («solo empresas UE/EEE no clasificadas», «en caso de UTE», «por terceros»).
5. Suma solo los puntos que has visto. El resto se declara no leído («64,5 puntos en el Anexo 8A, no leído»).
6. El veredicto son 4–6 frases y cada número está en `money`, `can` o `win`. Una cifra que sale de tu aritmética se marca «estimación nuestra».

**Comprobación final.** Cada cifra del veredicto aparece idéntica en el cuerpo de la ficha, con su cita.

**Mal → Bien.**

- Mal: «capacidad de facturar más de 20 M€ al año».
- Bien: «Con clasificación E-7-6 no se exige volumen de negocio. La exigencia de 1,5 × el valor anual medio (≈ 20,2 M€) es solo para empresas UE/EEE no clasificadas (PCAP 25)».

### 4.10 «No consta» cuando sí consta, y ausencias dadas por hechos (21038573, 20767875)

**Qué pasa.** En 21038573 escribe «el pliego no prevé visita», «no fija plazo ni canal» y «no se exige habilitación» con 61 de 121 páginas leídas. Cuatro de los siete ítems de `errors` son omisiones o suposiciones, no contradicciones (el 1,5 × valor estimado no es una incoherencia: encaja con el tope del art. 87.3 LCSP, según el propio análisis, que pide verificarlo). No advierte que «acopios hasta el 70 % (PCAP 91)» choca con «No se podrán realizar abonos a cuenta» (PCAP 51), que sí era una contradicción real. Y deja una cita rota: `"PCAP 13 · PCAP"`.

**Por qué le pasa a DeepSeek.** No distingue «no lo he visto» de «el pliego no lo dice». Y llena `errors` para llegar al número que la guía pide («todas las contradicciones que veas»).

**La técnica.**

1. Cuenta páginas leídas frente a páginas totales (`pages_sent`). Si la cobertura es parcial, toda ausencia se escribe «No consta en las páginas leídas».
2. Una contradicción es **dos citas que dicen cosas incompatibles**. Si no tienes dos citas, no es una contradicción: es una duda, y va a `advice` como pregunta a la Plataforma.
3. Haz los cinco cruces de la sección 3 (paso 7) y escribe solo lo que sale de ellos.
4. Cada cita es «CÓDIGO página» completa.
5. Traduce penalidades a euros: «0,50 € por cada 1.000 € del precio y día» sobre el precio del contrato.

**Comprobación final.** Cada fila de `errors` tiene dos citas. Cada «no consta» o «no se prevé» está acompañado de la cobertura de lectura.

**Mal → Bien.**

- Mal: «Visita: El pliego no prevé visita a la obra» con medio pliego leído.
- Bien: «No consta visita en las páginas leídas (61 de 121); confirmarlo en la cláusula de presentación de ofertas».

---

## 5. Gestión del razonamiento

**Qué ha pasado.** Tres de las cinco parejas terminaron sin JSON válido, y una cuarta con JSON roto:

| Pareja | Razonamiento (caracteres) | Tokens de salida | Llamadas | Tiempo | Resultado |
|---|---|---|---|---|---|
| 21038573 | 437.774 | 145.600 | 16 | 1.262 s | JSON roto en el carácter 9.378 |
| 21021530 | 463.260 | 145.600 | 16 | 1.804 s | JSON roto en el carácter 1.318 (solo `title` y `verdict`) |
| 21026999 | 449.490 | 145.600 | 16 | 1.213 s | Salida vacía |
| 20767875 | ~311.000 | 116.928 | 12 | 1.419 s | Ficha sin `win.criteria` |
| Sonnet, mismas licitaciones | | 23.747–50.476 | 2–3 | 228–708 s | Aprobadas |

DeepSeek razonó entre 6 y 19 veces más que Sonnet en tokens de salida y no escribió nada utilizable. Los `pages_sent` en 20767875 son idénticos, así que no es que necesite leer más.

**Reglas.**

1. **Lee con un cuaderno, no con un monólogo.** Cada vez que localices un dato, escribe una línea `dato → valor → cita` y sigue. No lo vuelvas a buscar ni a deducir.
2. **Tope de razonamiento por fase.** Orientativo: unos 30.000–40.000 caracteres antes de empezar el JSON (por ejemplo: cuadro de características, criterios, presupuesto, sobres, memoria). Si no tienes un dato en ese punto, escribe «no consta en las páginas leídas» y sigue. No hay un dato que valga 400.000 caracteres.
3. **Un dato que no cambia el resultado no se investiga.** Si dudas entre 14 y 15 trampas, escribe 8.
4. **No re-razones dentro del JSON.** Cuando empiece la salida, escribe y cierra cada objeto. No hay que reflexionar sobre cada fila.
5. **Orden fijo de escritura** (sección 3.2): datos duros → tablas → sobres, trampas, hitos y memoria → prosa. Si la salida se corta, que lo perdido sea lo prescindible (FAQ, detalle de `tips`), no los puntos de los criterios.
6. **Esqueleto primero.** Escribe una versión completa y mínima (todas las claves obligatorias con un valor válido) y luego enriquécela. Una ficha corta con el esquema completo se corrige; una ficha larga sin cerrar se descarta.
7. **Si te piden continuar, no repitas.** Continúa desde el último carácter. Cada continuación que reescribe lo anterior consume salida sin avanzar.
8. **Límites de extensión realistas.** La ficha de Sonnet más larga que tenemos (20767875) cabe en 28.313 tokens. Si vas por el doble, estás repitiendo.

**Señales de alarma.** Estás releyendo la misma página por tercera vez; has escrito más de cuatro párrafos de duda sobre un único campo; has decidido «verificarlo todo otra vez». En cualquiera de estos casos: fija el valor con lo que tienes, márcalo si es una estimación y avanza.

---

## 6. Lista de comprobación final antes de cerrar el JSON

Recorre la lista en este orden. Cada línea es una comprobación del revisor o del renderizador.

**Estructura**

- [ ] El JSON es un único objeto, con todas las llaves cerradas, sin comas finales, sin comentarios, comillas dobles, números sin separador de miles (7255862.55).
- [ ] No hay `},{` ni `}]` dentro de ninguna cadena. Las comillas internas están escapadas o reformuladas con «».
- [ ] Todas las secciones obligatorias existen: `verdict`, `sections` (what, money, can, win, when, risk, errors), `pro` (traps, envelopes, memoria, exec, partners), `obras` (pem, trades, materials, capacity, kind, tech), `faq`.

**Puntos y fechas**

- [ ] `win.criteria`: cada elemento con `name`, `pts`, `kind`, `how`. Suma = 100 y coincide con `reglas.criteria` y con el gráfico.
- [ ] Hay criterio de precio con fórmula, y regla de baja anormal.
- [ ] `judgement_pts` = suma de criterios de juicio de valor.
- [ ] Fecha de cierre idéntica en ficha, reglas y plan; ningún hito posterior al cierre; 5–8 hitos con fechas reales.
- [ ] `exec.go` es «sí», «no» o «depende».

**Obra**

- [ ] `pem` es la suma de capítulos (no el presupuesto base) o `null` explicado.
- [ ] Σ `eur` de `trades` ≤ PEM × 1,01. Cada `pct` = `eur` / PEM × 100. Ningún `pct` sin `eur`.
- [ ] Ninguna estimación con porcentaje «típico»; ningún concepto contado dos veces; ninguna fila con importe sin cita.
- [ ] Cada `qty` es `""` o empieza por un número.
- [ ] `tech.score` dentro de la banda del peso calculado; el cálculo está escrito en `tech.text`.
- [ ] Ningún ítem de `tech` con fotovoltaica o climatización sin «control», «monitorización» o «gestión».
- [ ] Clasificación completa (grupo-subgrupo-categoría) y subcontratación con porcentaje y cita, o «El pliego no lo limita» si de verdad no lo dice.

**Memoria, sobres, trampas**

- [ ] Cada `memoria[].limit` es `""` o lleva un dígito; sin frases del tipo «sin límite».
- [ ] Cada sobre tiene todos sus documentos.
- [ ] 7–10 trampas, al menos 2 rojas y 1 verde, todas con cita.

**Contenido**

- [ ] Cada cifra del veredicto aparece igual en el cuerpo, con cita.
- [ ] Ninguna cifra junto a «no consta».
- [ ] Cada «no consta» indica qué cobertura de pliego has leído.
- [ ] Cada fila de `errors` tiene dos citas que chocan.
- [ ] Todas las citas son «CÓDIGO página» completas (no `"PCAP 13 · PCAP"`).
- [ ] Sin relleno («sin duda», «cabe destacar», «en definitiva», «de vital importancia», «amplia experiencia»).

**Honestidad**

- [ ] No he ajustado ninguna cifra solo para que el revisor la acepte.
- [ ] Todo lo que es una estimación mía dice «estimación nuestra» y lleva `estimate: true`.

---

## 7. Lo que NO arregla una guía

Ordenado por prioridad (impacto × facilidad).

| Prioridad | Cambio | Tipo | Por qué |
|---|---|---|---|
| 1 | **Salida por secciones** (veredicto; money/can; win; traps; envelopes; plan/faq; obras) y guardar cada una al validarla. Si hay `stop=max_tokens`, pedir solo lo que falta. | (c) | Tres de cinco parejas terminaron sin ficha. Es la causa más cara: 16 llamadas y ~1.200–1.800 s por lote perdido. |
| 2 | **Tope de continuaciones (2–3) y esfuerzo de razonamiento bajo** para DeepSeek. Abortar y reenviar comprimido en lugar de continuar 16 veces. | (c) | Con 16 continuaciones no hay mejora: la salida ya no cabe. |
| 3 | **Unificar la selección de páginas** y garantizar que entran el cuadro de características, la cláusula de criterios y el anexo de reparto de puntos (el 8A en 21021530). En 21026999 DeepSeek recibió 28 de 73 páginas del PCAP y Sonnet 36. | (c) | Sin esas páginas, ni Sonnet ni DeepSeek pueden decir dónde se gana. |
| 4 | **Revisor: no pesar igual un error de estado que uno de contenido.** Hoy 21017986 saca 0,0 por «estado error», aunque diez comprobaciones estaban en `ok`. | (b) | El score no sirve para comparar modelos si un truncado vale lo mismo que un fallo de lectura. |
| 5 | **Revisor: no contar varias veces el mismo fallo** de límite de memoria (−2 por cada criterio afectado), y distinguir «límite ausente» de «límite sin buscar». | (b) | Un solo hábito de redacción hunde fichas por lo demás correctas. |
| 6 | **Revisor: comprobaciones cruzadas.** Plazo del veredicto = plazo de `money`; ninguna cifra junto a «no consta»; suma de puntos = 100; cada fila de `errors` con dos citas. | (b) | Hoy el revisor dio OK a un veredicto con cinco errores de fondo. |
| 7 | **Revisor: ciego con `pem = null`.** Pedir que `tech.score` se justifique de otra forma (importe base derivado) o marcar un aviso. | (b) | La ficha de La Paz pasó con `score: 55` sin que nada lo comprobara. |
| 8 | **Revisor: detectar importes inventados.** Avisar si la suma de filas `estimate` es exactamente el PEM, o si hay más de dos porcentajes redondos que suman 100. | (b) | Las versiones corregidas de 20854473 y 20780006 aprobaron con cifras que nadie leyó. |
| 9 | **Prompt general: definir PEM, presupuesto base y valorde licitación en una tabla** (sin IVA, con IVA, con GG y BI) y decir que el cuadro de características manda sobre los modelos de anexos. | (b) | Una parte de las partidas por encima del PEM (4 fichas) viene de esa confusión (inferencia). |
| 10 | **Prompt general: aclarar la regla del límite de memoria** («cifra literal o cadena vacía; la explicación va en `tips`») y la regla de «no inventes porcentajes» sin la puerta de escape de «estimate». | (b) | Son 9 y 4 incidencias de un único hábito. |
| 11 | **Prompt general: la tecnología se puntúa por su peso en el PEM**, con la tabla de bandas y un ejemplo resuelto dentro de las instrucciones. Hoy es un solo renglón de `cinco_formas.md`. | (b) | Es el fallo dominante (33). Si la tabla va en el prompt y no en una guía aparte, se aplica siempre. |
| 12 | **Registro de la calculadora: sustituir «(sin detalle)»** por el mensaje real. Hoy 19 incidencias no se pueden diagnosticar. | (b) | No sabemos qué falla en esos 19 casos. |
| 13 | **Registrar la causa del primer borrador** de las 115 fichas corregidas (hoy los fallos listados suman 63). | (b) | Faltan unas 52 fichas por explicar. |
| 14 | **Documentos sin legibles (45), saldo agotado (32), red o capacidad (9).** Preflight que compruebe saldo y legibilidad antes de lanzar el lote; reintento con espera para 429 y 5xx; cola para los lotes por saldo. | (c) | Son 86 lotes (21 % de 417) que ninguna guía recupera. |
| 15 | **Errores de maquetación** (`KeyError`, `AssertionError`): validar el esquema antes de renderizar, con mensaje que diga qué campo falta. | (c) | Los 9 casos de maquetación se leen hoy como un traceback. |

**Lo que no se debe hacer.** No aflojar el revisor para que aprueben más fichas. Lo que hay que hacer es que el revisor mida lo que de verdad importa (puntos que suman 100, citas completas, cifras no inventadas, coherencia entre veredicto y cuerpo) y que el proceso deje de tirar fichas por causas ajenas al modelo.

**Qué esperar de cada bloque.**

- La guía (secciones 3 a 6) ataca los fallos (a): unas 60 de las 63 incidencias del primer borrador y los errores de fondo que el revisor no ve. Reduce el trabajo de corrección, pero no recupera ningún lote descartado.
- Los cambios de proceso (prioridades 1 a 3, 14 y 15) recuperan lotes: hasta unos 55 de los 120 descartados (JSON cortado, página mal elegida, red), y los 77 de saldo y documentos si se previenen antes de lanzar.
- Los cambios del revisor (4 a 8, 12 y 13) no mejoran las fichas, mejoran lo que sabemos de ellas. Sin ellos, no se puede medir la guía con rigor.

---

## 8. Cómo medir si la guía funciona

### 8.1 Diseño del experimento

1. **Línea base congelada.** Toma la estadística actual: 296 publicadas, 115 corregidas (38,9 %), 33 fallos de tecnología, 9 de límite de memoria, 6 de cantidades, 4 de partidas sobre PEM, 4 de fotovoltaica o climatización, 4 de porcentaje sin importe, 2 de sobres, 1 de porcentajes. Guárdala con la fecha y la versión del revisor.
2. **Lote de prueba.** 60–80 licitaciones nuevas (o reprocesadas) con documentos legibles y saldo, procesadas con la guía. Si es posible, 20 de ellas también con el prompt antiguo (A/B), para separar el efecto de la guía del efecto de la mezcla de licitaciones.
3. **Misma versión del revisor** en ambos brazos. Si se cambia el revisor (prioridades 4 a 8), vuelve a puntuar la línea base con el nuevo y compara con ese.
4. **Un cambio cada vez.** Primero las guías, luego el proceso. Si cambian a la vez, no se sabe cuál mejoró qué.

### 8.2 Indicadores

| Indicador | Línea base | Objetivo (lote de prueba) |
|---|---|---|
| Fichas que pasan a la primera (de las publicadas) | ≈ 61 % (181/296; inferencia) | ≥ 85 % |
| Fichas que necesitan corrección | 38,9 % | < 15 % |
| Fallos de tecnología por 100 fichas | ≈ 11 (33/296) | ≤ 2 |
| Límite de memoria sin cifra por 100 | ≈ 3 | 0 |
| Cantidades sin número por 100 | ≈ 2 | 0 |
| Partidas sobre el PEM por 100 | ≈ 1,4 | 0 |
| Fotovoltaica o climatización como tecnología | 4 | 0 |
| Fichas con JSON cortado o inválido sobre lotes procesados | 12/417 (2,9 %), más los casos de 16 continuaciones | < 0,5 % |
| Llamadas por ficha (mediana) | sin dato; en las parejas fallidas, 12–16 | ≤ 4 |
| Caracteres de razonamiento (mediana) | 437.000–463.000 en los casos fallidos | < 100.000 |
| Nota media del revisor en fichas publicadas | sin dato | ≥ 9 |

### 8.3 Indicadores de calidad que el revisor no ve

El revisor aprueba fichas con cifras inventadas (20854473, 20780006) y con veredictos erróneos (21021530). Para medir esto hace falta una **auditoría humana o con Sonnet**, sobre una muestra de 20 fichas del lote de prueba:

- **Cifras sin respaldo.** Para cada `eur` de `trades` con `estimate: true`, ¿existe en el pliego un dato que lo respalde? Objetivo: 0 filas con porcentaje «típico» aplicado al PEM sin declararlo.
- **Datos duros del veredicto.** Plazo, clasificación, garantías y puntos coinciden con el cuadro de características. Objetivo: 0 discrepancias.
- **Ausencias.** Cuántos «no consta» o «no se prevé» resultan ser falsos tras leer el pliego completo. Objetivo: < 5 %.
- **Contradicciones.** De las filas de `errors`, cuántas tienen dos citas que de verdad chocan. Objetivo: ≥ 90 %.
- **Citas.** Porcentaje de citas con formato «CÓDIGO página» completo y que apuntan a una página que contiene el dato. Objetivo: ≥ 95 %.

### 8.4 Cómo interpretar los resultados

- **Si baja el fallo de tecnología pero no el de límite de memoria,** la guía funciona donde da una fórmula (4.1) y falla donde pide abstenerse (4.3). Entonces la regla del límite debe pasar al esquema o al revisor (prioridad 10), no seguir en prosa.
- **Si bajan los fallos del revisor pero sube el número de «estimaciones» en `trades`,** el modelo está maquillando. Revisa la sección 4.5 y endurece el detector de la prioridad 8.
- **Si sigue habiendo JSON cortados,** la guía no basta: aplica antes las prioridades 1 y 2.
- **Si la nota media sube pero la auditoría humana no mejora,** el revisor se ha quedado corto. Es el momento de implantar las comprobaciones cruzadas (prioridad 6).
- **Si DeepSeek iguala a Sonnet en el revisor (≥ 9) pero tiene más errores de fondo en la auditoría,** la decisión de usar el modelo barato debe tomarse con la auditoría, no con el revisor. El ahorro por ficha no compensa publicar un veredicto con el plazo equivocado.

### 8.5 Calendario sugerido

1. **Semana 1.** Cambios de proceso 1 a 3, 14 y 15, y los de revisor 4, 12 y 13. Sin guía todavía: así se mide cuánto mejora el proceso por sí solo.
2. **Semana 2.** Lote de prueba con la guía pegada en el prompt de sistema (secciones 3 a 6). Medir con 8.2.
3. **Semana 3.** Auditoría de 8.3 sobre 20 fichas. Revisión de las reglas que no han funcionado y paso al esquema o al revisor de lo que no cabe en prosa (4.3, 4.5).
4. **Semana 4.** Segunda ronda con los ajustes. Si se cumplen los objetivos de 8.2 y 8.3 en dos lotes consecutivos, DeepSeek pasa a producción para fichas de obra; si no, se queda en producción solo para las licitaciones sin tecnología (donde el fallo dominante de 4.1 no aplica) y las demás se reparten con Sonnet.
