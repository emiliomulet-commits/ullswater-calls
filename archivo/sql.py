"""Escritura de SQL para D1, común a los recolectores del archivo."""
from datetime import datetime, timezone
from pathlib import Path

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
    """INSERT … ON CONFLICT: un dato que hoy falta (NULL) nunca pisa el que ya se guardó, salvo con `entera`.
    `conservar`: columnas que no cambian tras el alta."""
    cols = list(fila)
    sets = ", ".join((f"{c}=excluded.{c}" if entera else f"{c}=coalesce(excluded.{c},{tabla}.{c})") for c in cols if c not in clave and c not in conservar)
    return f"INSERT INTO {tabla} ({','.join(cols)}) VALUES ({','.join(q(fila[c]) for c in cols)}) ON CONFLICT({','.join(clave)}) DO UPDATE SET {sets};"


def partes(sql, sal, nombre, tope=20e6):
    """Ficheros de unos 20 MB, siempre cortados entre sentencias; el primero crea las tablas que falten."""
    lote, tam, i = [ESQUEMA], 0, 1
    for s in sql:
        if tam > tope:
            (Path(sal) / f"{nombre}_{i:03d}.sql").write_text("\n".join(lote), encoding="utf-8")
            lote, tam, i = [], 0, i + 1
        lote.append(s)
        tam += len(s.encode())
    (Path(sal) / f"{nombre}_{i:03d}.sql").write_text("\n".join(lote), encoding="utf-8")
