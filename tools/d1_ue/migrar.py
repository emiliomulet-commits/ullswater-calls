"""Move the D1 database «ullswater-ai» (chat log, leads, fichas, benchmark, events) to a new D1 with EU jurisdiction.

Emilio 5-12-2026: all data hosted in the EU. A D1 jurisdiction can only be set when the database is created, so the
data is copied to a new database «ullswater-ai-ue» (jurisdiction eu) and both Workers (ullswater-ai, ullswater-fichas)
are pointed at it. The old database is never changed or deleted here: it stays as a read-only backup until Emilio says so.

Run by .github/workflows/migrar-d1-ue.yml with MODE:
  copiar  create the EU database (once), empty it and copy every table of the old one; check row counts per table;
          write the new id into worker/wrangler.toml and worker-fichas/wrangler.toml. Refused once the EU database is live.
  delta   after the Workers switched (deploy): copy the rows written to the old database in between (INSERT OR IGNORE).
          Marks the EU database as live, so «copiar» can never empty it again.
  contar  only print the row counts of both databases.
Needs CLOUDFLARE_API_TOKEN (D1 edit) and CLOUDFLARE_ACCOUNT_ID.
"""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORK = Path(os.environ.get("D1_WORK", "/tmp/d1ue"))
OLD_NAME, OLD_ID = "ullswater-ai", "5d2c792c-7fb2-4f6a-91ef-5b717e216266"
NEW_NAME = "ullswater-ai-ue"
SKIP_DELTA = {"hits", "ficha_hits", "benchmark_hits", "topic_cache"}  # rate-limit counters and a cache: nothing to carry over
TOMLS = [ROOT / "worker" / "wrangler.toml", ROOT / "worker-fichas" / "wrangler.toml"]


def wr(*args, capture=True):
    cmd = ["npx", "-y", "wrangler@4", *args]
    print("$", " ".join(cmd), flush=True)
    r = subprocess.run(cmd, cwd=WORK, capture_output=capture, text=True)
    if r.returncode:
        print((r.stdout or "")[-3000:], (r.stderr or "")[-3000:], flush=True)
        sys.exit(f"wrangler failed: {' '.join(args[:3])}")
    return r.stdout if capture else ""


def query(db, sql):
    out = wr("d1", "execute", db, "--remote", "--json", "--command", sql)
    data = json.loads(out[out.index("["):])
    return data[0]["results"]


def tables(db):
    return [r["name"] for r in query(db, "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE '\\_cf\\_%' ESCAPE '\\' "
                                         "AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\' ORDER BY name")]


def counts(db, names):
    # one query per table: D1 refuses compound SELECTs with more than a few terms
    return {t: query(db, f'SELECT count(*) AS n FROM "{t}"')[0]["n"] for t in names}


def new_db():
    """(id, jurisdiction) of the EU database, created on first use."""
    def find():
        for d in json.loads(wr("d1", "list", "--json")):
            if d["name"] == NEW_NAME:
                return d
    d = find()
    if not d:
        wr("d1", "create", NEW_NAME, "--jurisdiction", "eu")
        d = find()
    if not d:
        sys.exit("the EU database was not created")
    return d["uuid"], d.get("jurisdiction")


def write_config(new_id):
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "wrangler.toml").write_text(
        'name = "d1-ue"\ncompatibility_date = "2026-11-01"\n'
        f'[[d1_databases]]\nbinding = "OLD"\ndatabase_name = "{OLD_NAME}"\ndatabase_id = "{OLD_ID}"\n'
        f'[[d1_databases]]\nbinding = "NEW"\ndatabase_name = "{NEW_NAME}"\ndatabase_id = "{new_id}"\n', encoding="utf-8")


def is_live():
    try:
        return bool(query(NEW_NAME, "SELECT v FROM config WHERE k='ue_en_produccion'"))
    except SystemExit:
        return False  # no config table yet


def export(table, schema=True):
    f = WORK / f"{table}{'' if schema else '.data'}.sql"
    args = ["d1", "export", OLD_NAME, "--remote", "--table", table, "--output", str(f)]
    if not schema:
        args.append("--no-schema")
    wr(*args)
    return f


def report(title, old, new, expected=None):
    lines = [f"### {title}", "", "| tabla | antigua | UE |" + (" copiadas |" if expected else ""), "|---|---:|---:|" + ("---:|" if expected else "")]
    for t in sorted(set(old) | set(new)):
        lines.append(f"| {t} | {old.get(t, '—')} | {new.get(t, '—')} |" + (f" {expected.get(t, '—')} |" if expected else ""))
    txt = "\n".join(lines) + "\n"
    print(txt, flush=True)
    if os.environ.get("GITHUB_STEP_SUMMARY"):
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as fh:
            fh.write(txt + "\n")


def main():
    mode = os.environ.get("MODE", "copiar")
    WORK.mkdir(parents=True, exist_ok=True)
    write_config("00000000-0000-0000-0000-000000000000")
    new_id, jur = new_db()
    print("EU database", NEW_NAME, new_id, "jurisdiction:", jur, flush=True)
    if jur != "eu":
        sys.exit(f"{NEW_NAME} exists with jurisdiction {jur}, not eu: stop")
    write_config(new_id)
    old_t = tables(OLD_NAME)
    if mode == "contar":
        report("Filas por tabla", counts(OLD_NAME, old_t), counts(NEW_NAME, tables(NEW_NAME)))
        return
    if mode == "copiar":
        if is_live():
            sys.exit("The EU database is already live (config ue_en_produccion): «copiar» would empty it. Use «delta».")
        for t in tables(NEW_NAME):
            query(NEW_NAME, f'DROP TABLE IF EXISTS "{t}"')
        expected, files = {}, []
        for t in old_t:
            f = export(t)
            expected[t] = sum(1 for ln in f.read_text(encoding="utf-8").splitlines() if ln.startswith("INSERT INTO"))
            files.append(f)
        full = WORK / "todo.sql"
        full.write_text("\n".join(f.read_text(encoding="utf-8") for f in files), encoding="utf-8")
        wr("d1", "execute", NEW_NAME, "--remote", "--file", str(full), "-y", capture=False)
        new_c = counts(NEW_NAME, tables(NEW_NAME))
        report("Copia a la base UE", counts(OLD_NAME, old_t), new_c, expected)
        short = [t for t in old_t if new_c.get(t, -1) < expected[t]]
        if short:
            sys.exit(f"rows missing in the EU database: {short}")
        idx = "SELECT name FROM sqlite_master WHERE type='index' AND sql IS NOT NULL ORDER BY name"
        for r in query(OLD_NAME, "SELECT sql FROM sqlite_master WHERE type='index' AND sql IS NOT NULL"):  # a per-table export leaves indexes out
            query(NEW_NAME, re.sub(r"^CREATE (UNIQUE )?INDEX ", lambda m: f"CREATE {m.group(1) or ''}INDEX IF NOT EXISTS ", r["sql"]))
        lost = sorted({r["name"] for r in query(OLD_NAME, idx)} - {r["name"] for r in query(NEW_NAME, idx)})
        if lost:
            sys.exit(f"indexes missing in the EU database: {lost}")
        for p in TOMLS:  # point both Workers at the EU database (deployed when the PR is merged)
            s = p.read_text(encoding="utf-8")
            s2 = s.replace(f'database_name = "{OLD_NAME}"\ndatabase_id = "{OLD_ID}"', f'database_name = "{NEW_NAME}"\ndatabase_id = "{new_id}"')
            if s2 != s:
                p.write_text(s2, encoding="utf-8")
        (ROOT / "tools" / "d1_ue" / "d1_id.txt").write_text(new_id + "\n", encoding="utf-8")
        return
    if mode == "delta":
        if not query(OLD_NAME, "SELECT 1 AS ok"):
            sys.exit("old database not reachable")
        for t in old_t:
            if t in SKIP_DELTA:
                continue
            f = export(t, schema=False)
            s = re.sub(r"^INSERT INTO ", "INSERT OR IGNORE INTO ", f.read_text(encoding="utf-8"), flags=re.M)
            if "INSERT" not in s:
                continue
            f.write_text(s, encoding="utf-8")
            wr("d1", "execute", NEW_NAME, "--remote", "--file", str(f), "-y", capture=False)
        query(NEW_NAME, "CREATE TABLE IF NOT EXISTS config (k TEXT PRIMARY KEY, v TEXT NOT NULL)")
        query(NEW_NAME, "INSERT OR IGNORE INTO config (k, v) VALUES ('ue_en_produccion', datetime('now'))")
        report("Delta tras el cambio", counts(OLD_NAME, old_t), counts(NEW_NAME, tables(NEW_NAME)))
        return
    sys.exit(f"unknown MODE {mode}")


if __name__ == "__main__":
    main()
