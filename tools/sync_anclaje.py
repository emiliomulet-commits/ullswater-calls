"""Copy every published ficha to the anchor folder: one folder per tender, with its PDF, data, advisor rules, cost and review.

python tools/sync_anclaje.py [/mnt/project-files/licitaciones-anclaje/fichas]
Folder name: <id>-<first words of the title>. Writes INDICE.md (all tenders, newest first) and keeps the folders
of tenders still pending (LEEME.md only). Failed attempts of the works queue (tenders/obras/cola_fallos.json) are listed.
"""
import json
import re
import shutil
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import ficha_review  # noqa: E402

DEST = Path(sys.argv[1] if len(sys.argv) > 1 else "/mnt/project-files/licitaciones-anclaje/fichas")
STOP = {"de", "la", "el", "los", "las", "del", "y", "en", "para", "obras", "obra", "ejecucion", "contrato", "proyecto", "a", "por", "con"}


def slug(t):
    t = unicodedata.normalize("NFKD", t or "").encode("ascii", "ignore").decode().lower()
    return "-".join([x for x in re.findall(r"[a-z0-9]+", t) if x not in STOP][:5])


def main():
    DEST.mkdir(parents=True, exist_ok=True)
    have = {p.name.split("-")[0]: p for p in DEST.iterdir() if p.is_dir()}
    rows, n_new = [], 0
    for d in sorted((ROOT / "tenders" / "fichas").glob("*/ficha.json")):
        d = d.parent
        f = json.loads((d / "ficha.json").read_text(encoding="utf-8"))
        u = json.loads((d / "ai_usage.json").read_text(encoding="utf-8")) if (d / "ai_usage.json").exists() else {}
        dst = have.get(d.name) or DEST / f"{d.name}-{slug(f.get('title_official') or f.get('title'))}"
        fresh = not (dst / "ficha.json").exists() or (dst / "ficha.json").read_bytes() != (d / "ficha.json").read_bytes()
        dst.mkdir(exist_ok=True)
        if fresh:
            n_new += 1
            for x in ("ficha-b.pdf", "ficha.pdf", "ficha.json", "reglas.json", "ai_usage.json"):
                if (d / x).exists():
                    shutil.copy2(d / x, dst / x)
            rv = ficha_review.review(f, u) if f.get("pro") else None
            note = [f"# Revisión automática · {f.get('id')}", ""]
            if rv:
                note += [f"Nota: **{rv['score']}/10** · {'correcta' if rv['pass'] else 'revisar'}", ""]
                note += [f"- ✗ {x}" for x in rv["bad"]] + [f"- ⚠ {x}" for x in rv["warn"]] + [f"- ✓ {x}" for x in rv["ok"]]
            else:
                note += ["Ficha sin parte «pro» (formato anterior): sin revisión automática."]
            (dst / "revision.md").write_text("\n".join(note) + "\n", encoding="utf-8")
            o = f.get("obras") or {}
            (dst / "LEEME.md").write_text(
                f"# {f.get('title')}\n\n- Id Plataforma: {f.get('id')}\n- Organismo: {f.get('buyer', '')}\n- Cierre: {f.get('deadline', '')}\n"
                f"- PEM: {o.get('pem', '')}\n- Modelo: {u.get('model', '')} · {u.get('calls', '')} llamada(s) · {u.get('seconds', '')} s · {u.get('cost_usd', '')} $\n"
                f"- Pliegos oficiales: {f.get('official_url', '')}\n- Web: https://tenders.ullswaterinvestments.com/es/espana/licitacion/{f.get('id')}/\n\n"
                "Archivos: ficha-b.pdf (PDF diseño B), ficha.json (ficha completa), reglas.json (reglas del asesor), ai_usage.json (coste), revision.md (revisión).\n",
                encoding="utf-8")
        rv_txt = (dst / "revision.md").read_text(encoding="utf-8")
        m = re.search(r"Nota: \*\*([\d.]+)/10", rv_txt)
        rows.append((f.get("reviewed") or "", f.get("id"), (f.get("title") or "")[:80], f.get("deadline", ""), m.group(1) if m else "—", u.get("model", ""), dst.name))
    rows.sort(reverse=True)
    fa_p = ROOT / "tenders" / "obras" / "cola_fallos.json"
    fa = json.loads(fa_p.read_text(encoding="utf-8")) if fa_p.exists() else {}
    led_p = ROOT / "tenders" / "obras" / "cola_gasto.json"
    led = json.loads(led_p.read_text(encoding="utf-8")) if led_p.exists() else {}
    out = ["# Fichas de licitaciones", "", f"{len(rows)} fichas publicadas, una carpeta por licitación. Se actualiza con cada tanda de la cola de obras.", ""]
    for mth, v in sorted(led.items()):
        out.append(f"- Cola de obras {mth}: {v.get('fichas')} peticiones, {v.get('ok')} fichas bien, {v.get('usd')} $ estimados")
    out += ["", "| Fecha | Nº | Obra | Cierre | Nota | Modelo | Carpeta |", "|---|---|---|---|---|---|---|"]
    out += [f"| {r[0]} | {r[1]} | {r[2]} | {r[3]} | {r[4]} | {r[5].split('/')[-1]} | [{r[6]}]({r[6]}/LEEME.md) |" for r in rows]
    if fa:
        out += ["", "## Peticiones fallidas (se reintenta una vez; tras 2 fallos se salta)", ""] + [f"- {k}: {v} fallo(s)" for k, v in sorted(fa.items())]
    (DEST / "INDICE.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"{len(rows)} fichas, {n_new} copiadas o actualizadas -> {DEST}")


if __name__ == "__main__":
    main()
