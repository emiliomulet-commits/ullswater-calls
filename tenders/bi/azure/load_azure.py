#!/usr/bin/env python3
"""Carga la base BI de licitaciones TI 2026 en Azure SQL Database (oferta gratuita), para Metabase, Power BI o Excel.

  python tenders/bi/azure/load_azure.py <db.sqlite> <catalogo_ti_2026.json> <extract dir>

Conexión por variables de entorno (secretos de GitHub): AZURE_SQL_SERVER, AZURE_SQL_USER, AZURE_SQL_PASSWORD
y opcional AZURE_SQL_DB (por defecto licitaciones_ti). Cada carga rehace las tablas completas (dbo.*):
  licitacion, lote, resultado, criterio, documento, aviso           datos oficiales de la Plataforma
  catalogo, licitacion_tecnologia, resultado_tecnologia               catálogo TI (572 tecnologías) y dónde aparece
  ia_licitacion, ia_tecnologia, ia_perfil, ia_licitador, ia_criterio, ia_sla, ia_precio_ganador   lo leído por la IA
  v_ventas (vista)                                                     empresa x categoría x organismo con importe
"""
import glob
import json
import os
import sqlite3
import sys
import time

import pyodbc



def _as_dict(v):
    """Las fichas IA a veces traen texto donde se espera un objeto: usar {} en ese caso."""
    return v if isinstance(v, dict) else {}

def connect():
    srv = os.environ["AZURE_SQL_SERVER"].strip()
    if "." not in srv:
        srv += ".database.windows.net"
    db = os.environ.get("AZURE_SQL_DB", "licitaciones_ti").strip()
    drv = next((d for d in pyodbc.drivers() if "ODBC Driver 18" in d), None) or next(d for d in pyodbc.drivers() if "SQL Server" in d)
    cs = (f"DRIVER={{{drv}}};SERVER=tcp:{srv},1433;DATABASE={db};UID={os.environ['AZURE_SQL_USER'].strip()};"
          f"PWD={os.environ['AZURE_SQL_PASSWORD']};Encrypt=yes;TrustServerCertificate=no;Connection Timeout=60;")
    for i in range(6):  # a paused free database takes up to a minute to wake up
        try:
            return pyodbc.connect(cs, autocommit=False)
        except pyodbc.Error as e:
            print("conexión fallida, reintento:", str(e)[:200], flush=True)
            time.sleep(30)
    raise SystemExit("no se pudo conectar a Azure SQL")


def sqltype(vals, name):
    vs = [v for v in vals if v is not None]
    if vs and all(isinstance(v, bool) for v in vs):
        return "BIT"
    if vs and all(isinstance(v, int) and not isinstance(v, bool) for v in vs):
        return "BIGINT"
    if vs and all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in vs):
        return "FLOAT"
    n = max((len(str(v)) for v in vs), default=1)
    return f"NVARCHAR({max(16, min(4000, n * 2))})" if n <= 2000 else "NVARCHAR(MAX)"


def load(cur, table, cols, rows):
    rows = [[(json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v) for v in r] for r in rows]
    types = [sqltype([r[i] for r in rows], c) for i, c in enumerate(cols)]
    cur.execute(f"IF OBJECT_ID('dbo.{table}', 'U') IS NOT NULL DROP TABLE dbo.{table}")
    cur.execute(f"CREATE TABLE dbo.{table} (" + ", ".join(f"[{c}] {t}" for c, t in zip(cols, types)) + ")")
    if rows:
        cur.fast_executemany = True
        q = f"INSERT INTO dbo.{table} (" + ", ".join(f"[{c}]" for c in cols) + ") VALUES (" + ", ".join("?" * len(cols)) + ")"
        for i in range(0, len(rows), 5000):
            cur.executemany(q, rows[i:i + 5000])
    print(f"{table}: {len(rows):,} filas", flush=True)


def main(dbp, catp, extract, textos=None):
    con = connect()
    cur = con.cursor()
    s = sqlite3.connect(dbp)
    for t in ("licitacion", "lote", "resultado", "criterio", "documento", "aviso"):
        try:
            q = s.execute(f"SELECT * FROM {t}")
        except sqlite3.OperationalError:
            continue
        cols = [d[0] for d in q.description]
        load(cur, t, cols, [list(r) for r in q.fetchall()])
        con.commit()
    if catp and os.path.exists(catp):
        cj = json.load(open(catp, encoding="utf-8"))
        load(cur, "catalogo", ["entrada", "familia", "familia_nombre", "subcategoria", "clase", "nombre", "licitaciones_2026", "importe_licitado"],
             [[i, e["familia"], e["familia_nombre"], e["subcategoria"], e["clase"], e["nombre"], e["licitaciones"], e["importe"]] for i, e in enumerate(cj["entradas"])])
        load(cur, "licitacion_tecnologia", ["licitacion", "entrada"], [[k, i] for k, v in cj["por_licitacion"].items() for i in v])
        load(cur, "resultado_tecnologia", ["licitacion", "lote", "empresa", "empresa_id", "organismo", "importe", "entrada"],
             [[v[0], v[1], v[2], v[3], v[4], v[5], i] for v in cj["ventas"] for i in v[6]])
        con.commit()
    il, it, ip, ilic, ic, isla, ipg, io = [], [], [], [], [], [], [], []
    ipc, inec = [], []  # extended format (2-dic): points per criterion of each bidder; need, solution, dates, why the winner won
    hist = os.path.join(os.path.dirname(extract.rstrip("/")), "extract_hist")  # 2019-2025 history read by the AI
    for f in sorted(glob.glob(os.path.join(extract, "*.json")) + glob.glob(os.path.join(hist, "*.json"))):
        j = json.load(open(f, encoding="utf-8"))
        d = j.get("datos") if isinstance(j.get("datos"), dict) else {}
        lid = j.get("id")
        u = j.get("uso") or {}
        il.append([lid, j.get("pais") or ("IT" if os.path.basename(f).startswith("it-") else "ES"), j.get("error"), d.get("es_ti"), d.get("contiene_tecnologia"), d.get("sector_comprador"), d.get("resumen"),
                   d.get("solvencia_economica"), d.get("solvencia_tecnica"), d.get("umbral_baja_anormal"), d.get("horario_servicio"),
                   d.get("ubicacion_datos"), d.get("normativa_exigida"), d.get("dudas"), j.get("checks"), u.get("usd"), u.get("segundos"), d])
        for x in d.get("tecnologias") or []:
            if isinstance(x, dict):
                c = x.get("cita") or {}
                it.append([lid] + [x.get(k) for k in ("familia", "subcategoria", "tecnologia", "texto_original", "fabricante", "producto", "modelo",
                           "version", "marca", "base_instalada", "momento", "tipo_compra", "cantidad", "unidad", "precio_unitario_max",
                           "importe_total", "especificaciones", "garantia", "integraciones", "normas", "lote")] + [c.get("doc"), c.get("pag")])
        for x in d.get("perfiles") or []:
            if isinstance(x, dict):
                ip.append([lid] + [x.get(k) for k in ("perfil", "num_personas", "dedicacion_pct", "horas", "tarifa_max_hora", "titulacion",
                           "experiencia_anios", "certificaciones", "modalidad", "lugar")])
        res = _as_dict(d.get("resultado"))
        for x in res.get("licitadores") or []:
            if isinstance(x, dict):
                ilic.append([lid] + [x.get(k) for k in ("lote", "empresa", "nif", "admitida", "motivo_exclusion", "puntos_tecnicos",
                             "puntos_economicos", "puntos_total", "posicion", "oferta", "anormalmente_baja", "justificada",
                             "baja_pct", "solucion_propuesta", "productos", "puntos_fuertes", "puntos_debiles", "valoracion")])
                for pc in x.get("puntos_por_criterio") or []:
                    if isinstance(pc, dict):
                        ipc.append([lid, x.get("lote"), x.get("empresa"), pc.get("criterio"), pc.get("puntos"), pc.get("maximo")])
        nec, sol, fe = _as_dict(d.get("necesidad")), _as_dict(d.get("solucion_pedida")), _as_dict(d.get("fechas"))
        cp = _as_dict(res.get("comparativa_precios"))
        if nec or sol or fe or res.get("motivo_adjudicacion"):
            inec.append([lid, nec.get("problema"), nec.get("situacion_actual"), nec.get("objetivos"), nec.get("enfoque"),
                         sol.get("descripcion"), sol.get("arquitectura"), sol.get("motivos_tecnologia"), res.get("motivo_adjudicacion")]
                        + [fe.get(k) for k in ("publicacion", "limite_ofertas", "apertura", "adjudicacion", "formalizacion", "inicio", "fin")]
                        + [cp.get(k) for k in ("presupuesto", "oferta_ganadora", "oferta_mas_baja", "oferta_mas_alta", "oferta_media")])
        for x in res.get("precios_ganador") or []:
            if isinstance(x, dict):
                ipg.append([lid, x.get("concepto"), x.get("precio"), x.get("unidad")])
        for x in d.get("criterios") or []:
            if isinstance(x, dict):
                ic.append([lid] + [x.get(k) for k in ("lote", "criterio", "tipo", "subtipo", "peso", "formula_precio")])
        for x in d.get("otros_datos") or []:
            if isinstance(x, dict):
                io.append([lid, x.get("dato"), x.get("valor")])
        for x in d.get("sla") or []:
            if isinstance(x, dict):
                isla.append([lid, x.get("indicador"), x.get("valor"), x.get("penalizacion")])
    num = lambda v: v if isinstance(v, (int, float)) and not isinstance(v, bool) else None
    for rows, idx in ((it, (13, 15, 16)), (ip, (2, 3, 4, 5, 7)), (ilic, (6, 7, 8, 9, 10, 13)), (ipg, (2,)), (ic, (5,)),
                      (ipc, (4, 5)), (inec, (16, 17, 18, 19, 20))):
        for r in rows:
            for k in idx:
                r[k] = num(r[k])
    load(cur, "ia_licitacion", ["licitacion", "pais", "error", "es_ti", "contiene_tecnologia", "sector_comprador", "resumen", "solvencia_economica",
                                "solvencia_tecnica", "umbral_baja_anormal", "horario_servicio", "ubicacion_datos", "normativa", "dudas", "avisos",
                                "coste_usd", "segundos", "json_completo"], il)
    load(cur, "ia_tecnologia", ["licitacion", "familia", "subcategoria", "tecnologia", "texto_original", "fabricante", "producto", "modelo", "version",
                                "marca", "base_instalada", "momento", "tipo_compra", "cantidad", "unidad", "precio_unitario_max", "importe_total",
                                "especificaciones", "garantia", "integraciones", "normas", "lote", "cita_doc", "cita_pag"], it)
    load(cur, "ia_perfil", ["licitacion", "perfil", "num_personas", "dedicacion_pct", "horas", "tarifa_max_hora", "titulacion", "experiencia_anios",
                            "certificaciones", "modalidad", "lugar"], ip)
    load(cur, "ia_licitador", ["licitacion", "lote", "empresa", "nif", "admitida", "motivo_exclusion", "puntos_tecnicos", "puntos_economicos",
                               "puntos_total", "posicion", "oferta", "anormalmente_baja", "justificada", "baja_pct", "solucion_propuesta",
                               "productos", "puntos_fuertes", "puntos_debiles", "valoracion"], ilic)
    load(cur, "ia_puntos_criterio", ["licitacion", "lote", "empresa", "criterio", "puntos", "maximo"], ipc)
    load(cur, "ia_necesidad", ["licitacion", "problema", "situacion_actual", "objetivos", "enfoque", "solucion", "arquitectura",
                               "motivos_tecnologia", "motivo_adjudicacion", "fecha_publicacion", "fecha_limite_ofertas", "fecha_apertura",
                               "fecha_adjudicacion", "fecha_formalizacion", "fecha_inicio", "fecha_fin", "presupuesto", "oferta_ganadora",
                               "oferta_mas_baja", "oferta_mas_alta", "oferta_media"], inec)
    load(cur, "ia_precio_ganador", ["licitacion", "concepto", "precio", "unidad"], ipg)
    load(cur, "ia_criterio", ["licitacion", "lote", "criterio", "tipo", "subtipo", "peso", "formula_precio"], ic)
    load(cur, "ia_sla", ["licitacion", "indicador", "valor", "penalizacion"], isla)
    load(cur, "ia_otros_datos", ["licitacion", "dato", "valor"], io)
    con.commit()
    # Views for Power BI: one flat table per question, buyer data already joined
    L = ("l.titulo, l.organismo, l.nivel, l.comunidad, l.provincia, l.estado, l.tipo_contrato, l.procedimiento, l.fecha_publicacion, "
         "COALESCE(l.valor_estimado, l.presupuesto_sin_iva) AS importe_licitacion, l.url")
    for v, q in (
        ("v_adjudicaciones", f"SELECT r.*, {L} FROM dbo.resultado r JOIN dbo.licitacion l ON l.id = r.licitacion"),
        ("v_tecnologias_ia", f"SELECT t.*, {L} FROM dbo.ia_tecnologia t JOIN dbo.licitacion l ON l.id = t.licitacion"),
        ("v_licitadores_ia", f"SELECT t.*, {L} FROM dbo.ia_licitador t JOIN dbo.licitacion l ON l.id = t.licitacion"),
        ("v_perfiles_ia", f"SELECT t.*, {L} FROM dbo.ia_perfil t JOIN dbo.licitacion l ON l.id = t.licitacion"),
        ("v_precios_ganador_ia", f"SELECT t.*, {L} FROM dbo.ia_precio_ganador t JOIN dbo.licitacion l ON l.id = t.licitacion"),
        ("v_puntos_criterio_ia", f"SELECT t.*, {L} FROM dbo.ia_puntos_criterio t JOIN dbo.licitacion l ON l.id = t.licitacion"),
        ("v_necesidad_ia", f"SELECT t.*, {L.replace('l.fecha_publicacion, ', '')} FROM dbo.ia_necesidad t JOIN dbo.licitacion l ON l.id = t.licitacion"),
        # 2019-2026 together (history tables h_* from load_hist.py; skipped with a message if they are not there yet)
        ("v_licitadores_ia_todas", "SELECT t.*, l.titulo, l.organismo, l.comunidad, l.fecha_publicacion, l.origen FROM dbo.ia_licitador t "
                                   "JOIN dbo.v_licitacion_todas l ON l.id = t.licitacion"),
        ("v_tecnologias_ia_todas", "SELECT t.*, l.titulo, l.organismo, l.comunidad, l.fecha_publicacion, l.origen FROM dbo.ia_tecnologia t "
                                   "JOIN dbo.v_licitacion_todas l ON l.id = t.licitacion"),
        ("v_puntos_criterio_ia_todas", "SELECT t.*, l.titulo, l.organismo, l.fecha_publicacion, l.origen FROM dbo.ia_puntos_criterio t "
                                       "JOIN dbo.v_licitacion_todas l ON l.id = t.licitacion"),
        ("v_necesidad_ia_todas", "SELECT t.*, l.titulo, l.organismo, l.comunidad, l.origen FROM dbo.ia_necesidad t "
                                 "JOIN dbo.v_licitacion_todas l ON l.id = t.licitacion"),
    ):
        try:
            cur.execute(f"CREATE OR ALTER VIEW dbo.{v} AS {q}")
            con.commit()
        except Exception as e:  # noqa: BLE001  a view never stops the load
            print(f"vista {v}: {str(e)[:200]}", flush=True)
    if catp and os.path.exists(catp):
        cur.execute("CREATE OR ALTER VIEW dbo.v_ventas AS SELECT r.empresa, r.empresa_id, r.organismo, c.familia_nombre AS familia, c.subcategoria, "
                    "c.nombre AS tecnologia, c.clase, r.licitacion, r.lote, r.importe FROM dbo.resultado_tecnologia r JOIN dbo.catalogo c ON c.entrada = r.entrada")
        con.commit()
    if textos and os.path.isdir(textos):
        load_texts(con, textos)
    if os.path.isdir(DGRCC):
        load_dgrcc(con, DGRCC)
    print("carga en Azure terminada", flush=True)


DGRCC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "dgrcc")


def load_dgrcc(con, folder):
    """Hacienda's central purchasing (tools/dgrcc_collect.py): register of based contracts, monthly open data with the
    invited companies and the companies that bid, and the catalogue (unit prices / admitted companies)."""
    import gzip
    import re
    rd = lambda n: json.loads(gzip.decompress(open(os.path.join(folder, n), "rb").read())) if os.path.exists(os.path.join(folder, n)) else None
    cur = con.cursor()
    R = rd("registro.json.gz")
    if R:
        cols = ["id", "tipo_registro", "nivel", "organo", "comprador", "am_sda", "fecha_adjudicacion", "fecha_modificacion", "fecha_resolucion",
                "invitadas", "adjudicataria", "importe_sin_iva", "titulo"]
        load(cur, "cb_registro", cols + ["anio"], [[r.get(c) for c in cols] + [int(str(r.get("fecha_adjudicacion") or "0")[:4] or 0) or None] for r in R])
    A = rd("atom.json.gz")
    if A:
        rows, ofs = [], []
        for a in A:
            for res in a["resultados"] or [{}]:
                g = res.get("ganador") or {}
                rows.append([a["id"], a["mes"], a["titulo"], a["expediente"], a["estado"], a["am_sda"], a["presupuesto"],
                             (a["comprador"] or {}).get("nombre"), (a["comprador"] or {}).get("cif"), a["comprador_dir3"],
                             len(a["invitadas"]), len(a["ofertantes"]), res.get("lote"), res.get("fecha"), g.get("nombre"), g.get("cif"), res.get("importe")])
            win = {(r.get("ganador") or {}).get("cif") for r in a["resultados"]}
            of = {p["cif"] or p["nombre"] for p in a["ofertantes"]}
            seen = {}
            for p in a["invitadas"] + a["ofertantes"]:
                k = p["cif"] or p["nombre"]
                if k in seen:
                    continue
                seen[k] = 1
                ofs.append([a["id"], p["nombre"], p["cif"], True, k in of, p["cif"] in win if p["cif"] else False])
        load(cur, "cb_contrato", ["id", "mes", "titulo", "expediente", "estado", "am_sda", "presupuesto", "comprador", "comprador_cif",
                                  "comprador_dir3", "n_invitadas", "n_ofertantes", "lote", "fecha_adjudicacion", "ganador", "ganador_cif", "importe"], rows)
        load(cur, "cb_oferta", ["contrato", "empresa", "cif", "invitada", "oferto", "gano"], ofs)
    C = rd("catalogo.json.gz")
    if C:
        rows = []
        for ac, v in C.items():
            for f in v["filas"]:
                f = f + [None] * (5 - len(f))
                ref, desc, precio, emp = f[0], f[1], f[-2], f[-1]
                try:
                    pr = float(str(precio).replace(",", "").replace("€", "").strip())  # "1234.56"
                except ValueError:
                    pr = None
                m = re.match(r"\d+\.(\d+)", ref or "")
                rows.append([ac, v["acuerdo"], ref, int(m.group(1)) if m else None, desc, pr, emp, "Excluído" in (desc or "")])
        load(cur, "cb_catalogo", ["acuerdo_id", "acuerdo", "referencia", "lote", "descripcion", "precio_sin_iva", "empresa", "excluida"], rows)
    H = rd("detalle_hist.json.gz")  # 2019-2026 IT second tenders: invited and bidding companies (DGRCC research thread)
    if H:
        def num(x):  # some values are "1.234,56", "1234.56" or junk like ",\r\n   "
            t = re.sub(r"[^\d,.\-]", "", str(x or ""))
            if "," in t and "." in t:
                t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
            elif "," in t:
                t = t.replace(",", ".")
            try:
                return float(t)
            except ValueError:
                return None
        rows, ofs = [], []
        for i, d in H.items():
            inv, ofe = d.get("inv") or [], d.get("ofe") or []
            rows.append([i, int(i.split("/")[-1]) if i.split("/")[-1].isdigit() else None, d.get("am"), d.get("comprador"), d.get("titulo"),
                         num(d.get("pres")), num(d.get("imp")), d.get("adj"), len(inv), len(ofe)])
            for e in dict.fromkeys(inv + ofe):
                ofs.append([i, e, e in inv, e in ofe, e == d.get("adj")])
        load(cur, "cb_hist_contrato", ["id", "anio", "am_sda", "comprador", "titulo", "presupuesto", "importe", "ganador", "n_invitadas", "n_ofertantes"], rows)
        load(cur, "cb_hist_oferta", ["contrato", "empresa", "invitada", "oferto", "gano"], ofs)
    con.commit()
    for v, q in (
        ("v_cb_hist_empresas", "SELECT c.anio, c.am_sda, o.empresa, SUM(CAST(o.oferto AS INT)) AS oferto, SUM(CAST(o.gano AS INT)) AS gano, "
                               "SUM(CASE WHEN o.gano = 1 THEN c.importe ELSE 0 END) AS importe_ganado FROM dbo.cb_hist_oferta o "
                               "JOIN dbo.cb_hist_contrato c ON c.id = o.contrato GROUP BY c.anio, c.am_sda, o.empresa"),
        ("v_cb_competencia", "SELECT o.*, c.mes, c.titulo, c.am_sda, c.presupuesto, c.comprador, c.importe, c.ganador FROM dbo.cb_oferta o "
                             "JOIN (SELECT id, MIN(mes) mes, MIN(titulo) titulo, MIN(am_sda) am_sda, MIN(presupuesto) presupuesto, MIN(comprador) comprador, "
                             "SUM(importe) importe, MIN(ganador) ganador FROM dbo.cb_contrato GROUP BY id) c ON c.id = o.contrato"),
        ("v_cb_empresas", "SELECT c.am_sda, o.empresa, MAX(o.cif) AS cif, COUNT(*) AS invitada, SUM(CAST(o.oferto AS INT)) AS oferto, "
                          "SUM(CAST(o.gano AS INT)) AS gano, CAST(SUM(CAST(o.gano AS INT)) AS FLOAT) / NULLIF(SUM(CAST(o.oferto AS INT)), 0) AS tasa_exito "
                          "FROM dbo.cb_oferta o JOIN (SELECT DISTINCT id, am_sda FROM dbo.cb_contrato) c ON c.id = o.contrato GROUP BY c.am_sda, o.empresa"),
        ("v_cb_ganado", "SELECT am_sda, ganador, ganador_cif, comprador, LEFT(mes, 7) AS mes, COUNT(*) AS contratos, SUM(importe) AS importe, "
                        "SUM(presupuesto) AS presupuesto FROM dbo.cb_contrato GROUP BY am_sda, ganador, ganador_cif, comprador, LEFT(mes, 7)"),
        ("v_cb_historico", "SELECT anio, am_sda, tipo_registro, nivel, COUNT(*) AS contratos, SUM(importe_sin_iva) AS importe FROM dbo.cb_registro "
                           "GROUP BY anio, am_sda, tipo_registro, nivel"),
        ("v_cb_precios", "SELECT acuerdo, lote, referencia, descripcion, empresa, precio_sin_iva FROM dbo.cb_catalogo WHERE precio_sin_iva > 0"),
        ("v_cb_admitidas", "SELECT acuerdo, lote, empresa, MAX(CAST(excluida AS INT)) AS excluida FROM dbo.cb_catalogo GROUP BY acuerdo, lote, empresa"),
        ("v_cb_en_placsp", "SELECT r.*, l.id AS licitacion_placsp FROM dbo.cb_registro r LEFT JOIN dbo.licitacion l "
                           "ON (CASE WHEN LEFT(l.expediente, 2) IN ('CE', 'CB') THEN SUBSTRING(l.expediente, 3, 64) ELSE l.expediente END) = r.id"),
    ):
        try:
            cur.execute(f"CREATE OR ALTER VIEW dbo.{v} AS {q}")
            con.commit()
        except Exception as e:  # noqa: BLE001
            print(f"vista {v}: {str(e)[:200]}", flush=True)
    print("compra centralizada cargada", flush=True)


def load_texts(con, folder):
    """Full text of every document read, page by page. Incremental: only tenders not loaded yet (the texts are large)."""
    import glob
    import gzip
    cur = con.cursor()
    cur.execute("IF OBJECT_ID('dbo.documento_texto') IS NULL CREATE TABLE dbo.documento_texto (licitacion NVARCHAR(64), doc NVARCHAR(64), "
                "nombre NVARCHAR(400), pagina INT, texto NVARCHAR(MAX))")
    con.commit()
    have = {r[0] for r in cur.execute("SELECT DISTINCT licitacion FROM dbo.documento_texto").fetchall()}
    cur.fast_executemany = True
    n = 0
    for f in sorted(glob.glob(os.path.join(folder, "**", "*.json.gz"), recursive=True)):
        j = json.loads(gzip.decompress(open(f, "rb").read()))
        if j["id"] in have:
            continue
        rows = [[j["id"], (d.get("code") or "")[:64], (d.get("name") or "")[:400], i, t]
                for d in j["docs"] for i, t in enumerate(d["pages"], 1) if t and t.strip()]
        if rows:
            cur.executemany("INSERT INTO dbo.documento_texto VALUES (?,?,?,?,?)", rows)
            con.commit()
        have.add(j["id"])
        n += 1
    print(f"documento_texto: {n} licitaciones nuevas", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else None, sys.argv[3] if len(sys.argv) > 3 else "tenders/bi/extract",
         sys.argv[4] if len(sys.argv) > 4 else None)
