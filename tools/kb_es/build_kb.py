#!/usr/bin/env python3
"""Base de conocimiento de licitaciones de España para el chat de la web en español (Worker ullswater-ai, D1 «KB»).

Copia compacta, sin IA, de lo que ya está en Azure SQL (licitaciones_ti): licitaciones 2019-2026 con sus adjudicaciones,
las empresas que ofertaron y lo que leyó la IA (resumen, necesidad, motivo de adjudicación, tecnologías), y la compra
centralizada de Hacienda (DGRCC). Escribe un sqlite y un .sql listo para `wrangler d1 execute --file`.

  python tools/kb_es/build_kb.py azure out/            # desde Azure SQL (secretos AZURE_SQL_*)
  python tools/kb_es/build_kb.py sqlite <db> out/      # desde el sqlite 2026 (pruebas locales)

Tablas (todas kb_*):
  kb_lic   una fila por licitación (año, organismo, lugar, estado, importe, familias TI, resumen IA, enlace)
  kb_adj   una fila por lote adjudicado (ganador, NIF, pyme, importe, baja, nº ofertas) con datos de la licitación
           repetidos (año, organismo, comunidad, familias) para que las sumas por empresa u organismo no necesiten JOIN
  kb_ofe   empresas que ofertaron según los informes leídos por la IA (puntos, posición, oferta, baja, puntos fuertes/débiles)
  kb_ia    lectura IA por licitación: necesidad, solución, motivo de adjudicación, tecnologías y marcas (texto corto)
  kb_cb    contratos basados de la compra centralizada de Hacienda (2019-2026) y kb_cb_ofe sus ofertantes
  kb_fts   índice de texto (FTS5) sobre título, organismo, resumen y tecnologías
  kb_meta  fecha de la copia y recuentos
"""
import datetime as dt
import glob
import json
import os
import re
import sqlite3
import sys
import unicodedata

SCHEMA = """
CREATE TABLE kb_lic (n INTEGER PRIMARY KEY, id TEXT UNIQUE, anio INTEGER, fecha TEXT, fecha_limite TEXT, titulo TEXT, organismo TEXT, organismo_n TEXT,
  nivel TEXT, comunidad TEXT, provincia TEXT, municipio TEXT, estado TEXT, tipo TEXT, procedimiento TEXT, cpv TEXT, familias TEXT,
  importe REAL, fondos TEXT, lotes INTEGER, url TEXT, resumen TEXT);
CREATE TABLE kb_adj (lic TEXT, lote TEXT, resultado TEXT, fecha TEXT, anio INTEGER, ganador TEXT, ganador_n TEXT, nif TEXT, pyme INTEGER,
  importe REAL, presupuesto REAL, baja REAL, ofertas INTEGER, organismo TEXT, organismo_n TEXT, comunidad TEXT, familias TEXT, cpv TEXT, tipo TEXT);
CREATE TABLE kb_ofe (lic TEXT, lote TEXT, empresa TEXT, empresa_n TEXT, nif TEXT, admitida TEXT, puntos_tec REAL, puntos_eco REAL,
  puntos REAL, posicion INTEGER, oferta REAL, baja REAL, fuertes TEXT, debiles TEXT);
CREATE TABLE kb_ia (lic TEXT PRIMARY KEY, necesidad TEXT, solucion TEXT, motivo TEXT, tecnologias TEXT, criterios TEXT);
CREATE TABLE kb_cb (id TEXT, anio INTEGER, acuerdo TEXT, comprador TEXT, comprador_n TEXT, titulo TEXT, presupuesto REAL, importe REAL,
  ganador TEXT, ganador_n TEXT, invitadas INTEGER, ofertantes INTEGER);
CREATE TABLE kb_cb_ofe (contrato TEXT, empresa TEXT, empresa_n TEXT, oferto INTEGER, gano INTEGER);
CREATE TABLE kb_emp (n INTEGER PRIMARY KEY, nombre_n TEXT UNIQUE, nombre TEXT, nif TEXT, lotes INTEGER, importe REAL, anio_min INTEGER,
  anio_max INTEGER, pyme INTEGER, ofertas_leidas INTEGER, cb_ganados INTEGER);
CREATE VIRTUAL TABLE kb_emp_fts USING fts5(nombre, content = '', tokenize = 'unicode61 remove_diacritics 2');
CREATE TABLE kb_meta (k TEXT PRIMARY KEY, v TEXT);
CREATE VIRTUAL TABLE kb_fts USING fts5(texto, content = '', tokenize = 'unicode61 remove_diacritics 2');
CREATE INDEX kb_lic_anio ON kb_lic (anio);
CREATE INDEX kb_lic_org ON kb_lic (organismo_n);
CREATE INDEX kb_adj_lic ON kb_adj (lic);
CREATE INDEX kb_adj_gan ON kb_adj (ganador_n);
CREATE INDEX kb_adj_nif ON kb_adj (nif);
CREATE INDEX kb_adj_org ON kb_adj (organismo_n);
CREATE INDEX kb_adj_anio ON kb_adj (anio);
CREATE INDEX kb_ofe_lic ON kb_ofe (lic);
CREATE INDEX kb_ofe_emp ON kb_ofe (empresa_n);
CREATE INDEX kb_cb_gan ON kb_cb (ganador_n);
CREATE INDEX kb_cb_comp ON kb_cb (comprador_n);
CREATE INDEX kb_cb_ofe_c ON kb_cb_ofe (contrato);
CREATE INDEX kb_cb_ofe_e ON kb_cb_ofe (empresa_n);
"""


EMP_SQL = """
INSERT INTO kb_emp (nombre_n, nombre, nif, lotes, importe, anio_min, anio_max, pyme, ofertas_leidas, cb_ganados)
SELECT nn, max(nom), max(nif), sum(lotes), sum(imp), min(a0), max(a1), CASE WHEN max(py) IS NULL THEN NULL WHEN max(py) >= 0.5 THEN 1 ELSE 0 END, sum(ofe), sum(cb) FROM (
  SELECT ganador_n AS nn, ganador AS nom, nif, count(*) AS lotes, sum(importe) AS imp, min(anio) AS a0, max(anio) AS a1, avg(pyme) AS py, 0 AS ofe, 0 AS cb
    FROM kb_adj WHERE ganador_n IS NOT NULL AND ganador_n != '' GROUP BY ganador_n
  UNION ALL SELECT empresa_n, empresa, nif, 0, 0, NULL, NULL, NULL, count(*), 0 FROM kb_ofe WHERE empresa_n != '' GROUP BY empresa_n
  UNION ALL SELECT empresa_n, empresa, NULL, 0, 0, NULL, NULL, NULL, 0, sum(gano) FROM kb_cb_ofe WHERE empresa_n != '' GROUP BY empresa_n
) GROUP BY nn;
INSERT INTO kb_emp_fts (rowid, nombre) SELECT n, nombre_n FROM kb_emp;
"""


def norm(s):
    """Lower case, no accents, no company suffixes: what the Worker compares names against (same function there)."""
    s = unicodedata.normalize("NFD", str(s or "").lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9ñ]+", " ", s)
    s = re.sub(r"\b(s ?a ?u|s ?l ?u|s ?l|s ?a|sociedad anonima|sociedad limitada|slp|sau|slu|sl|sa|ute)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()


def num(v):
    try:
        return None if v in (None, "") else float(v)
    except (TypeError, ValueError):
        return None


def year(s):
    m = re.match(r"(\d{4})", str(s or ""))
    return int(m.group(1)) if m else None


def short(v, n):
    if v is None:
        return None
    if isinstance(v, (list, dict)):
        v = json.dumps(v, ensure_ascii=False)
    v = re.sub(r"\s+", " ", str(v)).strip()
    return v[:n] or None


class Azure:
    def __init__(self):
        sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tenders", "bi", "azure"))
        from load_azure import connect  # noqa: E402  (tenders/bi/azure on the BI branch, copied by the workflow)
        self.con = connect()

    def has(self, name):
        return self.con.cursor().execute("SELECT 1 FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_NAME = ?", name).fetchone() is not None

    def cols(self, name):
        return {r[0] for r in self.con.cursor().execute("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME = ?", name)}

    def rows(self, sql):
        cur = self.con.cursor()
        cur.execute(sql)
        names = [d[0] for d in cur.description]
        while True:
            chunk = cur.fetchmany(5000)
            if not chunk:
                break
            for r in chunk:
                yield dict(zip(names, r))


class Local:
    MAP = {"v_licitacion_todas": "licitacion", "v_resultado_todas": "resultado"}

    def __init__(self, path):
        self.con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)

    def _t(self, name):
        if self.con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (name,)).fetchone():
            return name
        return self.MAP.get(name, name)

    def has(self, name):
        return self.con.execute("SELECT 1 FROM sqlite_master WHERE name = ?", (self._t(name),)).fetchone() is not None

    def cols(self, name):
        return {r[1] for r in self.con.execute(f"PRAGMA table_info({self._t(name)})")}

    def rows(self, sql):
        for k, v in self.MAP.items():
            sql = sql.replace(f"dbo.{k}", self._t(k))
        sql = sql.replace("dbo.", "")
        cur = self.con.execute(sql)
        names = [d[0] for d in cur.description]
        for r in cur:
            yield dict(zip(names, r))


def pick(src, table, wanted):
    have = src.cols(table)
    return ", ".join(f"[{c}]" if c in have else f"NULL AS [{c}]" for c in wanted)


def build(src, out):
    os.makedirs(out, exist_ok=True)
    dbp = os.path.join(out, "kb_es.sqlite")
    if os.path.exists(dbp):
        os.remove(dbp)
    db = sqlite3.connect(dbp)
    db.executescript(SCHEMA)
    stats = {}

    # 1. Licitaciones 2019-2026 (2026 + histórico h_*, vista de Azure)
    L = "v_licitacion_todas" if src.has("v_licitacion_todas") else "licitacion"
    lic = {}
    cols = ["id", "titulo", "organismo", "nivel", "comunidad", "provincia", "municipio", "estado", "tipo_contrato", "procedimiento",
            "cpv_principal", "ti_familias", "valor_estimado", "presupuesto_sin_iva", "fondos_ue", "num_lotes", "url", "fecha_publicacion",
            "fecha_limite", "resumen"]
    for r in src.rows(f"SELECT {pick(src, L, cols)} FROM dbo.{L}"):
        i = str(r["id"])
        if i in lic:  # same tender in 2026 and the history: keep the 2026 (newer) row, which comes first in the view
            continue
        imp = num(r["valor_estimado"]) or num(r["presupuesto_sin_iva"])
        lic[i] = [i, year(r["fecha_publicacion"]), short(r["fecha_publicacion"], 10), short(r["fecha_limite"], 10), short(r["titulo"], 400),
                  short(r["organismo"], 200), norm(r["organismo"]), r["nivel"], r["comunidad"], r["provincia"], short(r["municipio"], 80),
                  r["estado"], r["tipo_contrato"], short(r["procedimiento"], 60), short(r["cpv_principal"], 12), short(r["ti_familias"], 80),
                  imp, short(r["fondos_ue"], 80), int(num(r["num_lotes"]) or 0) or None, short(r["url"], 400), short(r["resumen"], 600)]
    stats["licitaciones"] = len(lic)

    # 2. Lectura IA (2026 y lo leído del histórico; solo España)
    ia, tec = {}, {}
    if src.has("ia_licitacion"):
        c = src.cols("ia_licitacion")
        w = " WHERE pais IS NULL OR pais = 'ES' OR pais = 'es'" if "pais" in c else ""
        for r in src.rows(f"SELECT licitacion, resumen FROM dbo.ia_licitacion{w}"):
            i = str(r["licitacion"])
            if i in lic and r["resumen"]:
                lic[i][20] = short(r["resumen"], 900)  # the AI summary is better than the platform's
    if src.has("ia_tecnologia"):
        for r in src.rows(f"SELECT {pick(src, 'ia_tecnologia', ['licitacion', 'tecnologia', 'fabricante', 'producto'])} FROM dbo.ia_tecnologia"):
            i = str(r["licitacion"])
            if i in lic:
                t = " ".join(x for x in (r["tecnologia"], r["fabricante"], r["producto"]) if x)
                s = tec.setdefault(i, [])
                if t and t not in s and len(s) < 25:
                    s.append(short(t, 80))
    if src.has("ia_necesidad"):
        for r in src.rows(f"SELECT {pick(src, 'ia_necesidad', ['licitacion', 'problema', 'objetivos', 'solucion', 'motivo_adjudicacion'])} FROM dbo.ia_necesidad"):
            i = str(r["licitacion"])
            if i in lic:
                ia[i] = [i, short(" ".join(x for x in (r["problema"], r["objetivos"]) if x), 700), short(r["solucion"], 500),
                         short(r["motivo_adjudicacion"], 500), None, None]
    if src.has("ia_criterio"):
        crit = {}
        for r in src.rows(f"SELECT {pick(src, 'ia_criterio', ['licitacion', 'criterio', 'peso'])} FROM dbo.ia_criterio"):
            i = str(r["licitacion"])
            if i in lic:
                crit.setdefault(i, []).append(f"{short(r['criterio'], 80)} ({r['peso']})" if r["peso"] is not None else short(r["criterio"], 80))
        for i, v in crit.items():
            ia.setdefault(i, [i, None, None, None, None, None])[5] = short("; ".join(v[:15]), 700)
    for i, v in tec.items():
        ia.setdefault(i, [i, None, None, None, None, None])[4] = short("; ".join(v), 700)
    db.executemany("INSERT INTO kb_lic VALUES (" + ",".join("?" * 22) + ")", ([k] + v for k, v in enumerate(lic.values(), 1)))
    db.executemany("INSERT INTO kb_ia VALUES (?,?,?,?,?,?)", ia.values())
    # contentless index (rowid = kb_lic.n): only the index is stored, the text stays in kb_lic
    db.executemany("INSERT INTO kb_fts (rowid, texto) VALUES (?, ?)",
                   ((k, " ".join(x for x in (v[4], v[5], v[20], (ia.get(i) or [None] * 5)[4]) if x)) for k, (i, v) in enumerate(lic.items(), 1)))
    stats["lecturas_ia"] = len(ia)

    # 3. Adjudicaciones por lote
    R = "v_resultado_todas" if src.has("v_resultado_todas") else "resultado"
    n = 0
    batch = []
    cols = ["licitacion", "lote", "resultado", "fecha_adjudicacion", "fecha_formalizacion", "ganador", "ganador_nif", "ganador_pyme",
            "importe_sin_iva", "presupuesto_lote", "baja_pct", "num_ofertas"]
    for r in src.rows(f"SELECT {pick(src, R, cols)} FROM dbo.{R}"):
        i = str(r["licitacion"])
        l = lic.get(i)
        if not l:
            continue
        f = short(r["fecha_adjudicacion"] or r["fecha_formalizacion"], 10)
        pyme = r["ganador_pyme"]
        pyme = None if pyme in (None, "") else (1 if str(pyme).lower() in ("1", "true", "si", "sí") else 0)
        batch.append([i, short(r["lote"], 20), short(r["resultado"], 40), f, year(f) or l[1], short(r["ganador"], 200), norm(r["ganador"]) or None,
                      short(r["ganador_nif"], 20), pyme, num(r["importe_sin_iva"]), num(r["presupuesto_lote"]), num(r["baja_pct"]),
                      int(num(r["num_ofertas"]) or 0) or None, l[5], l[6], l[8], l[15], l[14], l[12]])
        if len(batch) >= 20000:
            db.executemany("INSERT INTO kb_adj VALUES (" + ",".join("?" * 19) + ")", batch); n += len(batch); batch = []
    db.executemany("INSERT INTO kb_adj VALUES (" + ",".join("?" * 19) + ")", batch); n += len(batch)
    stats["lotes_con_resultado"] = n

    # 4. Empresas que ofertaron (informes de valoración leídos por la IA)
    if src.has("ia_licitador"):
        cols = ["licitacion", "lote", "empresa", "nif", "admitida", "puntos_tecnicos", "puntos_economicos", "puntos_total", "posicion",
                "oferta", "baja_pct", "puntos_fuertes", "puntos_debiles"]
        rows = []
        for r in src.rows(f"SELECT {pick(src, 'ia_licitador', cols)} FROM dbo.ia_licitador"):
            i = str(r["licitacion"])
            if i in lic and r["empresa"]:
                rows.append([i, short(r["lote"], 20), short(r["empresa"], 200), norm(r["empresa"]), short(r["nif"], 20), short(r["admitida"], 10),
                             num(r["puntos_tecnicos"]), num(r["puntos_economicos"]), num(r["puntos_total"]), int(num(r["posicion"]) or 0) or None,
                             num(r["oferta"]), num(r["baja_pct"]), short(r["puntos_fuertes"], 300), short(r["puntos_debiles"], 300)])
        db.executemany("INSERT INTO kb_ofe VALUES (" + ",".join("?" * 14) + ")", rows)
        stats["ofertas_leidas"] = len(rows)

    # 5. Compra centralizada de Hacienda (DGRCC): contratos basados 2019-2026 con invitadas, ofertantes y ganador
    if src.has("cb_hist_contrato"):
        rows = [[str(r["id"]), int(num(r["anio"]) or 0) or None, short(r["am_sda"], 120), short(r["comprador"], 200), norm(r["comprador"]),
                 short(r["titulo"], 300), num(r["presupuesto"]), num(r["importe"]), short(r["ganador"], 200), norm(r["ganador"]) or None,
                 int(num(r["n_invitadas"]) or 0) or None, int(num(r["n_ofertantes"]) or 0) or None]
                for r in src.rows("SELECT * FROM dbo.cb_hist_contrato")]
        db.executemany("INSERT INTO kb_cb VALUES (" + ",".join("?" * 12) + ")", rows)
        stats["compra_centralizada"] = len(rows)
    if src.has("cb_hist_oferta"):
        rows = [[str(r["contrato"]), short(r["empresa"], 200), norm(r["empresa"]), 1 if str(r["oferto"]) in ("1", "True") else 0,
                 1 if str(r["gano"]) in ("1", "True") else 0] for r in src.rows("SELECT * FROM dbo.cb_hist_oferta")]
        db.executemany("INSERT INTO kb_cb_ofe VALUES (?,?,?,?,?)", rows)
        stats["compra_centralizada_ofertas"] = len(rows)

    # 6. Directorio de empresas (una fila por nombre normalizado) e índice de nombres: buscar una empresa lee pocas filas en D1
    db.executescript(EMP_SQL)
    stats["empresas"] = db.execute("SELECT count(*) FROM kb_emp").fetchone()[0]

    stats["sectores"] = os.environ.get("KB_SECTORES", "TI")
    stats["actualizado"] = dt.date.today().isoformat()
    stats["anios"] = [r[0] for r in db.execute("SELECT DISTINCT anio FROM kb_lic WHERE anio IS NOT NULL ORDER BY 1")]
    db.executemany("INSERT INTO kb_meta VALUES (?, ?)", [(k, json.dumps(v, ensure_ascii=False)) for k, v in stats.items()])
    db.commit()
    db.execute("VACUUM")
    db.close()
    write_sql(dbp, os.path.join(out, "kb_es.sql"))
    print(json.dumps(stats, ensure_ascii=False, indent=1))
    print("sqlite", os.path.getsize(dbp) // 1_000_000, "MB")


def stage(db2026, hist, extract_dirs, dgrcc, path):
    """Same tables as Azure SQL, built from the BI branch files (for runs whose branch cannot sign in to Azure):
    the 2026 sqlite, the history sqlite (artifact licitaciones-ti-hist), the AI readings (extract/*.json, extract_hist/*.json)
    and the DGRCC history (dgrcc/detalle_hist.json.gz). Same parsing as tenders/bi/azure/load_azure.py."""
    import glob
    import gzip
    if os.path.exists(path):
        os.remove(path)
    st = sqlite3.connect(path)
    st.execute(f"ATTACH '{db2026}' AS a")
    st.execute("CREATE TABLE v_licitacion_todas AS SELECT * FROM a.licitacion")
    st.execute("CREATE TABLE v_resultado_todas AS SELECT * FROM a.resultado")
    st.commit(); st.execute("DETACH a")
    if hist and os.path.exists(hist):
        st.execute(f"ATTACH '{hist}' AS h")
        for t, src in (("v_licitacion_todas", "licitacion"), ("v_resultado_todas", "resultado")):
            have = [r[1] for r in st.execute(f"PRAGMA main.table_info({t})")]
            hc = {r[1] for r in st.execute(f"PRAGMA h.table_info({src})")}
            st.execute(f"INSERT INTO {t} ({','.join(have)}) SELECT {','.join(c if c in hc else 'NULL' for c in have)} FROM h.{src}")
        st.commit(); st.execute("DETACH h")
    st.executescript("""CREATE TABLE ia_licitacion (licitacion, pais, resumen); CREATE TABLE ia_tecnologia (licitacion, tecnologia, fabricante, producto);
      CREATE TABLE ia_necesidad (licitacion, problema, objetivos, solucion, motivo_adjudicacion); CREATE TABLE ia_criterio (licitacion, criterio, peso);
      CREATE TABLE ia_licitador (licitacion, lote, empresa, nif, admitida, puntos_tecnicos, puntos_economicos, puntos_total, posicion, oferta,
        baja_pct, puntos_fuertes, puntos_debiles);""")
    sv = lambda v: json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v
    for d0 in extract_dirs:
        for f in sorted(glob.glob(os.path.join(d0, "*.json"))):
            if os.path.basename(f).startswith("it-"):
                continue
            try:
                j = json.load(open(f, encoding="utf-8"))
            except Exception:  # noqa: BLE001
                continue
            d = j.get("datos") if isinstance(j.get("datos"), dict) else {}
            lid = str(j.get("id") or "")
            if not lid or not d or (j.get("pais") or "ES") != "ES":
                continue
            st.execute("INSERT INTO ia_licitacion VALUES (?,?,?)", (lid, "ES", sv(d.get("resumen"))))
            for x in d.get("tecnologias") or []:
                if isinstance(x, dict):
                    st.execute("INSERT INTO ia_tecnologia VALUES (?,?,?,?)", (lid, sv(x.get("tecnologia")), sv(x.get("fabricante")), sv(x.get("producto"))))
            res = d.get("resultado") if isinstance(d.get("resultado"), dict) else {}
            for x in res.get("licitadores") or []:
                if isinstance(x, dict):
                    st.execute("INSERT INTO ia_licitador VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", [lid] + [sv(x.get(k)) for k in (
                        "lote", "empresa", "nif", "admitida", "puntos_tecnicos", "puntos_economicos", "puntos_total", "posicion", "oferta",
                        "baja_pct", "puntos_fuertes", "puntos_debiles")])
            nec = d.get("necesidad") if isinstance(d.get("necesidad"), dict) else {}
            sol = d.get("solucion_pedida") if isinstance(d.get("solucion_pedida"), dict) else {}
            if nec or sol or res.get("motivo_adjudicacion"):
                st.execute("INSERT INTO ia_necesidad VALUES (?,?,?,?,?)", (lid, sv(nec.get("problema")), sv(nec.get("objetivos")),
                                                                         sv(sol.get("descripcion")), sv(res.get("motivo_adjudicacion"))))
            for x in d.get("criterios") or []:
                if isinstance(x, dict):
                    st.execute("INSERT INTO ia_criterio VALUES (?,?,?)", (lid, sv(x.get("criterio")), sv(x.get("peso"))))
    hp = os.path.join(dgrcc, "detalle_hist.json.gz") if dgrcc else ""
    if hp and os.path.exists(hp):
        H = json.loads(gzip.decompress(open(hp, "rb").read()))

        def money(x):
            t = re.sub(r"[^\d,.\-]", "", str(x or ""))
            if "," in t and "." in t:
                t = t.replace(".", "").replace(",", ".") if t.rfind(",") > t.rfind(".") else t.replace(",", "")
            elif "," in t:
                t = t.replace(",", ".")
            try:
                return float(t)
            except ValueError:
                return None
        st.execute("CREATE TABLE cb_hist_contrato (id, anio, am_sda, comprador, titulo, presupuesto, importe, ganador, n_invitadas, n_ofertantes)")
        st.execute("CREATE TABLE cb_hist_oferta (contrato, empresa, invitada, oferto, gano)")
        for i, d in H.items():
            inv, ofe = d.get("inv") or [], d.get("ofe") or []
            st.execute("INSERT INTO cb_hist_contrato VALUES (?,?,?,?,?,?,?,?,?,?)", (i, int(i.split("/")[-1]) if i.split("/")[-1].isdigit() else None,
                       d.get("am"), d.get("comprador"), d.get("titulo"), money(d.get("pres")), money(d.get("imp")), d.get("adj"), len(inv), len(ofe)))
            for e in dict.fromkeys(inv + ofe):
                st.execute("INSERT INTO cb_hist_oferta VALUES (?,?,?,?,?)", (i, e, int(e in inv), int(e in ofe), int(e == d.get("adj"))))
    st.commit()
    st.close()


def lit(v):
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("'", "''") + "'"


class Parts:
    """SQL split into files of about KB_PART_MB (default 250 MB), always at a statement boundary: kb_es.sql, kb_es.2.sql..."""
    def __init__(self, sqlp, mb):
        self.base, self.lim, self.k, self.size, self.names = sqlp[:-4], mb * 1_000_000, 0, 0, []
        self.f = None
        self.next()

    def next(self):
        if self.f:
            self.f.close()
        self.k += 1
        name = self.base + (".sql" if self.k == 1 else f".{self.k}.sql")
        self.names.append(name)
        self.f, self.size = open(name, "w", encoding="utf-8"), 0

    def write(self, stmt):
        if self.size and self.size + len(stmt) > self.lim:
            self.next()
        self.f.write(stmt)
        self.size += len(stmt.encode("utf-8"))

    def close(self):
        self.f.close()


def write_sql(dbp, sqlp):
    """D1 import files: drop + create + INSERTs of up to 200 rows (D1 limits one statement to 100 KB); the text indexes are
    rebuilt inside D1 in slices of 50,000 rows so no single statement runs too long."""
    for old in glob.glob(sqlp[:-4] + ".*.sql"):
        os.remove(old)
    db = sqlite3.connect(dbp)
    f = Parts(sqlp, int(os.environ.get("KB_PART_MB", "250")))
    f.write("".join(f"DROP TABLE IF EXISTS {t};\n" for t in ("kb_fts", "kb_emp_fts", "kb_emp", "kb_lic", "kb_adj", "kb_ofe", "kb_ia", "kb_cb", "kb_cb_ofe", "kb_meta")))
    f.write(SCHEMA.strip() + "\n")
    for t in ("kb_lic", "kb_adj", "kb_ofe", "kb_ia", "kb_cb", "kb_cb_ofe", "kb_emp", "kb_meta"):
        buf, size = [], 0
        for r in db.execute(f"SELECT * FROM {t}"):
            s = "(" + ",".join(lit(v) for v in r) + ")"
            if buf and (len(buf) >= 200 or size + len(s) > 90_000):
                f.write(f"INSERT INTO {t} VALUES " + ",".join(buf) + ";\n"); buf, size = [], 0
            buf.append(s); size += len(s)
        if buf:
            f.write(f"INSERT INTO {t} VALUES " + ",".join(buf) + ";\n")
    step = 50_000
    top = db.execute("SELECT coalesce(max(n), 0) FROM kb_emp").fetchone()[0]
    for a in range(0, top + 1, step):
        f.write(f"INSERT INTO kb_emp_fts (rowid, nombre) SELECT n, nombre_n FROM kb_emp WHERE n > {a} AND n <= {a + step};\n")
    # same text as in build()
    top = db.execute("SELECT coalesce(max(n), 0) FROM kb_lic").fetchone()[0]
    for a in range(0, top + 1, step):
        f.write("INSERT INTO kb_fts (rowid, texto) SELECT l.n, trim(coalesce(l.titulo, '') || ' ' || coalesce(l.organismo, '') || ' ' || "
                "coalesce(l.resumen, '') || ' ' || coalesce(i.tecnologias, '')) FROM kb_lic l LEFT JOIN kb_ia i ON i.lic = l.id "
                f"WHERE l.n > {a} AND l.n <= {a + step};\n")
    f.close()
    print("sql", [(os.path.basename(x), os.path.getsize(x) // 1_000_000) for x in f.names], "MB")


if __name__ == "__main__":
    if sys.argv[1] == "azure":
        build(Azure(), sys.argv[2])
    elif sys.argv[1] == "files":  # files <2026.sqlite> <hist.sqlite|-> <bi dir (extract, extract_hist, dgrcc)> <out>
        bi = sys.argv[4]
        os.makedirs(sys.argv[5], exist_ok=True)
        stp = os.path.join(sys.argv[5], "staging.sqlite")
        stage(sys.argv[2], None if sys.argv[3] == "-" else sys.argv[3], [os.path.join(bi, "extract"), os.path.join(bi, "extract_hist")],
              os.path.join(bi, "dgrcc"), stp)
        build(Local(stp), sys.argv[5])
        os.remove(stp)
    else:
        build(Local(sys.argv[2]), sys.argv[3])
