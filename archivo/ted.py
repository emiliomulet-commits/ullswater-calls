#!/usr/bin/env python3
"""Adjudicaciones europeas publicadas en TED, para la base privada ullswater-archivo.

  ted.py <desde AAAA-MM-DD> <salida>   → salida/ted_N.sql y salida/ted_resumen.json

Alcance: instituciones y organismos de la UE, todo lo de Italia y Portugal, y las compras TI de toda Europa (CPV 72, 48, 302,
324, 325). España no se repite: está, lote a lote, en licitaciones-es-todo. Los datos son los del anuncio: TED no permite saber
con seguridad qué importe corresponde a cada ganador cuando hay varios lotes, así que el importe es siempre el total del anuncio.
Las personas físicas no se identifican: si un ganador lleva un NIF personal, de ese anuncio no se guarda ningún nombre.
"""
import json
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sql import AHORA, partes, q, upsert  # noqa: E402

API = "https://api.ted.europa.eu/v3/notices/search"
TI = "classification-cpv IN (72* 48* 302* 324* 325*)"
ALCANCE = {"ue": "buyer-legal-type IN (eu-ins-bod-ag eu-int-org)", "ita": "buyer-country=ITA", "prt": "buyer-country=PRT", "ti": TI}
CAMPOS = ["publication-number", "publication-date", "procedure-identifier", "notice-title", "buyer-name", "buyer-country", "buyer-legal-type",
          "classification-cpv", "contract-nature", "procedure-type", "winner-name", "winner-country", "winner-identifier", "winner-size",
          "result-value-notice", "result-value-cur-notice", "result-framework-maximum-value-notice", "result-framework-maximum-value-cur-notice",
          "received-submissions-type-code", "received-submissions-type-val", "winner-decision-date", "contract-conclusion-date",
          "contract-duration-end-date-lot", "identifier-lot"]
IDIOMAS = ("spa", "eng", "ita", "por", "fra")
# DNI y NIE españoles, codice fiscale italiano de persona, NIF portugués de persona (empieza por 1, 2 o 3)
PERSONA = {"ESP": re.compile(r"^(ES)?([0-9]{8}[A-Z]|[XYZKLM][0-9]{7}[A-Z])$"), "ITA": re.compile(r"^(IT)?[A-Z]{6}[0-9LMNPQRSTUV]{2}[A-Z][0-9A-Z]{2}[A-Z][0-9A-Z]{3}[A-Z]$"),
           "PRT": re.compile(r"^(PT)?[123][0-9]{8}$")}


def pide(consulta, token=None):
    b = {"query": consulta, "fields": CAMPOS, "limit": 250, "paginationMode": "ITERATION", "scope": "ALL", **({"iterationNextToken": token} if token else {})}
    for i in range(6):
        try:
            r = urllib.request.Request(API, json.dumps(b).encode(), {"Content-Type": "application/json", "User-Agent": "UllswaterArchivo/1.0 (+https://www.ullswaterinvestments.com)"})
            with urllib.request.urlopen(r, timeout=90) as f:
                return json.load(f)
        except urllib.error.HTTPError as e:
            if e.code in (400, 404) or i == 5:
                raise RuntimeError(f"TED {e.code}: {e.read()[:300]!r}") from e
        except Exception:  # noqa: BLE001  cortes y esperas agotadas: se reintenta
            if i == 5:
                raise
        time.sleep(5 * 2 ** i)


def lista(v):
    return v if isinstance(v, list) else [] if v in (None, "") else [v]


def texto(v):
    """Campo multilingüe → un solo texto, en el primer idioma útil."""
    if isinstance(v, dict):
        v = next((v[i] for i in IDIOMAS if v.get(i)), next(iter(v.values()), None))
    v = lista(v)
    return str(v[0]).strip() if v else None


def nombres(v):
    """Nombres de los ganadores en UN idioma (el mismo nombre puede venir repetido en varios)."""
    if isinstance(v, dict):
        v = max(v.values(), key=lambda x: len(lista(x)), default=[])
    return [str(x).strip() for x in lista(v) if str(x).strip()]


def num(v):
    try:
        return float(lista(v)[0])
    except (IndexError, TypeError, ValueError):
        return None


def fila(n):
    dia = lambda k, f=min: (f([str(x)[:10] for x in lista(n.get(k))]) if lista(n.get(k)) else None)
    gan, ids, paises = nombres(n.get("winner-name")), [re.sub(r"[^0-9A-Z]", "", str(x).upper()) for x in lista(n.get("winner-identifier"))], lista(n.get("winner-country"))
    persona = any(rx.match(i) for i in ids for p, rx in PERSONA.items() if p in paises)
    lotes = sorted(set(lista(n.get("identifier-lot"))))
    ofertas = None
    if len(lotes) == 1:  # con varios lotes las cifras vienen mezcladas
        t = [v for c, v in zip(lista(n.get("received-submissions-type-code")), lista(n.get("received-submissions-type-val"))) if c == "tenders"]
        ofertas = int(float(t[0])) if len(t) == 1 and re.match(r"^\d+(\.0+)?$", str(t[0])) else None
    val, mon = num(n.get("result-value-notice")), texto(n.get("result-value-cur-notice"))
    am = num(n.get("result-framework-maximum-value-notice"))
    cpv = list(dict.fromkeys(lista(n.get("classification-cpv"))))
    leg = lista(n.get("buyer-legal-type"))
    ident = str(n["publication-number"])
    f = {"aviso": ident, "publicado": dia("publication-date"), "procedimiento": texto(n.get("procedure-identifier")), "titulo": (texto(n.get("notice-title")) or "")[:600],
         "comprador": (texto(n.get("buyer-name")) or "")[:300], "pais": (lista(n.get("buyer-country")) or [None])[0], "ue": int(any(x.startswith("eu-i") for x in leg)),
         "cpv": " ".join(cpv[:12]), "ti": int(any(re.match(r"72|48|302|324|325", str(c)) for c in cpv)), "tipo": texto(n.get("contract-nature")),
         "forma": texto(n.get("procedure-type")), "lotes": len(lotes) or None, "importe": val if val and val > 1 else None, "moneda": mon if val and val > 1 else None,
         "maximo_marco": am if am and am > 1 else None, "ofertas": ofertas, "decision": dia("winner-decision-date"), "contrato": dia("contract-conclusion-date"),
         "fin": dia("contract-duration-end-date-lot", max), "ganadores": len(dict.fromkeys(gan)), "persona": int(persona),
         "url": f"https://ted.europa.eu/en/notice/-/detail/{ident}", "revisado": AHORA}
    sql = [upsert("ted_adjudicacion", ("aviso",), f, entera=True), f"DELETE FROM ted_ganador WHERE aviso={q(ident)};"]
    if not persona:
        par = len(ids) == len(gan) == len(paises)  # solo entonces el identificador y el país son del mismo ganador
        vistos = {}
        for i, g in enumerate(gan):
            vistos.setdefault(g, (ids[i], paises[i]) if par else (None, paises[0] if len(set(paises)) == 1 else None))
        for g, (i, p) in list(vistos.items())[:200]:
            sql.append(f"INSERT INTO ted_ganador (aviso,empresa,nif,pais) VALUES ({q(ident)},{q(g[:300])},{q(i)},{q(p)});")
    return sql


def main(desde, sal):
    sal = Path(sal)
    sal.mkdir(parents=True, exist_ok=True)
    sql, vistos, n = [], set(), {"desde": desde, "avisos": 0, "errores": 0}
    a, hoy = date.fromisoformat(desde), date.today()
    while a <= hoy:
        b = min((a.replace(day=1) + timedelta(days=32)).replace(day=1) - timedelta(days=1), hoy)
        for nombre, filtro in ALCANCE.items():
            tok, cuenta, total = None, 0, None
            while True:
                r = pide(f"notice-type IN (can-standard can-social can-desg can-tran) AND publication-date>={a:%Y%m%d} AND publication-date<={b:%Y%m%d} AND {filtro}", tok)
                total = r.get("totalNoticeCount", 0)
                av = r.get("notices", [])
                for x in av:
                    cuenta += 1
                    if x["publication-number"] in vistos:
                        continue
                    vistos.add(x["publication-number"])
                    try:
                        sql += fila(x)
                        n["avisos"] += 1
                    except Exception as e:  # noqa: BLE001  un anuncio raro no para el resto
                        n["errores"] += 1
                        if n["errores"] <= 5:
                            print(f"  {x.get('publication-number')}: {e!r}", file=sys.stderr)
                tok = r.get("iterationNextToken")
                if not av or not tok or cuenta >= total:
                    break
                time.sleep(0.3)
            if cuenta < total:
                raise RuntimeError(f"TED {nombre} {a:%Y-%m}: {cuenta} de {total} anuncios")
        print(f"{a:%Y-%m}: {n['avisos']:,} anuncios", flush=True)
        a = b + timedelta(days=1)
    if n["errores"] > max(20, n["avisos"] * 0.01):
        sys.exit(f"Demasiados anuncios sin leer: {n['errores']}")
    # última sentencia del último fichero: solo se apunta hasta dónde se ha llegado si se ha guardado todo
    sql.append(upsert("ejecucion", ("fecha",), {"fecha": "ted_hasta", "resumen": hoy.isoformat()}))
    partes(sql, sal, "ted")
    (sal / "ted_resumen.json").write_text(json.dumps(n), encoding="utf-8")
    print(json.dumps(n))


if __name__ == "__main__":
    main(*sys.argv[1:3])
