"""Casos del lector de resultados que ya han dado problemas. python archivo/prueba.py"""
from evaluacion import evaluacion

fila = lambda *c: "<tr>" + "".join(f"<td><p>{x}</p></td>" for x in c) + "</tr>"
av = lambda h, f="2026-01-01": {"approvalDate": f, "content": h}
ok = 0


def comprobar(nombre, r, **esperado):
    global ok
    for k, v in esperado.items():
        assert (r or {}).get(k) == v, f"{nombre}: {k}={(r or {}).get(k)!r}, se esperaba {v!r}"
    ok += 1


# tabla con topics en columnas y celdas vacías: la cifra es la de SU columna
t = "<p>The results of the evaluation for each topic are as follows:</p><table>" + fila("", "PJ-02-1", "PJ-02-2", "PJ-02-4") + \
    fila("Number of proposals submitted (including proposals transferred from or to other calls)", "6", "42", "2") + \
    fila("Number of inadmissible proposals", "2", "1", "") + fila("Number of above-threshold proposals", "3", "18", "2") + \
    fila("Total budget requested for above-threshold proposals", "11.522.847,97 €", "17.048.000 €", "9.389.012,10 €") + \
    fila("Number of proposals retained for funding", "1", "4", "1") + "</table>"
comprobar("columnas", evaluacion("EU4H-2024-PJ-02-4", [av(t)]), ambito="topic", presentadas=2, inadmisibles=None, financiadas=1, importe_sobre_umbral=9389012)
# cifras en línea para varios topics sin tabla: no se adivina
comprobar("ambiguo", evaluacion("HORIZON-CL5-2026-02-D4-05", [av("<p>EVALUATION results</p><p>D4-04 D4-05</p><p>Number of proposals submitted: 50 56</p>")]), ambito="texto", presentadas=None)
# total de la call: nunca como cifra del topic
c = "<p>FLASH EVALUATION RESULTS</p><p>Number of proposals submitted: 15</p><p>Total funding requested for submitted proposals: EUR 70 408 991</p><p>Number of selected proposals: 8</p>"
comprobar("call", evaluacion("CEF-T-2021-SUSTMOBGEN-MOS-STUDIES", [av(c)]), ambito="convocatoria", presentadas=15, financiadas=8, importe_solicitado=70408991)
# lista sin la palabra «proposals»: solo si suma el total anunciado
l = "<p>{} proposals have been submitted. The breakdown per topic is: HORIZON-CL5-2026-10-D2-03: 22 HORIZON-CL5-2026-10-D6-01: 3</p>"
comprobar("lista", evaluacion("HORIZON-CL5-2026-10-D6-01", [av(l.format(25))]), ambito="topic", presentadas=3)
comprobar("lista que no suma", evaluacion("HORIZON-CL5-2026-10-D6-01", [av(l.format(99))]), ambito="texto")
# mismo código con cifras distintas: contradictorio, sin dato
comprobar("repetido", evaluacion("HORIZON-MISS-2021-CLIMA-02-01", [av("<p>17 proposals have been submitted. HORIZON-MISS-2021-CLIMA-02-01: 2 proposals HORIZON-MISS-2021-CLIMA-02-01: 15 proposals</p>")]), ambito="texto")
# más financiadas que presentadas: incoherente
comprobar("incoherente", evaluacion("A-2024-B-01", [av("<p>evaluation results A-2024-B-01</p><p>Number of proposals submitted: 3</p><p>Number of selected proposals: 9</p>")]), presentadas=None)
# tabla en millones sin decirlo: el importe se descarta
comprobar("millones", evaluacion("EU4H-2024-PJ-02-4", [av(t.replace("9.389.012,10 €", "9,4"))]), importe_sobre_umbral=None, presentadas=2)
assert evaluacion("X-2024-Y-01", [av("<p>The submission session is now available</p>")]) is None
print(f"{ok + 1} comprobaciones correctas")
