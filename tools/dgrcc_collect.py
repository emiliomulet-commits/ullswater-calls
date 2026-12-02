#!/usr/bin/env python3
"""Public data of Hacienda's central purchasing (DGRCC, contratacioncentralizada.gob.es) for the BI database.

  python tools/dgrcc_collect.py [out_dir]      (default tenders/bi/dgrcc)

Writes, gz JSON:
  registro.json.gz   every based / specific contract since 2005 (official Excel): id, level, body, buyer, AM/SDA, dates, invited, winner, amount, title
  atom.json.gz       monthly open data (CODICE) from 2026: CIFs of buyer, winner, invited companies and companies that bid, budget, lots
  catalogo.json.gz   catalogue: unit prices per article and company (AM) and admitted companies per lot (SDA)
Sources and method checked by the DGRCC research thread (/mnt/project-files/contratacion-centralizada/FUENTES_PARA_CARGA.md).
"""
import datetime as dt
import gzip
import html
import io
import json
import re
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

import requests

OUT = Path(sys.argv[1] if len(sys.argv) > 1 else "tenders/bi/dgrcc")
BASE = "https://contratacioncentralizada.gob.es"
P = "_com_dgrcc_portlet_ContratosBasadosPortletControllerV2Portlet_INSTANCE_LE68AwchnbjX_"
CATALOGO = {"12": "AM 02/2023 ordenadores y monitores", "6": "AM 05/2023 impresoras y escáneres", "24": "AM 05/2018 impresoras",
            "27": "AM 12/2025 equipos audiovisuales", "15": "AM 08/2021 seguridad", "2": "SDA 25/2022 software",
            "5": "SDA 24/2022 comunicaciones, servidores y almacenamiento", "14": "SDA 26/2021 desarrollo de software"}


def sess():
    s = requests.Session()
    s.headers["User-Agent"] = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"
    return s


def save(name, obj):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_bytes(gzip.compress(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode()))
    print(name, len(obj), flush=True)


def registro():
    import openpyxl
    s = sess()
    U = f"{BASE}/web/dgrcc/contratos-basados-y-especificos"
    s.get(U, timeout=60)
    j = s.get(U + "?p_p_id=com_dgrcc_portlet_ContratosBasadosPortletControllerV2Portlet_INSTANCE_LE68AwchnbjX&p_p_lifecycle=2&p_p_state=normal"
              "&p_p_mode=view&p_p_resource_id=%2FexportarExcel&p_p_cacheability=cacheLevelPage&" + P + "paginacion=SI", timeout=300).json()
    x = s.get(j["url"] if j["url"].startswith("http") else BASE + j["url"], timeout=900).content
    ws = openpyxl.load_workbook(io.BytesIO(x), read_only=True).active
    rows = [list(r) for r in ws.iter_rows(values_only=True)]
    hi = next(i for i, r in enumerate(rows) if r and any(isinstance(c, str) and "Identificador" in c for c in r))
    cols = ["id", "nivel", "organo", "comprador", "am_sda", "fecha_adjudicacion", "fecha_modificacion", "fecha_resolucion", "invitadas",
            "adjudicataria", "importe_sin_iva", "titulo"]
    print("columnas Excel:", rows[hi], flush=True)
    out = []
    for r in rows[hi + 1:]:
        if not r or not r[0]:
            continue
        r = [(c.isoformat()[:10] if isinstance(c, (dt.date, dt.datetime)) else c) for c in r[:len(cols)]]
        d = dict(zip(cols, r))
        m = re.match(r"\s*(\S+)\s*(\((\d)\))?", str(d["id"]))
        d["id"], d["tipo_registro"] = m.group(1), {"1": "modificación con importe", "2": "modificación sin importe", "3": "resolución"}.get(m.group(3) or "", "adjudicación")
        imp = d["importe_sin_iva"]
        if isinstance(imp, str):
            imp = imp.replace("€", "").replace(".", "").replace(",", ".").strip()
            try:
                imp = float(imp)
            except ValueError:
                imp = None
        d["importe_sin_iva"] = imp
        out.append(d)
    save("registro.json.gz", out)


def _t(e, path):
    for p in path.split("/"):
        e = next((c for c in e if c.tag.split("}")[-1] == p), None) if e is not None else None
    return (e.text or "").strip() if e is not None and e.text else None


def _all(e, name):
    return [c for c in e.iter() if c.tag.split("}")[-1] == name]


def _party(p):
    cif = next((i.text for i in _all(p, "ID") if (i.get("schemeName") or "") == "CIF"), None)
    return {"cif": cif, "nombre": _t(p, "PartyName/Name")}


def atom(year_from=2026):
    s = sess()
    out, today = [], dt.date.today()
    for y in range(year_from, today.year + 1):
        for m in range(1, 13):
            if (y, m) > (today.year, today.month):
                break
            r = s.get(f"{BASE}/documents/d/dgrcc/contratosbasados{m:02d}{y}", timeout=300)
            if r.status_code != 200 or b"<feed" not in r.content[:2000]:
                print("atom", y, m, "no disponible", r.status_code, flush=True)
                continue
            root = ET.fromstring(r.content)
            n = 0
            for e in root:
                if e.tag.split("}")[-1] != "entry":
                    continue
                cfs = next((c for c in e if c.tag.split("}")[-1] == "ContractFolderStatus"), None)
                if cfs is None:
                    continue
                buyer = next(iter(_all(cfs, "LocatedContractingParty")), None)
                bids = [c for c in cfs.iter() if c.tag.split("}")[-1] == "EconomicOperatorShortList"]
                lists = [[_party(p) for p in b if p.tag.split("}")[-1] == "PreSelectedParty"] for b in bids]
                res = []
                for tr in _all(cfs, "TenderResult"):
                    w = next(iter(_all(tr, "WinningParty")), None)
                    res.append({"lote": _t(tr, "AwardedTenderedProject/ProcurementProjectLotID"), "fecha": _t(tr, "AwardDate"),
                                "ofertas": _t(tr, "ReceivedTenderQuantity"), "ganador": _party(w) if w is not None else None,
                                "importe": float(_t(tr, "AwardedTenderedProject/LegalMonetaryTotal/TaxExclusiveAmount") or 0) or None})
                bp = next(iter(_all(buyer, "Party")), buyer) if buyer is not None else None
                out.append({"id": _t(e, "id"), "mes": f"{y}-{m:02d}", "titulo": _t(e, "title"), "expediente": _t(cfs, "ContractFolderID"),
                            "estado": _t(cfs, "ContractFolderStatusCode"), "am_sda": _t(cfs, "ProcurementProject/Name"),
                            "presupuesto": float(_t(cfs, "ProcurementProject/BudgetAmount/TaxExclusiveAmount") or 0) or None,
                            "comprador": _party(bp) if bp is not None else None,
                            "comprador_dir3": next((i.text for i in _all(buyer, "ID") if (i.get("schemeName") or "") == "DIR3"), None) if buyer is not None else None,
                            "invitadas": lists[0] if lists else [], "ofertantes": lists[1] if len(lists) > 1 else [], "resultados": res})
                n += 1
            print("atom", y, m, n, flush=True)
            time.sleep(1)
    save("atom.json.gz", out)


def catalogo():
    N_out = {}
    for ac, nombre in CATALOGO.items():
        s = sess()
        t = s.get(f"{BASE}/web/dgrcc/consulta-de-productos-y-servicios?acuerdo={ac}", timeout=60).text
        i = t.find("actionBuscar")
        a = t.rfind('<form action="', 0, i)
        act = html.unescape(t[a + 14:t.find('"', a + 14)])
        f = t[i:t.find("</form>", i)]
        d = {}
        for m in re.finditer(r"<input\b[^>]*>", f):
            n = re.search(r"name=[\"']([^\"']+)", m.group(0))
            v = re.search(r'value="([^"]*)"', m.group(0))
            if n and "checkbox" not in m.group(0):
                d[n.group(1)] = html.unescape(v.group(1)) if v else ""
        t2 = s.post(act, data=d, timeout=120).text
        tot = re.search(r"resultados de (\d+)", t2)
        tot = int(tot.group(1)) if tot else 0
        links = [html.unescape(x) for x in re.findall(r'href="([^"]+_cur=\d+[^"]*)"', t2)]
        if links and tot > 20:
            u = re.sub(r"_cur=\d+", "_cur=1", re.sub(r"_delta=\d+", "_delta=5000", links[0]))
            t2 = s.get(u, timeout=300).text
        k = t2.find("<tbody")
        heads = [re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", x))).strip() for x in re.findall(r"(?s)<th[^>]*>(.*?)</th>", t2[:k])]
        rows = []
        for tr in re.findall(r"(?s)<tr.*?</tr>", t2[k:t2.find("</tbody>", k)]):
            tds = [re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<!--.*?-->|<[^>]+>", " ", x))).strip() for x in re.findall(r"(?s)<td[^>]*>(.*?)</td>", tr)]
            if any(tds):
                rows.append(tds)
        N_out[ac] = {"acuerdo": nombre, "columnas": heads, "total": tot, "filas": rows}
        print("catalogo", ac, nombre, tot, len(rows), heads, rows[:1], flush=True)
        time.sleep(2)
    save("catalogo.json.gz", N_out)


if __name__ == "__main__":
    what = sys.argv[2:] or ["registro", "atom", "catalogo"]
    for w in what:
        globals()[w]()
