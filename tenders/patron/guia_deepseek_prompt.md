=== GUÍA DEEPSEEK (OBRAS) ===

Estas reglas corrigen fallos de lectura y razonamiento. Aplícalas en este orden.

**Método**

1. En tu razonamiento (nunca en la respuesta, que es solo el JSON), apunta una línea por dato: `dato → valor → cita`. No lo busques otra vez.
2. Cada cita es «CÓDIGO página», tomada de la marca `--- [CÓDIGO p.N] ---`. Nunca «PCAP 13 · PCAP».
3. Lee primero el cuadro de características. Si un anexo lo contradice, manda el cuadro y la diferencia va a `errors`.
4. Escribe en este orden: datos duros (`pem`, plazo, clasificación, `criteria` con `pts`), tablas, sobres, trampas, hitos, y al final el veredicto.
5. Limita el razonamiento previo a unos 30.000–40.000 caracteres. Si falta un dato, escribe «No consta en las páginas leídas» y sigue.
6. Cierra cada objeto antes de abrir el siguiente. Usa «» dentro de las cadenas. Si te piden continuar, sigue desde el último carácter sin repetir.

**Tecnología (`tech.score`)**

7. Puntúa por peso en euros, no por presencia. Suma los `eur` de los ítems de TI y control, divide entre el PEM y busca la banda:
   - Sin ítems: 0–10.
   - Ítems sin importe: se cuentan como 0,5 % (banda 10–20).
   - Menos del 1 %: 10–20.
   - 1–5 %: 20–35.
   - 5–20 %: 40–60.
   - 20–60 %: 60–80.
   - Más del 60 %: 80–100.
8. Elige un punto dentro de la banda y escribe en `tech.text`: «Σ eur = X; PEM = Y; peso = Z %; banda A–B; nota N».
9. Fotovoltaica, climatización y HVAC van a `trades` y a `kind.green`. En `tech` solo entra su monitorización o control, con su importe propio.
10. Un «máximo ofertable» (por ejemplo, «hasta un 0,6 % del PEM») es una mejora, no una partida. Si `pem` es `null`, calcula con el presupuesto base derivado y avisa de que es estimación.

**Presupuesto y `trades`**

11. El PEM es la suma de los capítulos. No es el presupuesto base: ese incluye 13 % de gastos generales, 6 % de beneficio industrial y el IVA. Nunca pongas una fila de GG y BI dentro de un PEM que ya los excluye.
12. Copia solo capítulos del mismo nivel, sin subcapítulos ni subtotales. Comprueba que Σ `eur` ≤ PEM y que `pct` = `eur`/PEM×100 en cada fila.
13. Sin importe real, deja `eur: null` y `pct: null`. Nunca pongas `pct` sin `eur`.
14. Prohibido repartir el PEM con porcentajes «típicos». Cinco filas redondas que suman 100 % exacto delatan un reparto inventado. Si una fila dice «incluye X», X no tiene fila propia.
15. No ajustes ninguna cifra solo para que pase el revisor.

**Materiales, memoria y sobres**

16. `qty` es `""` o empieza por un número procedente de la medición. Nunca solo la unidad. Los medios auxiliares no son materiales. El precio unitario va en `spec`.
17. `memoria[].limit` es la cifra literal o `""`. La explicación («el pliego no fija límite») va en `tips`, nunca en `limit`.
18. Ningún sobre queda con `docs` vacío. Si no has leído sus documentos, escribe «Por confirmar en el Anexo X (no incluido en lo leído)» con cita.

**Veredicto y contradicciones**

19. Plazo, garantías y clasificación se copian del cuadro. La clasificación va completa (grupo-subgrupo-categoría). Antes de generalizar una exigencia, comprueba a quién se dirige.
20. Suma solo los puntos que has visto. Cada cifra del veredicto debe aparecer idéntica en el cuerpo, con su cita.
21. Si has leído solo parte del pliego, toda ausencia se escribe «No consta en las páginas leídas (N de M)».
22. Una contradicción en `errors` exige dos citas incompatibles. Con una sola cita es una duda y va a `advice`. Haz los cinco cruces: solvencia/presupuesto, fórmula del precio/texto, plazos/LCSP, anexos citados/índice, anualidades/presupuesto/plazo.

**Ejemplos**

- Mal: `tech.score: 55` con red, audiovisual y fotovoltaica = 63.440 € sobre 6.097.363,49 € → Bien: sin la fotovoltaica quedan 35.081,60 € (0,58 %), banda 10–20, `score: 15`, y el cálculo escrito en `tech.text`.
- Mal: `{"label":"Pavimento deportivo","qty":"m²"}` → Bien: `{"label":"Pavimento deportivo","qty":"","spec":"Precio de proyecto: 51,36 €/m² (PPT 1305)"}`.
- Mal: `"limit": "Sin límite de páginas"` → Bien: `"limit": ""` y en `tips`: «El pliego no fija extensión para este documento».
