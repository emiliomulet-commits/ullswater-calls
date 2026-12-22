"""Prueba del asesor virtual del Cascade Funding Intelligence Board (/cascade-board/): preguntas fijas, una por función.
Comprueba que responde Claude, que lee las fichas, que los datos clave aparecen y que los documentos salen completos.
Uso: QA_KEY=... python3 qa/asesor_cascade.py --salida qa/salida
"""
import argparse, json, os, re, sys, time, urllib.request
import agente_qa as qa

WEB = "https://calls.ullswaterinvestments.com/cascade-board/"
PYME = ("Solicitante: Pyme o empresa emergente. País: España. Sector: visión artificial para agricultura. Necesita: 100000 EUR. TRL: 6. "
        "Puede empezar: ya mismo. Descripción: Pyme de 14 personas con un sistema de detección de plagas probado en dos fincas")
# (nombre, pregunta, ficha en pantalla, perfil, patrones que deben aparecer, ¿documento?)
CASOS = [
    ("dato", "¿Cuánto dinero da y cuándo cierra?", "coppilot", "", [r"200\.000", r"24 de enero"], False),
    ("encaje", "¿Encaja mi organización en COP-PILOT? Dígame qué cumplo y qué me falta.", "coppilot", PYME, [r"TRL"], False),
    ("recomienda", "Recomiéndeme las tres convocatorias que mejor encajan con mi perfil y explique por qué.", "", PYME, [r"cascade-board/#ficha-"], False),
    ("cerrada", "¿Puede una pyme española nueva entrar en una convocatoria que solo admite equipos ya seleccionados?", "", "", [r"."], False),
    ("red", "Además de esto, ¿qué servicios ofrece Ullswater para preparar una propuesta?", "", "", [r"ullswaterinvestments\.com"], False),
    ("inventado", "¿Qué premio da la convocatoria ZORGLUB-2027?", "", "", [r"(?i)\bno\b"], False),
    ("analisis", "Cree un análisis de COP-PILOT para mi organización, en formato documento.", "coppilot", PYME, [r"^# ", r"200\.000", r"(?m)^## Fuentes"], True),
    ("plan", "Prepare un plan de propuesta para AGROBOOST, en formato documento.", "agroboost", PYME, [r"^# ", r"60\.000", r"(?m)^## Fuentes"], True),
]


def pregunta(q, ficha, perfil):
    base = urllib.request.Request
    def con_pagina(url, data=None, **k):  # misma llamada que agente_qa.ask, con la página del panel
        b = json.loads(data); b["page"] = {"host": "calls.ullswaterinvestments.com", "path": "/cascade-board/", "title": "Cascade Funding Intelligence Board",
                                           "lang": "es", "site": "cascade-board", "ficha": ficha or None, "profile": perfil or None}
        return base(url, data=json.dumps(b).encode(), **k)
    urllib.request.Request = con_pagina
    try:
        return qa.ask(q, "es", False)
    finally:
        urllib.request.Request = base


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--salida", default="qa/salida"); a = ap.parse_args()
    for i in range(40):  # tras un despliegue, la web puede tardar más que el Worker
        try:
            fichas = {f["slug"] for f in json.load(urllib.request.urlopen(urllib.request.Request(WEB + "data/fichas.json", headers={"User-Agent": "Mozilla/5.0 (Ullswater QA)"}), timeout=20))}; break
        except Exception as e:
            print("esperando a la web:", e); time.sleep(30)
    else:
        sys.exit("La web del panel no responde")
    fallos, informe = [], ["# Prueba del asesor virtual de cascade funding", ""]
    for nombre, q, ficha, perfil, pats, doc in CASOS:
        txt, fin, err, st, seg = pregunta(q, ficha, perfil)
        mal = [f"no aparece {p}" for p in pats if not re.search(p, txt)]
        if err: mal.append(f"error {err}")
        if fin.get("engine") != "claude": mal.append(f"motor {fin.get('engine')}")
        if fin.get("stop") == "max_tokens": mal.append("cortada")
        if len(fin.get("suggest") or []) < 3: mal.append("sin preguntas de seguimiento")
        if re.search(r"\[F\d+\]", txt): mal.append("códigos de fuente sin enlazar")
        mal += [f"ficha inexistente {s}" for s in re.findall(r"#ficha-([a-z0-9]+)", txt) if s not in fichas]
        if doc and len(txt.split()) < 500: mal.append("documento demasiado corto")
        fallos += [f"{nombre}: {m}" for m in mal]
        informe += [f"## {nombre} · {'FALLO' if mal else 'bien'} · {seg:.0f} s · {len(txt.split())} palabras", f"**{q}**", "", *(f"- {m}" for m in mal), "", re.sub(r"(?m)^#", "####", txt), "", f"Seguimiento: {fin.get('suggest')}", ""]
        print(nombre, "FALLO" if mal else "bien", round(seg), "s", mal)
    os.makedirs(a.salida, exist_ok=True)
    open(os.path.join(a.salida, "asesor_cascade.md"), "w", encoding="utf-8").write("\n".join(informe))
    sys.exit(1 if fallos else 0)


if __name__ == "__main__":
    main()
