#!/usr/bin/env python3
"""Archivo de ayudas: todo lo cerrado se guarda y se completa con los resultados oficiales.

Nada se borra. Cada ejecución actualiza (upsert) estas tablas de la base D1 privada `ullswater-archivo`:
  ayuda        una fila por convocatoria (UE y España), abierta o cerrada, con nuestra propia ficha en `ficha` (JSON)
  evaluacion   resultados de la evaluación de la UE («flash evaluation results»): presentadas, admitidas, financiadas, importes
  concesion    ayudas concedidas en España (BDNS): SOLO entidades con NIF de persona jurídica (ni sociedades civiles ni comunidades de bienes)
  concesion_total  totales por convocatoria, con las personas físicas solo sumadas, nunca identificadas

Fuentes: portal Funding & Tenders (API SEDIA) y BDNS (API pública). La BDNS retira las concesiones a los cuatro años:
por eso se guardan aquí. No se guardan nombres ni NIF de personas físicas (RGPD; la BDNS los retira antes).

Uso: python archivo/recoger.py <salida>   → escribe salida/archivo_N.sql y salida/resumen.json
Variables: ARCHIVO_BDNS_MAX (convocatorias por ejecución, 400), ARCHIVO_UE_PAGINAS (0 = todas)
"""
import html
import json
import os
import re
import sys
import time
from datetime import date, datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import bdns  # noqa: E402
import fetch_calls as fc  # noqa: E402
from evaluacion import CAMPOS, evaluacion  # noqa: E402

CERRADA = "31094503"
# Sin E (comunidades de bienes) ni J (sociedades civiles): su nombre suele ser el de sus socios
JURIDICA = re.compile(r"^[ABCDFGHNPQRSUVW]\d{7}[0-9A-J]$")
ESQUEMA = (Path(__file__).parent / "esquema.sql").read_text(encoding="utf-8")
AHORA = datetime.now(timezone.utc).isoformat(timespec="seconds")


def q(v):
    if v is None or v == "":
        return "NULL"
    if isinstance(v, bool):
        return str(int(v))
    if isinstance(v, (int, float)):
        return repr(v)
    return "'" + str(v).replace("\0", "").replace("'", "''") + "'"


def upsert(tabla, clave, fila, conservar=(), entera=False):
    """INSERT … ON CONFLICT: un dato que hoy falta (NULL) nunca pisa el que ya se guardó. `conservar`: no cambia tras el alta."""
    cols = list(fila)
    sets = ", ".join((f"{c}=excluded.{c}" if entera else f"{c}=coalesce(excluded.{c},{tabla}.{c})") for c in cols if c not in clave and c not in conservar)
    return f"INSERT INTO {tabla} ({','.join(cols)}) VALUES ({','.join(q(fila[c]) for c in cols)}) ON CONFLICT({','.join(clave)}) DO UPDATE SET {sets};"


# ---------- evaluación UE ----------
def ue():
    sql, n = [], {"ue_cerradas": 0, "ue_con_resultados": 0, "ue_con_cifras_topic": 0, "ue_con_cifras_call": 0}
    consulta = {"bool": {"must": [{"terms": {"type": ["1"]}}, {"terms": {"status": [CERRADA]}}, {"terms": {"programmePeriod": ["2021 - 2027"]}}]}}
    progs = fc.programme_names()
    tope, p, regs = int(os.environ.get("ARCHIVO_UE_PAGINAS", "0")), 1, {}
    while True:  # el portal repite registros de un mismo topic, y a veces solo uno trae los avisos: se reúnen
        r = fc.api("search", consulta, p)
        for x in r.get("results", []):
            ident = fc.first(x.get("metadata", {}), "identifier")
            if ident:
                regs.setdefault(ident, []).append(x)
        if p * fc.PAGE_SIZE >= r.get("totalResults", 0) or (tope and p >= tope):
            break
        p += 1
        time.sleep(0.4)
    for ident, xs in regs.items():
        m = max((x["metadata"] for x in xs), key=lambda m: bool(m.get("budgetOverview")) + bool(m.get("title")))
        prog = progs.get(fc.first(m, "frameworkProgramme"), "")
        fechas = sorted(d for d in (fc.parse_date(s) for s in m.get("deadlineDate", [])) if d)
        ini = fc.parse_date(fc.first(m, "startDate"))
        sql.append(upsert("ayuda", ("origen", "id"), {
            "origen": "UE", "id": ident, "titulo": fc.first(m, "title"), "convocatoria": fc.first(m, "callIdentifier"),
            "programa": fc.short_programme(prog), "organismo": "European Commission", "estado": "cerrada",
            "apertura": ini and ini.date().isoformat(), "cierre": fechas[-1].date().isoformat() if fechas else None,
            "presupuesto": fc.topic_budget(m, ident)["budget"], "url": fc.first(m, "url") or xs[0].get("url"), "alta": AHORA, "revisado": AHORA}, ("alta",)))
        n["ue_cerradas"] += 1
        infos = []
        for x in xs:
            try:
                infos += json.loads(fc.first(x["metadata"], "latestInfos", "[]"))
            except ValueError:
                pass
        e = evaluacion(ident, infos)
        if e:
            n["ue_con_resultados"] += 1
            n["ue_con_cifras_topic"] += e["ambito"] == "topic"
            n["ue_con_cifras_call"] += e["ambito"] == "convocatoria"
            sql.append(upsert("evaluacion", ("id",), {"id": ident, **{k: e.get(k) for k in CAMPOS}, "ambito": e["ambito"], "publicado": e["publicado"],
                                                      "avisos": json.dumps(e["avisos"][-6:], ensure_ascii=False), "revisado": AHORA}, entera=True))
    return sql, n


# ---------- nuestras fichas (lo publicado hoy) ----------
def publicadas():
    sql, datos = [], ROOT / "site" / "data"
    for c in json.loads((datos / "calls.json").read_text(encoding="utf-8"))["calls"]:
        sql.append(upsert("ayuda", ("origen", "id"), {
            "origen": "UE", "id": c["id"], "titulo": c["title"], "convocatoria": c.get("call"), "programa": c["programme"],
            "organismo": "European Commission", "estado": {"open": "abierta", "forthcoming": "próxima"}[c["status"]], "apertura": c.get("opening"),
            "cierre": (c.get("deadlines") or [c.get("deadline")])[-1], "presupuesto": c.get("budget"), "url": c["url"],
            "ficha": json.dumps(c, ensure_ascii=False)[:60000], "alta": AHORA, "revisado": AHORA}, ("alta",)))
    x = json.loads((datos / "spain_x.json").read_text(encoding="utf-8")) if (datos / "spain_x.json").exists() else {}
    es = json.loads((datos / "spain.json").read_text(encoding="utf-8"))["calls"]
    for c in es:
        n = str(c["bdns"]).rstrip("/").split("/")[-1]
        ficha = json.dumps({**c, "contenido": x.get(n)}, ensure_ascii=False)
        sql.append(upsert("ayuda", ("origen", "id"), {
            "origen": "ES", "id": n, "titulo": c["title"], "organismo": c.get("body"), "region": c.get("region"), "estado": "abierta",
            "apertura": c.get("start"), "cierre": c.get("end"), "presupuesto": c.get("budget"), "url": c["bdns"],
            "ficha": ficha if len(ficha) < 60000 else json.dumps(c, ensure_ascii=False)[:60000], "alta": AHORA, "revisado": AHORA}, ("alta",)))
    # lo que ya no se publica pero conserva su contenido leído con IA
    vivos = {str(c["bdns"]).rstrip("/").split("/")[-1] for c in es}
    for n, c in x.items():
        if n not in vivos and n.isdigit():
            f = json.dumps({"contenido": c}, ensure_ascii=False)
            sql.append(upsert("ayuda", ("origen", "id"), {"origen": "ES", "id": n, "estado": "cerrada", "ficha": f if len(f) < 60000 else None,
                                                          "url": f"https://www.infosubvenciones.es/bdnstrans/GE/es/convocatorias/{n}", "alta": AHORA, "revisado": AHORA}, ("alta",)))
    return sql


# ---------- concesiones BDNS ----------
def ids_es():
    datos, out = ROOT / "site" / "data", []
    for c in json.loads((datos / "spain.json").read_text(encoding="utf-8"))["calls"]:
        out.append(str(c["bdns"]).rstrip("/").split("/")[-1])
    for f in ("spain_x.json", "spain_closed.json"):
        if (datos / f).exists():
            out += [k for k in json.loads((datos / f).read_text(encoding="utf-8")) if k.isdigit()]
    for k in json.loads((datos / "publicadas.json").read_text(encoding="utf-8")):
        m = re.match(r"^/spain/(\d+)/?$", k)
        if m:
            out.append(m.group(1))
    return sorted(set(out))


def concesiones(ids):
    sql, n = [], {"es_consultadas": 0, "es_con_concesiones": 0, "es_entidades": 0, "es_personas_solo_sumadas": 0, "es_errores": 0}
    tope = int(os.environ.get("ARCHIVO_BDNS_MAX", "400"))
    giro = date.today().toordinal() * tope % max(len(ids), 1)  # si hay más que el tope, cada día sigue donde lo dejó
    for num in (ids[giro:] + ids[:giro])[:tope]:
        pag, filas = 0, []
        try:
            while True:
                r = bdns.get("concesiones/busqueda", vpd="GE", numeroConvocatoria=num, page=pag, pageSize=1000)
                filas += r.get("content", [])
                if r.get("last", True) or pag >= 50:
                    break
                pag += 1
                time.sleep(0.3)
        except Exception as e:  # una convocatoria que falla no para el resto: se repite mañana
            n["es_errores"] += 1
            print(f"  BDNS {num}: {e}", file=sys.stderr)
            continue
        n["es_consultadas"] += 1
        if filas:
            n["es_con_concesiones"] += 1
            tot = {"ent": 0, "imp_ent": 0.0, "per": 0, "imp_per": 0.0}
            for f in filas:
                if str(f.get("numeroConvocatoria")) != num:
                    continue
                nif, _, nombre = str(f.get("beneficiario") or "").strip().partition(" ")
                imp = float(f.get("importe") or 0)
                if not JURIDICA.match(nif):
                    tot["per"] += 1
                    tot["imp_per"] += imp
                    continue
                tot["ent"] += 1
                tot["imp_ent"] += imp
                sql.append(upsert("concesion", ("id",), {"id": f["codConcesion"], "convocatoria": num, "nif": nif, "entidad": nombre.strip(), "fecha": f.get("fechaConcesion"),
                                                         "importe": imp, "equivalente": f.get("ayudaEquivalente"), "instrumento": (f.get("instrumento") or "").strip(), "revisado": AHORA}))
            n["es_entidades"] += tot["ent"]
            n["es_personas_solo_sumadas"] += tot["per"]
            sql.append(upsert("concesion_total", ("convocatoria",), {"convocatoria": num, "entidades": tot["ent"], "importe_entidades": round(tot["imp_ent"], 2),
                                                                     "personas": tot["per"], "importe_personas": round(tot["imp_per"], 2), "revisado": AHORA}))
        time.sleep(0.25)
    return sql, n


def main():
    sal = Path(sys.argv[1])
    sal.mkdir(parents=True, exist_ok=True)
    res, partes = {"fecha": AHORA}, []
    for nombre, fn in (("ue", ue), ("publicadas", publicadas), ("es", lambda: concesiones(ids_es()))):
        try:  # una fuente caída no impide guardar las demás
            r = fn()
            sql, n = r if isinstance(r, tuple) else (r, {"fichas_propias": len(r)})
            partes += sql
            res.update(n)
        except Exception as e:
            res[f"error_{nombre}"] = str(e)[:300]
            print(f"::warning title=Archivo::{nombre}: {e}")
    # las abiertas cuyo último plazo ya pasó quedan como cerradas
    partes.append(f"UPDATE ayuda SET estado='cerrada' WHERE estado='abierta' AND cierre < '{date.today().isoformat()}';")
    partes.append(upsert("ejecucion", ("fecha",), {"fecha": AHORA, "resumen": json.dumps(res, ensure_ascii=False)}))
    lote, tam, i = [ESQUEMA], 0, 1
    for s in partes:
        if tam > 20e6:
            (sal / f"archivo_{i:03d}.sql").write_text("\n".join(lote), encoding="utf-8")
            lote, tam, i = [], 0, i + 1
        lote.append(s)
        tam += len(s.encode())
    (sal / f"archivo_{i:03d}.sql").write_text("\n".join(lote), encoding="utf-8")
    (sal / "resumen.json").write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(res, ensure_ascii=False, indent=1))
    if len([k for k in res if k.startswith("error_")]) == 3:
        sys.exit("Ninguna fuente ha respondido")


if __name__ == "__main__":
    main()
