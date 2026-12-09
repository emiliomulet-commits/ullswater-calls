"""Audit of the AI readings against the full texts of the documents (local copy of the 100-tender sample)."""
import json, glob, re, sys, collections, os

LECT = sys.argv[1]
TXT = '/home/claude/eu/muestra'
FAM = {"desarrollo_aplicaciones", "infraestructura_operaciones", "soporte_usuarios", "ciberseguridad", "cloud_alojamiento",
       "telecomunicaciones_redes", "suministro_hardware", "licencias_software", "datos_analitica_ia", "web_portales_contenidos",
       "audiovisual_videoconferencia"}
TIPO = set("portatil sobremesa estacion_trabajo tableta movil monitor impresora periferico servidor almacenamiento backup red "
           "cortafuegos_seguridad_red audiovisual videoconferencia hpc cuantico software_sistema base_datos software_aplicacion "
           "plataforma_nube servicio_nube herramienta_desarrollo herramienta_seguridad licencia_suscripcion servicio_gestionado otro".split())
PERF = set("jefe_proyecto analista_negocio arquitecto desarrollador tester administrador_sistemas administrador_bd experto_seguridad "
           "cientifico_datos tecnico_soporte formador otro".split())
NIVEL = {"crea_marco", "pedido_en_marco", "contrato_aislado", "sistema_dinamico"}


def corpus(n):
    t = ""
    for f in glob.glob(f"{TXT}/{n}/txt/*.txt"):
        t += "\n" + open(f, errors="ignore").read()
    return t


def numbers(t):
    """All numbers in the text as floats (1 500 000 / 1,500,000 / 1.500.000 / 1.5 million / 30M)."""
    out = set()
    for m in re.finditer(r"(\d{1,3}(?:[ ., ']\d{3})+|\d+)(?:[.,](\d{1,2}))?\s*(million|mio|m\b|bn|billion)?", t, re.I):
        raw = re.sub(r"[ ., ']", "", m.group(1))
        try:
            v = float(raw + ("." + m.group(2) if m.group(2) else ""))
        except ValueError:
            continue
        mult = (m.group(3) or "").lower()
        if mult in ("million", "mio", "m"):
            out.add(v * 1e6)
            if m.group(2):
                out.add(float(m.group(1).replace(",", ".").replace(" ", "") + "." + m.group(2)) * 1e6 if m.group(1).isdigit() else v)
        if mult in ("bn", "billion"):
            out.add(v * 1e9)
        out.add(v)
    return out


def has_num(v, nums):
    if v in (None, 0):
        return True
    try:
        v = float(v)
    except (TypeError, ValueError):
        return True
    return any(abs(v - x) <= max(1, 0.005 * v) for x in nums)


def mentioned(word, low):
    w = (word or "").lower().strip()
    if len(w) < 2:
        return True
    w = re.sub(r"\s*\(.*?\)", "", w)
    return w in low or w.replace(" ", "") in low.replace(" ", "")


def v1view(d):
    """Map a v2 reading onto the v1 field names the checks use."""
    if "productos" not in d and "seleccion" in d and "facturacion_min" in (d.get("seleccion") or {}):
        return d
    if not any(k in d for k in ("productos", "objeto")) or "objeto_es" in (d.get("objeto") or {}):
        return d
    o, v, s, a, c = (d.get(k) or {} for k in ("objeto", "valor", "seleccion", "adjudicacion", "contexto"))
    al = d.get("alcance") or {}
    return {"alcance": {"clase_ti": al.get("clase_ti")},
            "objeto": {"objeto_es": o.get("es"), "familia_ti": o.get("familia") or al.get("familia_ti")},
            "valor": {"valor_estimado": v.get("importe"), "forma_contrato": v.get("forma"), "duracion_meses": v.get("meses")},
            "seleccion": {"facturacion_min": s.get("facturacion")},
            "adjudicacion": {"peso_calidad": a.get("calidad"), "peso_precio": a.get("precio")},
            "contexto": {"nivel_contractual": c.get("nivel"), "programa": c.get("programa")},
            "perfiles": [dict(p, perfil_norm=p.get("norm"), cita=p.get("c")) for p in d.get("perfiles") or [] if isinstance(p, dict)],
            "tecnologias": [dict(t, tipo_producto=t.get("tipo"), cita=t.get("c")) for t in d.get("productos") or [] if isinstance(t, dict)]}


res, defects = {}, collections.defaultdict(list)
for f in sorted(glob.glob(f"{LECT}/*.json")):
    r = json.load(open(f))
    n, d = r["n"], v1view(r.get("datos") or {})
    t = corpus(n)
    low = t.lower()
    nums = numbers(re.sub(r"\s+", " ", t))
    meta = next((e for e in json.load(open("/home/claude/repos/ullswater-calls/tenders/eu/muestra100.json")) if e["n"] == n), {})
    if meta.get("valor_ted"):
        nums.add(float(meta["valor_ted"]))
    D = []
    if "error" in d:
        D.append(("error_lectura", d["error"][:80]))
    al, ob, va = d.get("alcance") or {}, d.get("objeto") or {}, d.get("valor") or {}
    cls = al.get("clase_ti")
    # numbers that are not in any document
    for k in ("valor_estimado",):
        if va.get(k) and not has_num(va[k], nums) and not has_num(va[k], numbers(json.dumps(r.get("docs")))):
            D.append(("cifra_no_encontrada", f"valor_estimado={va[k]}"))
    sel = d.get("seleccion") or {}
    if isinstance(sel, dict) and sel.get("facturacion_min") and not has_num(sel["facturacion_min"], nums):
        D.append(("cifra_no_encontrada", f"facturacion_min={sel['facturacion_min']}"))
    # value present in the documents but not extracted
    if not va.get("valor_estimado") and re.search(r"(maximum|estimated|total)\s+(total\s+)?(amount|value|budget)[^.]{0,80}(eur|€)\s?\d", low) and cls in ("ti_nucleo", "ti_parcial"):
        D.append(("valor_no_extraido", ""))
    if isinstance(sel, dict) and not sel.get("facturacion_min") and re.search(r"turnover[^.]{0,120}(eur|€)\s?\d", low) and cls in ("ti_nucleo", "ti_parcial"):
        D.append(("facturacion_no_extraida", ""))
    adj = d.get("adjudicacion") or {}
    if isinstance(adj, dict) and adj.get("peso_calidad") is None and cls in ("ti_nucleo", "ti_parcial") and re.search(r"(quality|technical)[^.\n]{0,60}\d{2}\s?%", low):
        D.append(("pesos_no_extraidos", ""))
    # closed lists
    if ob.get("familia_ti") and ob["familia_ti"] not in FAM:
        D.append(("familia_fuera_de_lista", ob["familia_ti"]))
    for tch in d.get("tecnologias") or []:
        if not isinstance(tch, dict):
            D.append(("tecnologia_mal_formada", str(tch)[:40]))
            continue
        if tch.get("tipo_producto") and tch["tipo_producto"] not in TIPO:
            D.append(("tipo_producto_fuera_de_lista", tch["tipo_producto"]))
        fab = tch.get("fabricante")
        prod = str(tch.get("producto") or "")
        if fab and not mentioned(fab, low):
            if prod and any(mentioned(p, low) for p in re.split(r"[,/]", prod) if len(p.strip()) > 2):
                D.append(("marca_inferida_del_producto", f"{fab} / {prod}"))
            else:
                D.append(("posible_invencion", f"{fab} / {prod}"))
        if fab and re.search(r"commission|european union|agency|parliament", fab, re.I):
            D.append(("organismo_como_fabricante", fab))
        if tch.get("producto") and not fab and not tch.get("especificaciones") and not mentioned(tch["producto"], low):
            D.append(("producto_no_en_documentos", tch["producto"]))
        if not tch.get("cita"):
            D.append(("sin_cita", "tecnologia"))
    for p in d.get("perfiles") or []:
        if isinstance(p, dict) and p.get("perfil_norm") and p["perfil_norm"] not in PERF:
            D.append(("perfil_fuera_de_lista", p["perfil_norm"]))
    if cls in ("no_ti", "estudio_digital") and (len(d.get("perfiles") or []) > 0):
        D.append(("perfiles_en_no_ti", str(len(d.get("perfiles")))))
    # Guide 12
    ctx = d.get("contexto") or {}
    sysft = None
    for e in json.load(open("/home/claude/repos/ullswater-calls/tenders/eu/muestra100.json")):
        if e["n"] == n:
            sysft = e.get("sistema_contratacion_ft")
    niv = ctx.get("nivel_contractual") if isinstance(ctx, dict) else None
    if niv and niv not in NIVEL:
        D.append(("nivel_contractual_fuera_de_lista", niv))
    if sysft == "ESTABLISHMENT_FRAMEWORK_AGREEMENT" and niv and niv != "crea_marco":
        D.append(("marco_contradice_portal", f"{niv} vs portal marco"))
    if sysft == "PUBLIC_CONTRACT" and niv == "crea_marco":
        D.append(("marco_contradice_portal", "crea_marco vs portal contrato"))
    fc = va.get("forma_contrato")
    if niv == "crea_marco" and fc == "contrato_directo" or niv == "contrato_aislado" and fc and fc.startswith("marco"):
        D.append(("forma_vs_nivel_incoherente", f"{fc} / {niv}"))
    if isinstance(ctx, dict) and ctx.get("programa") and not mentioned(str(ctx["programa"]).split("(")[0].split(" - ")[0], low) and ctx["programa"] != "presupuesto_funcionamiento":
        D.append(("programa_no_en_documentos", str(ctx["programa"])[:60]))
    # citations to documents that were not read
    codes = {x["doc"] for x in r.get("docs") or []}
    bad = set(re.findall(r'"(?:doc|c)":\s*"(D\d+)', json.dumps(r.get("datos") or {}))) - codes
    if bad:
        D.append(("cita_a_documento_inexistente", ",".join(sorted(bad))))
    if (ob.get("objeto_es") or "") and re.search(r"\b(the|and|of|for)\b", ob["objeto_es"]) and not re.search(r"\b(el|la|de|para)\b", ob["objeto_es"]):
        D.append(("objeto_no_en_espanol", ""))
    res[n] = {"titulo": r.get("titulo"), "clase": cls, "defectos": D, "usd": r.get("uso", {}).get("usd"),
              "n_tec": len(d.get("tecnologias") or []), "objeto": ob.get("objeto_es"), "motivo": al.get("clase_ti_motivo"),
              "nivel": niv, "programa": ctx.get("programa") if isinstance(ctx, dict) else None, "sysft": sysft}
    for k, v in D:
        defects[k].append(n)
json.dump(res, open(f"/home/claude/eu/audit_{os.path.basename(LECT)}.json", "w"), ensure_ascii=False, indent=1)
print(len(res), "lecturas")
for k, v in sorted(defects.items(), key=lambda x: -len(x[1])):
    print(f"{k:35} {len(v):4}  licitaciones={len(set(v))}  {sorted(set(v))[:12]}")
