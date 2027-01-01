#!/usr/bin/env python3
"""Actualización diaria de la base de licitaciones de España (D1 licitaciones-es-todo) sin rehacerla. Sin IA.

  actualizar.py <carpeta con t-*.json.gz de todo_month.py> <desde AAAA-MM-DD…> <salida.sql>

Toma solo lo actualizado en la Plataforma desde la última carga y escribe un .sql que:
  - añade las licitaciones nuevas y actualiza las que ya estaban (conserva el resumen de la IA y cualquier dato que hoy falte);
  - sustituye las adjudicaciones de una licitación solo si el anuncio nuevo trae resultados: un resultado guardado nunca se pierde;
  - recalcula las empresas afectadas y mantiene los dos índices de texto.
Se puede ejecutar dos veces con el mismo resultado. kb_meta.hasta guarda hasta dónde se ha leído.
"""
import glob
import gzip
import json
import os
import sys
from datetime import date

from build_kb import lit, norm, num, short, year
from todo_month import LIC, RES

COL = ["id", "anio", "fecha", "fecha_limite", "titulo", "organismo", "organismo_n", "nivel", "comunidad", "provincia", "municipio", "estado",
       "tipo", "procedimiento", "cpv", "familias", "importe", "fondos", "lotes", "url"]
ADJ = ["lic", "lote", "resultado", "fecha", "anio", "ganador", "ganador_n", "nif", "pyme", "importe", "presupuesto", "baja", "ofertas",
       "organismo", "organismo_n", "comunidad", "familias", "cpv", "tipo"]
TEXTO = "trim(coalesce({l}.titulo, '') || ' ' || coalesce({l}.organismo, '') || ' ' || coalesce({l}.resumen, '') || ' ' || coalesce(i.tecnologias, ''))"


def fila_lic(v):
    r = dict(zip(LIC, v))
    return [str(r["id"]), year(r["fecha_publicacion"]), short(r["fecha_publicacion"], 10), short(r["fecha_limite"], 10), short(r["titulo"], 400),
            short(r["organismo"], 200), norm(r["organismo"]), r["nivel"], r["comunidad"], r["provincia"], short(r["municipio"], 80), r["estado"],
            r["tipo_contrato"], short(r["procedimiento"], 60), short(r["cpv_principal"], 12), short(r["ti_familias"], 80),
            num(r["valor_estimado"]) or num(r["presupuesto_sin_iva"]), short(r["fondos_ue"], 80), int(num(r["num_lotes"]) or 0) or None, short(r["url"], 400)]


def fila_adj(v, l):
    r = dict(zip(RES, v))
    f = short(r["fecha_adjudicacion"] or r["fecha_formalizacion"], 10)
    py = r["ganador_pyme"]
    py = None if py in (None, "") else (1 if str(py).lower() in ("1", "true", "si", "sí") else 0)
    return [l[0], short(r["lote"], 20), short(r["resultado"], 40), f, year(f) or l[1], short(r["ganador"], 200), norm(r["ganador"]) or None,
            short(r["ganador_nif"], 20), py, num(r["importe_sin_iva"]), num(r["presupuesto_lote"]), num(r["baja_pct"]), int(num(r["num_ofertas"]) or 0) or None,
            l[5], l[6], l[8], l[15], l[14], l[12]]


def inserta(tabla, filas):
    out, buf, tam = [], [], 0
    for r in filas:
        s = "(" + ",".join(lit(v) for v in r) + ")"
        if buf and (len(buf) >= 200 or tam + len(s.encode()) > 80_000):
            out.append(f"INSERT INTO {tabla} VALUES " + ",".join(buf) + ";")
            buf, tam = [], 0
        buf.append(s)
        tam += len(s.encode())
    if buf:
        out.append(f"INSERT INTO {tabla} VALUES " + ",".join(buf) + ";")
    return out


def main(src, desde, out):
    mejor, leidas = {}, 0
    for f in sorted(glob.glob(os.path.join(src, "**", "t-*.json.gz"), recursive=True)):
        for k, v in json.loads(gzip.decompress(open(f, "rb").read())).items():
            leidas += 1
            if v[0] > desde and v[0] >= mejor.get(k, ("",))[0]:
                mejor[k] = v
    lics, adjs, hasta = [], [], desde
    for upd, l, res in mejor.values():
        fl = fila_lic(l)
        lics.append(fl)
        adjs += [fila_adj(r, fl) for r in res]
        hasta = max(hasta, upd)
    s = ["DROP TABLE IF EXISTS inc_lic;", "DROP TABLE IF EXISTS inc_adj;", "DROP TABLE IF EXISTS inc_emp;",
         f"CREATE TABLE inc_lic ({', '.join(COL)}, PRIMARY KEY (id));", f"CREATE TABLE inc_adj ({', '.join(ADJ)});", "CREATE INDEX inc_adj_lic ON inc_adj (lic);",
         "CREATE TABLE inc_emp (nn TEXT PRIMARY KEY);"]
    s += inserta("inc_lic", lics) + inserta("inc_adj", adjs)
    viejo, nuevo = TEXTO.format(l="l"), TEXTO.format(l="l")
    cambia = "(coalesce(x.titulo, l.titulo, '') != coalesce(l.titulo, '') OR coalesce(x.organismo, l.organismo, '') != coalesce(l.organismo, ''))"
    resto = [c for c in COL if c != "id"]
    s += [
        # 1. índice de texto: fuera el texto anterior de las que cambian de título u organismo
        "ALTER TABLE inc_lic ADD COLUMN idx INTEGER;",
        f"UPDATE inc_lic SET idx = 1 WHERE id IN (SELECT x.id FROM inc_lic x JOIN kb_lic l ON l.id = x.id WHERE {cambia});",
        "UPDATE inc_lic SET idx = 2 WHERE id NOT IN (SELECT l.id FROM inc_lic x JOIN kb_lic l ON l.id = x.id);",
        f"INSERT INTO kb_fts (kb_fts, rowid, texto) SELECT 'delete', l.n, {viejo} FROM inc_lic x JOIN kb_lic l ON l.id = x.id LEFT JOIN kb_ia i ON i.lic = l.id WHERE x.idx = 1;",
        # 2. licitaciones
        f"UPDATE kb_lic SET {', '.join(f'{c} = coalesce(x.{c}, kb_lic.{c})' for c in resto)} FROM inc_lic x WHERE x.id = kb_lic.id;",
        f"INSERT INTO kb_lic ({', '.join(COL)}) SELECT {', '.join(COL)} FROM inc_lic WHERE idx = 2;",
        f"INSERT INTO kb_fts (rowid, texto) SELECT l.n, {nuevo} FROM inc_lic x JOIN kb_lic l ON l.id = x.id LEFT JOIN kb_ia i ON i.lic = l.id WHERE x.idx IN (1, 2);",
        # 3. adjudicaciones (solo de las que traen resultados) y empresas afectadas, antes y después
        "INSERT OR IGNORE INTO inc_emp SELECT ganador_n FROM kb_adj WHERE ganador_n != '' AND lic IN (SELECT lic FROM inc_adj);",
        "INSERT OR IGNORE INTO inc_emp SELECT ganador_n FROM inc_adj WHERE ganador_n != '';",
        "DELETE FROM kb_adj WHERE lic IN (SELECT lic FROM inc_adj);",
        f"INSERT INTO kb_adj ({', '.join(ADJ)}) SELECT {', '.join(ADJ)} FROM inc_adj;",
        # 4. directorio de empresas
        "CREATE TABLE inc_sum AS SELECT a.ganador_n nn, max(a.ganador) nom, max(a.nif) nif, count(*) lotes, sum(a.importe) imp, min(a.anio) a0, max(a.anio) a1, "
        "CASE WHEN avg(a.pyme) IS NULL THEN NULL WHEN avg(a.pyme) >= 0.5 THEN 1 ELSE 0 END py FROM inc_emp e JOIN kb_adj a ON a.ganador_n = e.nn GROUP BY a.ganador_n;",
        "UPDATE kb_emp SET lotes = 0, importe = 0 WHERE nombre_n IN (SELECT nn FROM inc_emp WHERE nn NOT IN (SELECT nn FROM inc_sum));",
        "UPDATE kb_emp SET nombre = x.nom, nif = coalesce(x.nif, kb_emp.nif), lotes = x.lotes, importe = x.imp, anio_min = x.a0, anio_max = x.a1, pyme = coalesce(x.py, kb_emp.pyme) "
        "FROM inc_sum x WHERE x.nn = kb_emp.nombre_n;",
        "CREATE TABLE inc_nue AS SELECT nn FROM inc_sum WHERE nn NOT IN (SELECT e.nombre_n FROM inc_sum s JOIN kb_emp e ON e.nombre_n = s.nn);",
        "INSERT INTO kb_emp (nombre_n, nombre, nif, lotes, importe, anio_min, anio_max, pyme, ofertas_leidas, cb_ganados) SELECT nn, nom, nif, lotes, imp, a0, a1, py, 0, 0 FROM inc_sum WHERE nn IN (SELECT nn FROM inc_nue);",
        "INSERT INTO kb_emp_fts (rowid, nombre) SELECT n, nombre_n FROM kb_emp WHERE nombre_n IN (SELECT nn FROM inc_nue);",
        # 5. fecha y recuentos
        "INSERT OR REPLACE INTO kb_meta VALUES ('licitaciones', (SELECT count(*) FROM kb_lic));",
        "INSERT OR REPLACE INTO kb_meta VALUES ('lotes_con_resultado', (SELECT count(*) FROM kb_adj));",
        "INSERT OR REPLACE INTO kb_meta VALUES ('empresas', (SELECT count(*) FROM kb_emp));",
        "INSERT OR REPLACE INTO kb_meta VALUES ('anios', (SELECT json_group_array(anio) FROM (SELECT DISTINCT anio FROM kb_lic WHERE anio IS NOT NULL ORDER BY 1)));",
        f"INSERT OR REPLACE INTO kb_meta VALUES ('actualizado', {lit(json.dumps(date.today().isoformat()))});",
        f"INSERT OR REPLACE INTO kb_meta VALUES ('hasta', {lit(json.dumps(hasta))});",
        "DROP TABLE inc_lic;", "DROP TABLE inc_adj;", "DROP TABLE inc_emp;", "DROP TABLE inc_sum;", "DROP TABLE inc_nue;",
    ]
    s.insert(0, "DROP TABLE IF EXISTS inc_sum;\nDROP TABLE IF EXISTS inc_nue;")
    open(out, "w", encoding="utf-8").write("\n".join(s) + "\n")
    print(json.dumps({"leidas": leidas, "nuevas_o_cambiadas": len(lics), "lotes_con_resultado": len(adjs), "desde": desde, "hasta": hasta, "mb": round(os.path.getsize(out) / 1e6, 1)}))


if __name__ == "__main__":
    main(*sys.argv[1:4])
