#!/usr/bin/env python3
"""Azure AI Search (free tier: 50 MB, 10,000 documents per index): one rich summary per tender read by the AI.

  python tenders/bi/search/push_search.py <db.sqlite> <extract dir>

Env: AZURE_SEARCH_ENDPOINT (https://<name>.search.windows.net), AZURE_SEARCH_KEY (admin key).
Index "licitaciones-ti": searchable Spanish text (title, buyer, summary, technologies, brands, services, profiles, winners,
other data) plus filters (region, family, amount, state, date, buyer, winner). Semantic configuration "semantica" for
natural-language questions. Full documents stay in Azure SQL (documento_texto): the free tier is too small for them.
"""
import json
import os
import sqlite3
import sys
import time
import urllib.request
from pathlib import Path

EP = os.environ["AZURE_SEARCH_ENDPOINT"].rstrip("/")
KEY = os.environ["AZURE_SEARCH_KEY"]
API = "2024-07-01"
INDEX = "licitaciones-ti"
MAX_TEXT = 2000  # characters per text block: ~4 KB per tender, ~20 MB of text for 4,759 (free tier: 50 MB with index overhead)


def call(method, path, body=None):
    req = urllib.request.Request(f"{EP}/{path}{'&' if '?' in path else '?'}api-version={API}", method=method,
                                 data=json.dumps(body).encode() if body is not None else None,
                                 headers={"api-key": KEY, "Content-Type": "application/json"})
    for i in range(5):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                t = r.read()
                return json.loads(t) if t else {}
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:500]
            if e.code in (429, 503) and i < 4:
                time.sleep(10 * (i + 1)); continue
            raise RuntimeError(f"{method} {path}: {e.code} {msg}")


def F(name, typ="Edm.String", search=True, filt=False, facet=False, sort=False, key=False):
    f = {"name": name, "type": typ, "searchable": search and "String" in typ, "filterable": filt, "facetable": facet,
         "sortable": sort and not typ.startswith("Collection"), "retrievable": True, "key": key}
    if f["searchable"]:
        f["analyzer"] = "es.microsoft"
    return f


SCHEMA = {
    "name": INDEX,
    "fields": [
        F("id", search=False, filt=True, key=True), F("titulo"), F("organismo", filt=True, facet=True),
        F("comunidad", search=False, filt=True, facet=True), F("provincia", search=False, filt=True, facet=True),
        F("estado", search=False, filt=True, facet=True), F("tipo_contrato", search=False, filt=True, facet=True),
        F("fecha_publicacion", search=False, filt=True, sort=True),
        F("importe", "Edm.Double", filt=True, sort=True, facet=True), F("url", search=False),
        F("familias", "Collection(Edm.String)", filt=True, facet=True),
        F("tecnologias", "Collection(Edm.String)", filt=True, facet=True),
        F("fabricantes", "Collection(Edm.String)", filt=True, facet=True),
        F("ganadores", "Collection(Edm.String)", filt=True, facet=True),
        F("resumen"), F("detalle"), F("otros_datos"),
    ],
    "semantic": {"configurations": [{"name": "semantica", "prioritizedFields": {
        "titleField": {"fieldName": "titulo"},
        "prioritizedContentFields": [{"fieldName": "resumen"}, {"fieldName": "detalle"}, {"fieldName": "otros_datos"}],
        "prioritizedKeywordsFields": [{"fieldName": "tecnologias"}, {"fieldName": "fabricantes"}, {"fieldName": "organismo"}]}}]},
}


def s(v):
    return "" if v is None else str(v).strip()


def lst(xs):
    out = []
    for x in xs:
        x = s(x)
        if x and x not in out:
            out.append(x[:200])
    return out[:60]


def doc(row, d, winners):
    tec = [x for x in d.get("tecnologias") or [] if isinstance(x, dict)]
    det = []
    for x in tec:
        bits = [s(x.get(k)) for k in ("tecnologia", "fabricante", "producto", "modelo", "especificaciones")]
        q = s(x.get("cantidad")); p = s(x.get("precio_unitario_max"))
        line = " ".join(b for b in bits if b) + (f" · cantidad {q} {s(x.get('unidad'))}" if q else "") + (f" · precio unitario máx. {p} €" if p else "")
        det.append(line)
    for x in d.get("servicios") or []:
        if isinstance(x, dict):
            det.append(f"Servicio {s(x.get('tipo'))}: {s(x.get('descripcion'))}")
    for x in d.get("perfiles") or []:
        if isinstance(x, dict):
            det.append(f"Perfil {s(x.get('perfil'))} ({s(x.get('num_personas'))} pers., tarifa máx. {s(x.get('tarifa_max_hora'))} €/h)")
    for k in ("solvencia_tecnica", "normativa_exigida", "certificados_empresa"):
        if d.get(k):
            det.append(f"{k.replace('_', ' ')}: {s(d[k])}")
    otros = [f"{s(x.get('dato'))}: {s(x.get('valor'))}" for x in d.get("otros_datos") or [] if isinstance(x, dict)]
    lic = [s(x.get("empresa")) for x in ((d.get("resultado") or {}).get("licitadores") or []) if isinstance(x, dict)]
    return {
        "@search.action": "mergeOrUpload", "id": s(row["id"]), "titulo": s(row["titulo"]), "organismo": s(row["organismo"]),
        "comunidad": s(row["comunidad"]), "provincia": s(row["provincia"]), "estado": s(row["estado"]),
        "tipo_contrato": s(row["tipo_contrato"]), "fecha_publicacion": s(row["fecha_publicacion"]),
        "importe": float(row["valor_estimado"] or row["presupuesto_sin_iva"] or 0), "url": s(row["url"]),
        "familias": lst(set(x.get("familia") for x in tec)), "tecnologias": lst(x.get("tecnologia") for x in tec),
        "fabricantes": lst(x.get("fabricante") for x in tec), "ganadores": lst(winners + lic),
        "resumen": s(d.get("resumen"))[:MAX_TEXT], "detalle": "\n".join(det)[:MAX_TEXT], "otros_datos": "\n".join(otros)[:MAX_TEXT],
    }


def main(dbp, extract):
    con = sqlite3.connect(dbp); con.row_factory = sqlite3.Row
    rows = {r["id"]: r for r in con.execute("SELECT * FROM licitacion")}
    win = {}
    for r in con.execute("SELECT licitacion, ganador FROM resultado WHERE ganador IS NOT NULL AND persona_fisica = 0"):
        win.setdefault(r[0], []).append(r[1])
    # Free tier (50 MB): re-sending documents leaves the old copies counted until a merge, which overflows the quota,
    # so the index is rebuilt from scratch each time (search is empty for the minute this takes)
    try:
        call("DELETE", f"indexes/{INDEX}")
    except RuntimeError as e:
        print("no previous index:", str(e)[:120])
    call("PUT", f"indexes/{INDEX}", SCHEMA)
    docs = []
    for f in sorted(Path(extract).glob("*.json")):
        j = json.loads(f.read_text())
        d = j.get("datos")
        if not isinstance(d, dict) or j["id"] not in rows:
            continue
        docs.append(doc(rows[j["id"]], d, win.get(j["id"], [])))
    for i in range(0, len(docs), 500):
        r = call("POST", f"indexes/{INDEX}/docs/index", {"value": docs[i:i + 500]})
        bad = [x for x in r.get("value", []) if not x.get("status")]
        print(f"lote {i // 500 + 1}: {len(docs[i:i + 500])} documentos, {len(bad)} errores", flush=True)
    time.sleep(45)  # the statistics lag a little behind a fresh upload
    st = call("GET", f"indexes/{INDEX}/stats")
    print(f"índice {INDEX}: {st.get('documentCount')} documentos, {round((st.get('storageSize') or 0) / 1e6, 1)} MB", flush=True)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "tenders/bi/extract")
