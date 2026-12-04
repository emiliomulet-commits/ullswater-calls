#!/usr/bin/env python3
"""Panel BI de licitaciones TI 2026 (v1): a static, interactive dashboard built from tenders/bi/data/licitaciones_ti_2026.sqlite.

  python tenders/bi/panel/build_panel.py <db.sqlite> <out dir> [extract dir] [catalogo_ti_2026.json]

Writes <out>/index.html (the page, tenders/bi/panel/panel.html), <out>/data.json (one compact row per tender and per lot result,
filtered in the browser) and <out>/detalle/<n>.json (criteria, documents, lots and notices, loaded when a tender is opened).
With an extract dir (tenders/bi/extract, AI data), adds <out>/ia.json: technologies, profiles and bidders of the tenders read by the AI.
"""
import json


def dumps(o):
    """Compact JSON, without the U+FFFD left by badly encoded source text."""
    return json.dumps(o, ensure_ascii=False, separators=(",", ":")).replace("\ufffd", "")
import sqlite3
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SHARDS = 20
TIPO = {"supplies": "Suministro", "services": "Servicios", "works": "Obras"}
FAM = {"cloud": "Nube y centro de datos", "hw": "Servidores, almacenamiento y puestos", "net": "Redes y comunicaciones",
       "sec": "Ciberseguridad", "data": "Datos, analítica e IA", "sw": "Software y licencias", "dev": "Desarrollo y servicios digitales",
       "ops": "Soporte y outsourcing TI", "cctv": "Videovigilancia y seguridad IP"}


class Dict:
    def __init__(self):
        self.v, self.i = [], {}

    def __call__(self, s):
        s = s or ""
        if s not in self.i:
            self.i[s] = len(self.v)
            self.v.append(s)
        return self.i[s]


def main(db, out, extract=None, catalogo=None, pais="ES"):
    out = Path(out)
    (out / "detalle").mkdir(parents=True, exist_ok=True)
    c = sqlite3.connect(db)
    c.row_factory = sqlite3.Row
    D = {k: Dict() for k in ("org", "nivel", "ccaa", "prov", "estado", "tipo", "proc", "fam", "gan", "res", "sist")}
    lic, idx = [], {}
    for r in c.execute("SELECT * FROM licitacion ORDER BY fecha_publicacion"):
        fams = [f for f in (r["ti_familias"] or "").split(",") if f]
        idx[r["id"]] = len(lic)
        lic.append([r["id"], (r["titulo"] or "")[:220], D["org"](r["organismo"]), D["nivel"](r["nivel"]), D["ccaa"](r["comunidad"]),
                    D["prov"](r["provincia"]), D["estado"](r["estado"]), D["tipo"](TIPO.get(r["tipo_contrato"], r["tipo_contrato"])), D["proc"](r["procedimiento"]),
                    [D["fam"](FAM.get(f, f)) for f in fams], r["ti_senal"], r["presupuesto_sin_iva"] or r["valor_estimado"] or 0,
                    r["fecha_publicacion"] or "", r["num_lotes"] or 0, r["cpv_principal"] or "", r["url"] or "", D["sist"](r["sistema_contratacion"]),
                    r["fondos_ue"] or ""])
    res = []
    for r in c.execute("SELECT * FROM resultado"):
        if r["licitacion"] not in idx:
            continue
        res.append([idx[r["licitacion"]], r["lote"] or "", D["res"](r["resultado"]), D["gan"](r["ganador"]), r["ganador_id"] or "",
                    r["ganador_pyme"], r["importe_sin_iva"] or 0, r["baja_pct"], r["num_ofertas"], r["fecha_adjudicacion"] or "",
                    r["presupuesto_lote"] or 0])
    data = {"cols_lic": ["id", "titulo", "org", "nivel", "ccaa", "prov", "estado", "tipo", "proc", "fam", "senal", "importe", "pub",
                         "lotes", "cpv", "url", "sist", "fondos"],
            "cols_res": ["lic", "lote", "res", "gan", "gan_id", "pyme", "importe", "baja", "ofertas", "fecha", "presupuesto"],
            "dic": {k: v.v for k, v in D.items()}, "lic": lic, "res": res}
    # detailed IT catalogue (tenders/bi/catalogo/contar.py): entries found in each tender and in each awarded lot
    if catalogo and Path(catalogo).exists():
        cj = json.loads(Path(catalogo).read_text())
        data["cat"] = [[e["familia"], e["familia_nombre"], e["subcategoria"], e["clase"][0], e["nombre"]] for e in cj["entradas"]]
        pl = cj["por_licitacion"]
        for row in lic:
            row.append(pl.get(row[0], []))
        data["cols_lic"].append("tec")
        lotmap = {(v[0], v[1] or ""): v[6] for v in cj["ventas"]}
        for row in res:
            lid = lic[row[0]][0]
            row.append(lotmap.get((lid, row[1]), pl.get(lid, [])))
        data["cols_res"].append("tec")
    meta = json.loads((Path(db).parent / "resumen.json").read_text()) if (Path(db).parent / "resumen.json").exists() else {}
    data["meta"] = {"generado": meta.get("generado") or __import__("datetime").date.today().strftime("%d-%m-%Y"), "pais": pais,
                    "fuente": "ANAC Pubblicità Legale (datos abiertos)" if pais == "IT" else "Plataforma de Contratación del Sector Público (datos abiertos)"}
    (out / "data.json").write_text(dumps(data))
    # details, sharded by id
    shards = [dict() for _ in range(SHARDS)]
    def put(table, cols):
        for r in c.execute(f"SELECT * FROM {table}"):
            pid = r["licitacion"]
            if pid in idx:
                shards[int(pid) % SHARDS if str(pid).isdigit() else 0].setdefault(pid, {}).setdefault(table, []).append({k: r[k] for k in cols if k in r.keys()})
    put("lote", ["lote", "nombre", "presupuesto_sin_iva", "cpvs"])
    put("criterio", ["lote", "criterio", "tipo", "peso"])
    put("documento", ["tipo", "nombre", "url"])
    put("resultado", ["lote", "resultado", "ganador", "ganador_pyme", "importe_sin_iva", "presupuesto_lote", "baja_pct", "num_ofertas",
                      "oferta_mas_baja", "oferta_mas_alta", "fecha_adjudicacion", "fecha_formalizacion"])
    lcols = ["expediente", "organismo", "organismo_superior", "municipio", "procedimiento", "tramitacion", "sistema_contratacion",
             "presentacion", "cpvs", "valor_estimado", "presupuesto_sin_iva", "presupuesto_con_iva", "duracion", "duracion_unidad",
             "prorrogas", "fecha_limite", "criterio_adjudicacion", "fondos_ue", "clasificacion_exigida", "resumen"]
    for r in c.execute("SELECT * FROM licitacion"):
        pid = r["id"]
        shards[int(pid) % SHARDS if str(pid).isdigit() else 0].setdefault(pid, {})["ficha"] = {k: r[k] for k in lcols if k in r.keys() and r[k] not in (None, "")}
    for i, s in enumerate(shards):
        (out / "detalle" / f"{i}.json").write_text(dumps(s))
    # AI data (test of the extraction)
    if extract and Path(extract).exists():
        ia = {}
        for f in sorted(Path(extract).glob("*.json")):
            j = json.loads(f.read_text())
            d = j.get("datos")
            if isinstance(d, dict) and j["id"] in idx:
                ia[j["id"]] = {"tec": d.get("tecnologias") or [], "perf": d.get("perfiles") or [], "sla": d.get("sla") or [],
                               "lic": (d.get("resultado") or {}).get("licitadores") or [], "crit": d.get("criterios") or [],
                               "norm": d.get("normativa_exigida") or [], "sector": d.get("sector_comprador"), "resumen": d.get("resumen"),
                               "usd": (j.get("uso") or {}).get("usd"), "checks": j.get("checks") or []}
        # in parts of ~400 tenders: a single file outgrows the 16 MB per-file limit of the hosting
        (out / "ia").mkdir(exist_ok=True)
        for f in (out / "ia").glob("*.json"):
            f.unlink()
        keys, parts = sorted(ia), 0
        for i in range(0, len(keys), 400):
            (out / "ia" / f"{parts}.json").write_text(dumps({k: ia[k] for k in keys[i:i + 400]}))
            parts += 1
        (out / "ia" / "index.json").write_text(dumps({"partes": parts, "licitaciones": len(ia)}))
        (out / "ia.json").unlink(missing_ok=True)
    if pais == "ES":
        compra_centralizada(out)
    (out / "index.html").write_text((HERE / "panel.html").read_text(encoding="utf-8"), encoding="utf-8")
    print(f"panel: {len(lic):,} licitaciones, {len(res):,} resultados -> {out}")


RX_TI = __import__("re").compile(r"ordenador|software|impresora|multifunci|comunicaciones|servidor|desarrollo de sistemas|audiovisual|inform[aá]tic|puesto de trabajo", 2)


def compra_centralizada(out):
    """Hacienda's central purchasing (tools/dgrcc_collect.py) -> <out>/cb.json: 2026 contracts with who was invited and who bid,
    yearly history per agreement since 2005, and the catalogue (unit prices, admitted companies)."""
    import gzip
    import re
    src = HERE.parent / "dgrcc"
    if not (src / "atom.json.gz").exists():
        return
    rd = lambda n: json.loads(gzip.decompress((src / n).read_bytes())) if (src / n).exists() else []
    emp, comp, am = Dict(), Dict(), Dict()
    short = lambda t: re.sub(r"\s+", " ", re.sub(r"^(AM|SDA):\s*", "", t or "")).strip()[:90]
    con = []
    for a in rd("atom.json.gz"):
        res = a["resultados"] or [{}]
        g = [(r.get("ganador") or {}).get("nombre") for r in res if r.get("ganador")]
        of = {p["cif"] or p["nombre"]: p["nombre"] for p in a["ofertantes"]}
        con.append([a["id"], a["mes"], am(short(a["am_sda"])), a["titulo"] or "", comp((a["comprador"] or {}).get("nombre") or ""),
                    a["presupuesto"] or 0, sum(r.get("importe") or 0 for r in res), [emp(x) for x in dict.fromkeys(g)],
                    len(a["invitadas"]), [emp(x) for x in of.values()]])
    hist = {}
    for r in rd("registro.json.gz"):
        y = str(r.get("fecha_adjudicacion") or "")[:4]
        if not y.isdigit() or r.get("tipo_registro") != "adjudicación":
            continue
        k = (y, short(str(r.get("am_sda") or "")))
        h = hist.setdefault(k, [0, 0.0])
        h[0] += 1
        h[1] += r.get("importe_sin_iva") or 0
    cat = []
    for ac, v in (rd("catalogo.json.gz") or {}).items():
        for f in v["filas"]:
            f = f + [None] * (5 - len(f))
            try:
                pr = float(str(f[-2]).replace(",", ""))
            except ValueError:
                pr = None
            m = re.match(r"\d+\.(\d+)", f[0] or "")
            cat.append([v["acuerdo"], f[0], int(m.group(1)) if m else None, f[1], pr, f[-1], "Excluído" in (f[1] or "")])
    (out / "cb.json").write_text(dumps({"cols": ["id", "mes", "am", "titulo", "comprador", "presupuesto", "importe", "ganadores", "n_invitadas", "ofertantes"],
                                        "con": con, "emp": emp.v, "comp": comp.v, "am": am.v,
                                        "ti": [i for i, t in enumerate(am.v) if RX_TI.search(t)],
                                        "hist": [[y, a, n, round(e)] for (y, a), (n, e) in sorted(hist.items())],
                                        "hist_ti": sorted({a for (y, a) in hist if RX_TI.search(a)}),
                                        "cat": cat, "generado": __import__("datetime").date.today().isoformat()}))
    print(f"compra centralizada: {len(con):,} contratos 2026, {len(cat):,} líneas de catálogo")


if __name__ == "__main__":
    args = [a for a in sys.argv[1:] if not a.startswith("--it=")]
    main(args[0], args[1], args[2] if len(args) > 2 else None, args[3] if len(args) > 3 else None)
    # Italy (thread «panel BI Italia»): --it=<licitaciones_ti_it_2026.sqlite> writes the same files under <out>/it/ for the
    # España / Italia selector of panel.html (same tables, built by tenders/bi_it/build_db_it_2026.py); Spain is unchanged.
    it = next((a[5:] for a in sys.argv[1:] if a.startswith("--it=")), "")
    if it and Path(it).exists():
        main(it, str(Path(args[1]) / "it"), args[2] if len(args) > 2 else None, None, pais="IT")
