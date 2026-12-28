"""Descarga de TED (API v3) de todos los anuncios TI de organismos europeos/internacionales 2016-2026."""
import json
import sys
import time
from pathlib import Path

import urllib.request

API = "https://api.ted.europa.eu/v3/notices/search"
import os
OUT = Path(os.environ.get("EU_TED_DIR", "data/eu/ted"))
OUT.mkdir(parents=True, exist_ok=True)
CPV = "classification-cpv IN (72* 48* 302* 32* 5031* 5032* 5033* 642* 7931* 7221* 30230000 30231000 30232000 30233000 30234000 30236000 30237000 3812* 3123* 35125000 35720000)"
BASE = "buyer-legal-type IN (eu-ins-bod-ag int-org)"
FIELDS = ["publication-number", "publication-date", "notice-type", "form-type", "notice-title", "title-proc", "title-lot", "description-glo", "description-lot",
          "buyer-name", "buyer-country", "buyer-legal-type", "buyer-identifier", "buyer-city", "main-activity", "classification-cpv", "procedure-type",
          "procedure-identifier", "identifier-lot", "estimated-value-glo", "estimated-value-cur-glo", "estimated-value-lot", "total-value", "total-value-cur",
          "result-value-notice", "result-value-lot", "tender-value", "tender-value-cur", "tender-value-lowest", "tender-value-highest",
          "framework-maximum-value-glo", "framework-agreement-lot", "received-submissions-type-val", "received-submissions-type-code",
          "winner-name", "winner-country", "winner-size", "winner-identifier", "winner-decision-date", "contract-conclusion-date",
          "deadline-receipt-tender-date-lot", "deadline", "document-url-lot", "place-of-performance-country-proc", "contract-duration-period-lot",
          "duration-period-value-lot", "duration-period-unit-lot", "award-criterion-name-lot", "sme-lot", "links", "ojs-number", "internal-identifier-proc"]


def post(body, tries=6):
    data = json.dumps(body).encode()
    for i in range(tries):
        try:
            req = urllib.request.Request(API, data=data, headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            msg = e.read().decode()[:400]
            if e.code == 400:
                raise SystemExit(msg)
            time.sleep(5 * (i + 1))
        except Exception:
            time.sleep(5 * (i + 1))
    raise SystemExit("TED no responde")


def harvest(year, half):
    lo, hi = (f"{year}0101", f"{year}0630") if half == 1 else (f"{year}0701", f"{year}1231")
    out = OUT / f"{year}_{half}.json"
    if out.exists():
        return
    q = f"{BASE} AND {CPV} AND publication-date>={lo} AND publication-date<={hi}"
    rows, token = [], None
    while True:
        body = {"query": q, "fields": FIELDS, "limit": 180, "paginationMode": "ITERATION"}
        if token:
            body["iterationNextToken"] = token
        d = post(body)
        rows += d.get("notices", [])
        token = d.get("iterationNextToken")
        if not token or not d.get("notices"):
            break
        time.sleep(1)
    out.write_text(json.dumps(rows, ensure_ascii=False))
    print(year, half, len(rows), d.get("totalNoticeCount"), flush=True)


# Indirect management of EU funds (third-country CFCU, NAO of the EDF, departments of EU investments…). Since 2019 TED tags
# most of them as national bodies, so the legal-type filter above misses them: they are searched by buyer name. The category
# still comes from tools/eu_buyers.py (a name this search finds but the regex does not recognise stays out of scope).
INDIRECT_NAMES = ["CFCU", "Central Finance and Contracts Unit", "Central Financing and Contracting", "Financing and Contracting",
                  "Finance and Contracting", "National Authorising Officer", "Department of EU Investments", "EU Investments",
                  "European Union Investments", "European Union and Financial Assistance", "European Union and Foreign Relations",
                  "Directorate of EU Financ", "Contracting and Financing of EU", "EU Integration Office", "EU Assistance Fund", "DEUFA"]


def harvest_indirect(year):
    out = OUT / f"indirecta_{year}.json"
    if out.exists():
        return
    names = " OR ".join(f'buyer-name ~ "{n}"' for n in INDIRECT_NAMES)
    q = f"{CPV} AND ({names}) AND publication-date>={year}0101 AND publication-date<={year}1231"
    rows, token = [], None
    while True:
        body = {"query": q, "fields": FIELDS, "limit": 180, "paginationMode": "ITERATION"}
        if token:
            body["iterationNextToken"] = token
        d = post(body)
        rows += d.get("notices", [])
        token = d.get("iterationNextToken")
        if not token or not d.get("notices"):
            break
        time.sleep(1)
    out.write_text(json.dumps(rows, ensure_ascii=False))
    print("gestión indirecta", year, len(rows), flush=True)


if __name__ == "__main__":
    for y in range(2016, 2027):
        for h in (1, 2):
            harvest(y, h)
        harvest_indirect(y)
