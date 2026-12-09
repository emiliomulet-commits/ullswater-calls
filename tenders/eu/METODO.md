# Metodología Ullswater de lectura de licitaciones europeas (guía de guías)

Versión del método: v2.5 (9-12-2026). Dos etapas: clasificación barata (tenders/eu/prompt_eu_triaje.md) y extracción compacta solo de TI (tenders/eu/prompt_eu.md), con pistas por reglas y control de marcas. Guías v2: https://claude.ai/artifact/JbyMuveF2QbbHpyyEqCSu6
Guías detalladas: https://claude.ai/artifact/8k4RfEnv1yFwGGS2txvDFw · Instrucciones de la IA: `tenders/eu/prompt_eu.md`
Programa: `tools/eu_read.py` · Prueba: `.github/workflows/eu-guias-test.yml` (se lanza al cambiar `tenders/eu/run.json`).

## Las 7 fases

| Fase | Pregunta | Guías | Quién | Salida | Tabla Azure |
| --- | --- | --- | --- | --- | --- |
| 1. Captar | ¿Qué licitaciones nuevas hay y cómo se enlazan? | 1 | Reglas | Ficha básica + JSON original de TED y F&T | eu_licitacion |
| 2. Filtrar | ¿Organismo europeo? ¿Es TI? | 2 | Reglas; IA solo en dudosos | Categoría de comprador y clase TI | eu_organismo, eu_licitacion |
| 3. Elegir documentos | ¿Qué se lee? | 3 | Reglas | Textos recortados (máx. 50.000 tokens) | eu_documento |
| 4. Leer y extraer | ¿Qué dice la licitación? | 4-9, 11, 12 | IA (DeepSeek V4.1 Flash, Fluence) | JSON con citas | eu_lectura_ia |
| 5. Validar | ¿Es correcto y verificable? | 10 | Reglas; modelo mayor si falla | JSON aprobado o en revisión | eu_lectura_ia.checks |
| 6. Guardar | ¿Dónde va cada dato? | 10 | Reglas | Filas | eu_lote, eu_criterio, eu_perfil, eu_tecnologia, eu_adjudicacion, eu_marco |
| 7. Mejorar | ¿Qué corregir en las guías? | 10 | Equipo | Nueva versión de las guías | versión en cada lectura |

## Paso a paso

1. Buscar novedades en TED (organismos europeos, CPV TI) y en el portal F&T desde la última ejecución. (G1)
2. Enlazar TED y F&T por número de publicación, enlace o referencia interna; guardar los JSON originales. (G1)
3. Clasificar el comprador por nombre. Nacional → parar y guardar motivo. Desconocido → cola de revisión. (G2)
4. Clasificar la clase TI (CPV + título; IA con título y descripción si hay duda). No TI → parar. Estudio digital → solo datos estructurados y parar. (G2)
5. Elegir documentos: correcciones y Q&A, invitación, pliego, especificaciones, lista de precios, anexos. Nunca plantillas, declaraciones, formularios ni contrato tipo. Abrir ZIP. Quitar duplicados e idiomas repetidos (queda el inglés). (G3)
6. Texto y recorte: fuera secciones administrativas por título; especificaciones ≤ 20.000 tokens; anexos técnicos: índice y primeras páginas salvo Excel (enteros); total ≤ 50.000 tokens. (G3)
7. Tope de gasto del lote: si se alcanza, parar y avisar. (G10)
8. Leer con IA con el prompt fijo (guías 2-12). Cada dato con cita {doc, sección}. (G4-9, G11, G12)
9. Validar: esquema, citas, pesos = 100, valor frente a TED, duraciones. Falla o confianza baja → segunda lectura con modelo mayor → si vuelve a fallar, revisión humana. (G10)
10. Guardar la lectura completa y repartir en tablas; registrar versión de guías, modelo, tokens y coste. (G10)
11. Adjudicaciones: al publicarse en TED, añadir ganadores por lote y enlazar. (G9)
12. Revisión humana de 20 licitaciones al azar por cada 1.000; errores por campo → nueva versión de las guías. (G10)

## Reglas de oro

1. Primero los datos estructurados, después la IA.
2. Filtrar antes de leer.
3. Leer solo lo que aporta.
4. Sin cita no hay dato.
5. Nunca inventar: lo que no está, vacío.
6. Las correcciones y respuestas mandan sobre el pliego.
7. Productos con todo su detalle: marca, modelo, especificaciones, cantidades (G11).
11. Cada licitación en su contexto: organismo, programa, régimen jurídico y marco contractual; un pedido dentro de un marco no es una oportunidad abierta (G12).
8. Mismas instrucciones para todas las licitaciones (el prompt fijo se cobra a precio de caché).
9. Todo se puede rehacer: se guardan originales y textos.
10. Tope de gasto en cada lote.

## Aprendizaje v2.4 → v2.5 (9-12-2026)

- v2.4 probó tres votos en la clasificación de la etapa 1. Sin mejora: la clase cambia entre dos lecturas en 16 de 100 (v2.3: 15). La variación viene sobre todo de la lectura completa al resolver los casos dudosos, y casi siempre en la frontera entre no_ti, estudio_digital y ti_parcial (comunicación, audiovisual, estudios con web).
- Ninguna licitación claramente TI se pierde: las dudosas pasan a la lectura completa y se extraen sus productos. Frente a v1.4: 1.025 filas de producto (704), 490 con marca (354), 185 modelos (108), 1.527 especificaciones (826).
- v2.5: un solo voto (EU_VOTES=1), marca `alcance.frontera = true` cuando la clase se resuelve en la etapa 2, y presupuesto de tiempo por tanda (EU_TIME_BUDGET_MIN) para reanudar sin perder lo leído.
- Histórico (fases 4-5): tools/eu_make_list.py → tenders/eu/lista_historico.json (4.145 licitaciones, 41.045 documentos, más recientes primero); workflow eu-historico.yml (12 partes); tope 10 $ aprobado por Emilio.

## v2.5.1 (9-12-2026): ajustes tras el informe de diagnóstico
- Las lecturas con error ya no se guardan como lecturas: se reintentan al final de la tanda y, si vuelven a fallar, quedan en `lecturas_hist/_errores/` y la siguiente ejecución las vuelve a intentar. Sin saldo en Fluence (402), la parte se para.
- Coste en dólares reales: `uso.usd` = estimación de lista × `EU_COST_FACTOR` (1,7, medido en el panel de Fluence); `uso.usd_lista` guarda la estimación anterior. El tope de `run_hist.json` es ya en dólares reales (las lecturas anteriores se convierten con el mismo factor).
- Reintentos cortos (`FLUENCE_RETRY=short`): 10-40 s al azar, como mucho 4 min por etapa; después la licitación pasa al final de la cola.
- 6 partes en paralelo en lugar de 12; espera a que terminen las lecturas BI (misma cuenta de Fluence); relanzado automático hasta `relanzados_max` (tools/eu_hist_status.py).
- Opciones del modelo en `run_hist.json` / `run.json` → `oa_extra` (p. ej. razonamiento desactivado, tras la prueba con la muestra).
