#!/usr/bin/env python3
"""Documents PLACSP blocks from the cloud, downloaded from Emilio's PC (release bi-bloqueadas-es, zips with <id>/<nn>.<ext>).

  python tools/bi_bloqueadas.py <folder with bloq_*.zip>

Reads every file (PDF with OCR when scanned, ZIP, office) and writes tenders/bi/regional/<id>.json.gz in the same format as
the regional platforms, so tools/bi_extract.py reads it when PLACSP rejects the download. <nn> is the position of the
document in the tender's list (tenders/bi/bloqueadas_docs.json, same order as the earlier extraction's "docs"), which gives
its kind (administrative, technical, general...). Deletes the earlier failed extraction of each converted tender.
"""
import gzip
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import bi_extract as BX  # noqa: E402  (OCR wrapper on FA.pdf_pages)

FA = BX.FA
ROOT = BX.ROOT
CODE = {"LegalDocument": "PCAP", "TechnicalDocument": "PPT", "GeneralDocument": "ANU", "AdditionalDocument": "ANX"}


def main(folder):
    files = {}
    for z in sorted(Path(folder).glob("bloq_*.zip")):
        zf = zipfile.ZipFile(z)
        for n in zf.namelist():
            m = re.match(r"(?:.*/)?(\d+)/(\d+)\.(\w+)$", n)
            if m:
                files.setdefault(m.group(1), []).append((int(m.group(2)), m.group(3), z, n))
    print(len(files), "tenders in the zips", flush=True)
    done = 0
    for eid, lst in sorted(files.items()):
        old = BX.OUT / f"{eid}.json"
        kinds = [d.get("kind") or "" for d in (json.loads(old.read_text()).get("docs") or [])] if old.exists() else []
        parts, counters = [], {}
        for nn, ext, z, n in sorted(lst):
            if ext.lower() in ("xml", "xsig", "dwg"):
                continue
            body = zipfile.ZipFile(z).read(n)
            kind = kinds[nn - 1] if 0 < nn <= len(kinds) else ""
            base = FA.CODE.get(kind.replace("Document", ""), "ANU" if kind.startswith("General") else "ANX")
            try:
                docs = FA.read_doc(body)
            except Exception as e:  # noqa: BLE001
                print(eid, nn, "unreadable", repr(e)[:120], flush=True)
                continue
            for sub, pages in docs:
                if not pages or not any(p.strip() for p in pages):
                    continue
                counters[base] = counters.get(base, 0) + 1
                code = base if counters[base] == 1 else f"{base}{counters[base]}"
                parts.append({"code": code, "name": f"Documento {nn} ({kind or 'sin tipo'})" + (f" › {sub}" if sub else ""),
                              "pages": pages})
        if not parts:
            print(eid, "no readable text", flush=True)
            continue
        out = BX.REGIONAL / f"{eid}.json.gz"
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(gzip.compress(json.dumps({"id": eid, "origen": "PC (PLACSP bloquea la nube)", "docs": parts},
                                                 ensure_ascii=False).encode()))
        if old.exists() and json.loads(old.read_text()).get("error"):
            old.unlink()  # read again in the next round
        done += 1
        print(eid, len(parts), "parts", sum(len(p["pages"]) for p in parts), "pages", flush=True)
    print(done, "tenders converted")


if __name__ == "__main__":
    main(sys.argv[1])
