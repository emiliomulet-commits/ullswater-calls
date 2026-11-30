#!/usr/bin/env python3
"""Cuenta cada entrada del catálogo TI (catalogo_ti.txt) en los títulos y nombres de lote de las licitaciones TI 2026.

  python tenders/bi/catalogo/contar.py <db.sqlite> <salida_dir>

Escribe catalogo_ti_2026.json (para el panel) y catalogo_ti_2026.xlsx (familia, subcategoría, tipo/marca, nº de
licitaciones, importe, ejemplos)."""
import json, re, sqlite3, sys, unicodedata, collections
from pathlib import Path

HERE = Path(__file__).resolve().parent
FAM = {"puesto_trabajo": "Puesto de trabajo", "centro_datos": "Centro de datos", "nube": "Nube", "redes": "Redes y comunicaciones",
       "ciberseguridad": "Ciberseguridad", "software_empresa": "Software de gestión", "administracion_electronica": "Administración electrónica",
       "ofimatica_colaboracion": "Ofimática y colaboración", "desarrollo_aplicaciones": "Desarrollo de aplicaciones", "datos_ia": "Datos e IA",
       "servicios_ti": "Servicios TI", "sanidad_digital": "Sanidad digital", "educacion_digital": "Educación digital",
       "ciudad_inteligente_iot": "Ciudad inteligente e IoT", "seguridad_fisica": "Seguridad física", "tecnologia_en_otros": "Tecnología en otros contratos"}


SUB = json.loads((HERE / "subcategorias.json").read_text(encoding="utf-8"))


def norm(s):
    return " ".join("".join(c for c in unicodedata.normalize("NFD", (s or "").lower()) if unicodedata.category(c) != "Mn").split())


def load():
    out = []
    for ln in (HERE / "catalogo_ti.txt").read_text(encoding="utf-8").splitlines():
        if not ln.strip() or ln.startswith("#"):
            continue
        p = ln.split("|")
        fam, sub, kind, name = p[:4]
        pat = "|".join(p[4:]) or re.escape(norm(name))
        out.append({"familia": fam, "subcategoria": sub, "clase": "marca" if kind == "M" else "tipo", "nombre": name,
                    "rx": re.compile(r"(?<![a-z0-9])(?:" + pat + r")(?![a-z0-9])")})
    return out


def main(db, outdir):
    cat = load()
    c = sqlite3.connect(db)
    lots = collections.defaultdict(list)
    for lic, nombre in c.execute("SELECT licitacion, nombre FROM lote"):
        if nombre:
            lots[lic].append(nombre)
    lot_name = {(l, n): nm for l, n, nm in c.execute("SELECT licitacion, lote, nombre FROM lote")}
    rows = c.execute("SELECT id, titulo, coalesce(presupuesto_sin_iva, valor_estimado, 0), estado_codigo FROM licitacion").fetchall()
    hits = [[] for _ in cat]
    per_lic = {}
    for lid, tit, imp, st in rows:
        t = norm(tit + " || " + " || ".join(lots.get(lid, [])))
        found = [i for i, e in enumerate(cat) if e["rx"].search(t)]
        for i in found:
            hits[i].append((lid, tit, imp or 0))
        per_lic[lid] = found
    # ventas: cada resultado adjudicado con sus categorías (las del lote si su nombre ya las dice; si no, las de la licitación)
    org = dict(c.execute("SELECT id, organismo FROM licitacion"))
    ventas = []
    for lic, lote, gan, gid, imp, pf in c.execute(
            "SELECT licitacion, lote, ganador, ganador_id, coalesce(importe_sin_iva, 0), persona_fisica FROM resultado "
            "WHERE ganador IS NOT NULL AND ganador != ''"):
        nm = lot_name.get((lic, lote))
        found = [i for i, e in enumerate(cat) if nm and e["rx"].search(norm(nm))] or per_lic.get(lic, [])
        if found:
            ventas.append([lic, lote, "Persona física" if pf else gan, gid, org.get(lic), round(imp or 0, 2), found])
    res = []
    for e, h in zip(cat, hits):
        h.sort(key=lambda x: -x[2])
        res.append({"familia": e["familia"], "familia_nombre": FAM.get(e["familia"], e["familia"]), "subcategoria": e["subcategoria"],
                    "clase": e["clase"], "nombre": e["nombre"], "licitaciones": len(h), "importe": round(sum(x[2] for x in h)),
                    "ejemplos": [{"id": x[0], "titulo": x[1][:160]} for x in h[:3]]})
    out = Path(outdir); out.mkdir(parents=True, exist_ok=True)
    (out / "catalogo_ti_2026.json").write_text(json.dumps({"entradas": res, "por_licitacion": {k: v for k, v in per_lic.items() if v},
                                                          "ventas_cols": ["lic", "lote", "empresa", "empresa_id", "organismo", "importe", "entradas"],
                                                          "ventas": ventas},
                                                         ensure_ascii=False, separators=(",", ":")))
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font
        wb = Workbook(); ws = wb.active; ws.title = "Catálogo TI 2026"
        ws.append(["Familia", "Subcategoría", "Clase", "Producto / tecnología / marca", "Nº licitaciones 2026", "Importe licitado (€ sin IVA)",
                   "Ejemplo 1", "Ejemplo 2", "Ejemplo 3"])
        for cell in ws[1]:
            cell.font = Font(bold=True)
        for r in sorted(res, key=lambda r: (r["familia_nombre"], r["subcategoria"], r["clase"] != "tipo", -r["licitaciones"])):
            ws.append([r["familia_nombre"], SUB.get(r["subcategoria"], r["subcategoria"]), "Tipo de producto o servicio" if r["clase"] == "tipo" else "Marca o producto",
                       r["nombre"], r["licitaciones"], r["importe"]] + [f'{x["titulo"]} ({x["id"]})' for x in r["ejemplos"]])
        for col, w in zip("ABCDEFGHI", (24, 24, 24, 48, 14, 18, 60, 60, 60)):
            ws.column_dimensions[col].width = w
        ws.freeze_panes = "A2"; ws.auto_filter.ref = ws.dimensions
        # empresa x categoría, organismo x categoría, empresa x organismo x categoría
        agg = lambda key: collections.defaultdict(lambda: [0, 0.0, set()])
        ec, oc, eoc = agg(0), agg(0), agg(0)
        for lic, lote, emp, gid, og, imp, found in ventas:
            subs = {(cat[i]["familia"], cat[i]["subcategoria"]) for i in found}
            for fam, sub in subs:
                for d, k in ((ec, (emp, fam, sub)), (oc, (og, fam, sub)), (eoc, (emp, og, fam, sub))):
                    d[k][0] += 1; d[k][1] += imp; d[k][2].update(cat[i]["nombre"] for i in found if cat[i]["subcategoria"] == sub)
        for title, d, head in (("Empresa x categoría", ec, ["Empresa ganadora"]), ("Organismo x categoría", oc, ["Organismo comprador"]),
                               ("Empresa x organismo x categoría", eoc, ["Empresa ganadora", "Organismo comprador"])):
            w = wb.create_sheet(title)
            w.append(head + ["Familia", "Subcategoría", "Nº contratos (lotes)", "Importe adjudicado (€ sin IVA)", "Productos / tecnologías"])
            for cell in w[1]:
                cell.font = Font(bold=True)
            for k, (n, imp, names) in sorted(d.items(), key=lambda kv: -kv[1][1])[:60000]:
                w.append(list(k[:-2]) + [FAM.get(k[-2], k[-2]), SUB.get(k[-1], k[-1]), n, round(imp), ", ".join(sorted(names))[:300]])
            for col, wd in zip("ABCDEFG", (40, 40, 24, 24, 14, 18, 60)):
                w.column_dimensions[col].width = wd
            w.freeze_panes = "A2"; w.auto_filter.ref = w.dimensions
        wb.save(out / "catalogo_ti_2026.xlsx")
    except ImportError:
        pass
    seen = [r for r in res if r["licitaciones"]]
    print(f"{len(res)} entradas; {len(seen)} aparecen en 2026 ({sum(1 for r in seen if r['clase']=='tipo')} tipos, "
          f"{sum(1 for r in seen if r['clase']=='marca')} marcas); con 5+ licitaciones: {sum(1 for r in seen if r['licitaciones']>=5)}; "
          f"licitaciones con al menos una entrada: {sum(1 for v in per_lic.values() if v)} de {len(rows)}; ventas con categoría: {len(ventas)}, "
          f"{sum(v[5] for v in ventas)/1e6:,.0f} M€")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
