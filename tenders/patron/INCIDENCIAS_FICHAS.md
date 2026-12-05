# Registro de incidencias: fichas de licitaciones de obra

Documento vivo de la carpeta de anclaje del proyecto tenders. Aquí se apunta cada problema que aparece, de cualquier tipo: el modelo, el revisor, el proceso, Fluence, el coste o la web. La idea es poder identificarlo y buscarle solución.
Cómo usarlo: cada incidencia lleva su número, fecha, tipo, impacto, evidencia, causa probable, solución propuesta y estado. Las incidencias nuevas se añaden al final y el estado se actualiza sin borrar nada.

Tipos: **MODELO** (razonamiento o lectura de la IA) · **REVISOR** (las reglas del control o del prompt) · **PROCESO** (descarga, lectura, maquetación) · **PROVEEDOR** (Fluence: saldo, red, límites) · **COSTE** · **DATOS** (lo que guardamos para aprender).

Estados: 🔴 abierta · 🟠 en curso · 🟢 resuelta · ⚪ aceptada (se convive con ella).

Última actualización: 5-12-2026. Datos sacados del repositorio `ullswater-calls`: registros de lotes en `tenders/fichas_batches`, `tenders/obras/cola_fallos*.json` y el `ai_usage.json` de cada ficha publicada.

---

## Resumen a 5-12-2026

| | Cifra |
|---|---|
| Fichas de obra de DeepSeek publicadas | 296 |
| … de ellas, publicadas tras una ronda de corrección | 115 (90 completas y 25 sin diagnóstico) |
| Licitaciones de obra procesadas por DeepSeek (registros de lotes) | 417 |
| … corregidas con éxito | 104 de 131 que necesitaron corrección |
| … descartadas | 120 (27 después de corregir y 93 antes) |
| Licitaciones en la cola de fallos | 118 (65 con 2 intentos y 53 con 1) |
| Saldo de Fluence (5-12, 08:00) | 6,10 $, con la recarga automática desactivada |

Causas de las fichas descartadas, según los lotes: documentos no legibles 45 · saldo agotado (402) 32 · sección obligatoria ausente 13 · JSON cortado o no válido 12 · red o capacidad de Fluence 9 · errores del programa (AssertionError o maquetación) 9.

Solo una parte de los fallos es de razonamiento del modelo. La mayoría son del proceso o del proveedor.

---

## INC-01 · Pliegos que no se pueden leer · PROCESO · 🔴
- **Impacto:** 45 licitaciones se quedaron sin ficha. Es la primera causa de fallo.
- **Evidencia:** `cola_fallos_motivo.json` dice «sin documentos legibles» (2-12 y 3-12).
- **Causa probable:** PDF escaneados sin texto, ZIP con formatos que no leemos (dwg, bc3), enlaces caídos o el cortafuegos de PLACSP.
- **Solución propuesta:** (1) guardar en cada fallo qué archivos había y por qué no se leyeron; (2) OCR para los PDF escaneados (la herramienta `pdftoppm` ya está instalada en el workflow); (3) leer el resumen por capítulos de los BC3; (4) reintentar con la descarga lenta del feed.

## INC-02 · Saldo de Fluence agotado (error 402) · PROVEEDOR / COSTE · 🔴
- **Impacto:** 32 fichas descartadas en los lotes de DeepSeek (36 en la cola de fallos). Cada vez que el saldo llega a cero, la cola entera falla en cadena.
- **Evidencia:** errores «fluence 402», recargas manuales de 20 $ (29-11, 4-12 y 4-12) y saldo de 6,10 $ el 5-12. La recarga automática está desactivada y no hay tarjeta guardada.
- **Causa:** el plan Plus incluye 31 $ al mes, y el gasto real ha sido de unos 55 $ en 8 días (panel de Fluence, 4-12).
- **Solución propuesta:** (1) activar la recarga automática con un tope mensual; (2) que el script se pare en el primer 402 en vez de quemar la cola (hoy sigue intentando ficha tras ficha); (3) avisar por correo o en el panel cuando el saldo baje de 5 $.

## INC-03 · El gasto que estima el script no coincide con el panel · COSTE · 🔴
- **Impacto:** el tope mensual de la cola (`FICHA_MONTH_MAX_USD` = 40 $) se calcula con la estimación del script. Si la estimación se queda corta, el tope no frena nada.
- **Evidencia:** `cola_gasto.json` apunta 3,43 $ en diciembre para 454 fichas de obra. El panel de Fluence marcaba unos 43 $ de DeepSeek en 8 días, aunque en esa cifra entran también las fichas de Portugal e Italia. Las pruebas de comparación guardan `cost_usd = 0` porque el script no conoce los precios.
- **Solución propuesta:** cuadrar cada semana el panel de Fluence (Informe de gasto) con los registros, y ajustar `FLUENCE_PRICES` o los precios de Sonnet en `ficha_ai.py`. Hay que confirmar qué parte del gasto es de obras, de TI de Italia y Portugal, y del chat.

## INC-04 · DeepSeek se pierde razonando y no escribe la ficha · MODELO · 🟠
- **Impacto:** salidas vacías o JSON cortado (12 en los lotes, 16 en la cola). Además, son las ejecuciones más largas y caras.
- **Evidencia:** licitación 21026999 (prueba `deepseek-check2`): 449.490 caracteres de razonamiento, 16 llamadas, 20 minutos y salida vacía (`stop=max_tokens`). La 21021530 se cortó en el carácter 1.319.
- **Causa:** con esfuerzo alto, DeepSeek V4.1 Flash gasta todo el límite de salida pensando antes de escribir.
- **Solución propuesta:** la guía de DeepSeek (sección «Gestión del razonamiento»), esfuerzo «medium» en obras y un tope de razonamiento. Si se pasa del tope, se corta y se le pide la ficha directamente.

## INC-05 · DeepSeek interpreta mal los límites de la memoria técnica y los puntos de los criterios · MODELO · 🟠
- **Impacto:** fue la razón por la que la cola de obras pasó a Sonnet el 4-12 (Emilio, PR #56).
- **Evidencia:** 9 primeros borradores con un «límite de la memoria sin cifra», y fichas con criterios inventados.
- **Causa:** en parte es de lectura del modelo y en parte del proceso (ver INC-06).
- **Solución en curso:** PR #67 «Guía DeepSeek». Sonnet (a través de Fluence) comparó 5 fichas fallidas de DeepSeek con las de Sonnet de la misma obra y escribió `GUIA_DEEPSEEK.md` (unas 8.800 palabras) y el añadido de prompt `guia_deepseek_prompt.md` (unas 670 palabras, ya conectado a `ficha_ai.py` para DeepSeek en obras). Falta medirla: relanzar 10–15 obras que suspendieron, con y sin guía.

## INC-06 · No se enviaban las páginas de los criterios de adjudicación · PROCESO · 🟢
- **Impacto:** en la muestra del 4-12, 2 de cada 10 fichas inventaron los criterios.
- **Causa:** al recortar un PCAP largo, a veces se perdían justo las páginas de los criterios.
- **Solución:** PR #56 (4-12). Los anexos del PCAP cuentan como núcleo y las páginas de criterios van primero.

## INC-07 · Instrucciones contradictorias sobre el límite de la memoria · REVISOR · 🟢 (en la PR)
- **Evidencia:** la regla general del prompt dice «Si un dato no aparece, dilo («El pliego no lo indica»)», pero para `pro.memoria.limit` pide «» (cadena vacía). DeepSeek obedece la primera regla y el revisor lo suspende (ficha 20767875: «El pliego no lo indica»; 21017986: «El PCAP no fija límite de páginas…»).
- **Solución:** `tidy_obras` deja vacío cualquier límite sin cifra antes del control. Conviene además aclarar la regla general del prompt («salvo en los campos que piden «»»).

## INC-08 · Fallos de aritmética: porcentajes, sumas y puntuación de tecnología · MODELO → resuelto en el código · 🟢 (en la PR)
- **Impacto:** fue el fallo más frecuente de los primeros borradores. Tecnología fuera de banda en 33 casos, porcentaje sin importe en 4, porcentaje distinto de importe/PEM en 1 y cantidades sin número en 6.
- **Solución:** `tidy_obras` en `ficha_ai.py` calcula el % de cada partida a partir del importe y del PEM, el importe a partir del % si falta, ajusta la puntuación de tecnología a su banda y vacía las cantidades sin número. Con esto, la ficha 21017986 pasa de 0 a 10 sin llamar al modelo, y en las 305 fichas de obra publicadas no empeora ninguna.
- **Pendiente:** las partidas que suman más que el PEM (4 casos). El código no sabe cuál sobra, así que eso lo sigue corrigiendo el modelo.

## INC-09 · Hojas de reglas que no pasan el control · MODELO / REVISOR · 🔴
- **Impacto:** 25 fichas de DeepSeek se publicaron sin la calculadora «¿puedes ganar esta licitación?».
- **Evidencia:** criterios que suman distinto de 100, falta el criterio de precio, algún lote sin presupuesto. En 19 casos no se guardó el motivo.
- **Solución propuesta:** (1) guardar siempre el motivo en `rules_check`; (2) cuadrar en código judgement_pts y la suma de criterios cuando la diferencia es de redondeo; (3) dar una ronda de corrección solo para las reglas.

## INC-10 · Fichas que no se pueden maquetar y errores del programa · PROCESO · 🔴
- **Impacto:** 4 errores de maquetación (`ficha_render.body`, `check_ficha` línea ~1011-1026) y 5 AssertionError sin mensaje.
- **Solución propuesta:** capturar el campo concreto que rompe el render y devolvérselo al modelo como un problema más («el campo X debe ser una lista»). Poner mensaje a los `assert`.

## INC-11 · Secciones obligatorias ausentes (obras, pro, faq) · MODELO · 🟠
- **Impacto:** 13 fichas.
- **Causa probable:** salida larga cortada antes de terminar, o el modelo cierra el JSON pronto. Le pasa también a Sonnet a través de Fluence: el 4-12 olvidó «reglas» en 2 de 6.
- **Solución propuesta:** pedir solo la sección que falta (como ya se hace con «reglas» en Sonnet) en lugar de descartar la ficha.

## INC-12 · Red y capacidad de Fluence (429, 5xx, 504) · PROVEEDOR · ⚪
- **Impacto:** 9 fichas en los lotes, más la incidencia del 1 y 2 de diciembre (PR #49, reintentos).
- **Mitigación actual:** una ficha cada 6 minutos, hasta 8 reintentos con espera de hasta 5 minutos (PR #56).

## INC-13 · Solo hay una ronda de corrección y no hay modelo de respaldo · PROCESO · 🔴
- **Impacto:** 27 fichas de DeepSeek se descartaron tras corregirse una vez, y se pagó todo su coste sin publicar nada.
- **Solución propuesta:** si DeepSeek sigue fallando después de corregir, que Sonnet rehaga solo esa ficha. Sale más barato que hacerlas todas con Sonnet. Se deja para cuando la cola vuelva a DeepSeek (hoy es Sonnet).

## INC-14 · No se guarda el primer borrador · DATOS · 🔴
- **Impacto:** de las 115 fichas corregidas solo sabemos qué falló, no qué escribió el modelo, y eso hace difícil aprender de los errores. Las parejas DeepSeek/Sonnet de la misma obra son solo 5.
- **Solución propuesta:** guardar `borrador_1.json` (solo los campos que fallaron) junto a `ai_usage.json`, y dejar que cada semana Sonnet haga 3 o 4 fichas de las mismas obras que DeepSeek, para tener parejas con las que comparar.

## INC-15 · Carpeta de anclaje fuera de este chat · OPERATIVA · ⚪
- La carpeta de anclaje del proyecto (`licitaciones-anclaje`, con `10_PATRON_DEEPSEEK` reflejando `tenders/patron`) está en los archivos del proyecto de Claude y no se puede abrir desde un chat fuera del proyecto. Este documento vive en `tenders/patron/` del repositorio, que es la copia maestra, y hay que subirlo también a la carpeta de anclaje.

## INC-16 · Límite de salida de Sonnet a través de Fluence (~20.000 tokens) · PROVEEDOR · 🟢
- Las respuestas se cortaban hacia los 16.700 o 20.000 tokens (pruebas del 29-11). Solucionado pegando las respuestas cortadas y pidiendo «reglas» aparte si faltan (PR #56).

## INC-17 · Respuestas vacías y errores de Sonnet a través de Fluence al escribir la guía · PROVEEDOR · ⚪
- **Fecha:** 5-12-2026 (workflow `guia-deepseek.yml`).
- **Evidencia:** en la primera ejecución, 3 de 7 respuestas llegaron sin texto (la guía maestra vacía) y se gastaron 2,24 $ casi sin resultado: Sonnet consumió los tokens «pensando». En la segunda, Fluence rechazó una vez el parámetro `thinking: disabled` (400), devolvió un 502 tras 125 s y una «refusal» vacía, y lo resolvió reintentando.
- **Mitigación:** el script reintenta las respuestas vacías, reutiliza los análisis ya buenos, no guarda guías de menos de 2.000 palabras y registra en el log los tipos de bloque de cada respuesta. Coste total de la guía: unos 3,20 $ (2,24 + 0,96).
- **Pendiente:** confirmar con Fluence cómo desactivar el razonamiento en su ruta de Anthropic; el mismo problema puede encarecer las fichas de Sonnet de la cola.
