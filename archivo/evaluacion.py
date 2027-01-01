"""Lee las cifras de los avisos de resultados del portal Funding & Tenders («flash evaluation results»).

Regla: mejor sin dato que con un dato falso. Las tablas se leen celda a celda (columna o fila del topic); en el texto,
una cifra solo vale si está sola detrás de su etiqueta. Lo que no se entiende se guarda como texto (`ambito='texto'`).
  ambito 'topic'         cifras del propio topic
  ambito 'convocatoria'  el aviso solo da el total de la call: NO se puede sumar entre topics
"""
import html
import re
from html.parser import HTMLParser

CAMPOS = {
    "presentadas": r"(?:total )?number of (?:submitted proposals|proposals (?:submitted|received))",
    "inadmisibles": r"number of inadmissible proposals",
    "no_elegibles": r"number of ineligible proposals",
    "sobre_umbral": r"number of (?:above[- ]threshold proposals|proposals above[- ]threshold)",
    "reserva": r"number of proposals (?:in|on) the reserve list",
    "financiadas": r"number of (?:proposals (?:retained|selected|proposed) for funding|(?:selected|retained|funded) proposals)",
    "importe_solicitado": r"total (?:funding|budget) requested for submitted proposals",
    "importe_sobre_umbral": r"total budget requested for (?:the )?above[- ]threshold proposals",
    "importe_recomendado": r"total recommended funding for selected proposals",
}
ETIQUETA = {k: re.compile(rf"^\W*(?:{rx})\s*(?:\([^)]*\))?\s*(?:\[\d+\]|\*)*\s*:?\s*", re.I) for k, rx in CAMPOS.items()}
CODIGO = re.compile(r"\b[A-Z][A-Za-z0-9]+(?:-[A-Za-z0-9]+){2,}\b")
ENTERO = re.compile(r"^(?:\d{1,3}(?:[.,]\d{3})+|\d+)$")
DESGLOSE = re.compile(r"([A-Z][\w-]+-[\w-]+)\s*(?:\([^)]{0,40}\))?\s*[:–-]?\s+(\d+)\s+(?:submitted |full |stage 1 )?proposals?\b", re.I)


def limpio(s):
    return re.sub(r"\s+", " ", html.unescape(s or "")).strip()


class _Lector(HTMLParser):
    """Separa el aviso en tablas (rejillas de celdas, con colspan y rowspan resueltos) y líneas de texto."""
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tablas, self.lineas, self.pila, self.buf = [], [], [], ""

    def _linea(self):
        t = limpio(self.buf)
        if t:
            self.lineas.append(t)
        self.buf = ""

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "table":
            if not self.pila:
                self._linea()
            self.pila.append({"filas": [], "celda": None})
        elif self.pila and tag == "tr":
            self.pila[-1]["filas"].append([])
        elif self.pila and tag in ("td", "th"):
            num = lambda k: int(a[k]) if str(a.get(k) or "").isdigit() and 0 < int(a[k]) < 60 else 1
            self.pila[-1]["celda"] = ["", num("colspan"), num("rowspan")]
        elif not self.pila and tag in ("p", "br", "li", "div", "ul", "ol", "h1", "h2", "h3", "h4"):
            self._linea()

    def handle_endtag(self, tag):
        if self.pila and tag in ("td", "th") and self.pila[-1]["celda"] is not None:
            t = self.pila[-1]
            if not t["filas"]:
                t["filas"].append([])
            t["filas"][-1].append(t["celda"])
            t["celda"] = None
        elif self.pila and tag == "table":
            self.tablas.append(self._rejilla(self.pila.pop()["filas"]))
        elif not self.pila and tag in ("p", "li", "div", "h1", "h2", "h3", "h4"):
            self._linea()

    def handle_data(self, d):
        if self.pila:
            if self.pila[-1]["celda"] is not None:
                self.pila[-1]["celda"][0] += d + " "
        else:
            self.buf += d

    @staticmethod
    def _rejilla(filas):
        g, pend = [], {}
        for f in filas:
            fila, j = [], 0
            cel = iter(f)
            c = next(cel, None)
            while c is not None or j in pend:
                if j in pend:
                    txt, n = pend[j]
                    fila.append(txt)
                    if n > 1:
                        pend[j] = (txt, n - 1)
                    else:
                        del pend[j]
                    j += 1
                    continue
                txt = limpio(c[0])
                for _ in range(c[1]):
                    fila.append(txt)
                    if c[2] > 1:
                        pend[j] = (txt, c[2] - 1)
                    j += 1
                c = next(cel, None)
            g.append(fila)
        return g


def entero(s):
    s = limpio(s)
    return int(re.sub(r"\D", "", s)) if ENTERO.match(s) else None


def importe(s):
    """«EUR 70 408 991», «11.522.847,97 €», «12.5 million» → euros enteros; None si hay algo más que un importe."""
    s = limpio(s)
    m = re.match(r"^(?:EUR|€)?\s*(\d[\d\s.,]*?)\s*(million|m€|M EUR|M)?\s*(?:EUR|€|euros?)?\s*\.?$", s, re.I)
    if not m:
        return None
    n = m.group(1).strip()
    if m.group(2):
        return round(float(n.replace(",", ".")) * 1e6) if re.match(r"^\d+(?:[.,]\d+)?$", n) else None
    if not re.match(r"^\d{1,3}(?:[ .,]\d{3})*(?:[.,]\d{1,2})?$|^\d+(?:[.,]\d{1,2})?$", n):
        return None
    return int(re.sub(r"\D", "", re.sub(r"[.,]\d{1,2}$", "", n)) or 0)


def campo(etiqueta):
    for k, rx in ETIQUETA.items():
        m = rx.match(etiqueta)
        if m:
            return k, etiqueta[m.end():].strip()
    return None, ""


def valor(k, s):
    if not k.startswith("importe"):
        return entero(s)
    v = importe(s)
    return v if v is None or v == 0 or v >= 10000 else None  # menos de 10.000 €: la tabla va en millones y no lo dice


def es_topic(celda, ident):
    """La celda es el código del topic, completo o abreviado por el principio («PJ-02-4», «D4-05»)."""
    c = re.sub(r"\s+", "", celda).strip(":*").upper()
    i = ident.upper()
    return bool(c) and (c == i or (len(c) >= 4 and re.search(r"\d", c) and i.endswith("-" + c)))


def de_tablas(tablas, ident):
    """→ (cifras del topic, cifras de la call)"""
    topic, call = {}, {}
    for g in tablas:
        hallado = False
        for i, fila in enumerate(g):  # topics en columnas
            cols = [j for j, c in enumerate(fila) if es_topic(c, ident)]
            if len(cols) == 1 and cols[0] > 0 and any(campo(f[0])[0] for f in g[i + 1:] if f):
                for f in g[i + 1:]:
                    k = campo(f[0])[0] if f else None
                    if k and len(f) == len(fila) and valor(k, f[cols[0]]) is not None:
                        topic.setdefault(k, valor(k, f[cols[0]]))
                hallado = True
                break
        if hallado:
            continue
        for i, fila in enumerate(g):  # topics en filas
            ks = {j: campo(c)[0] for j, c in enumerate(fila) if campo(c)[0]}
            if not ks or 0 in ks:
                continue
            suyas = [f for f in g[i + 1:] if any(es_topic(c, ident) for j, c in enumerate(f) if j not in ks)]
            if len(suyas) == 1 and len(suyas[0]) == len(fila):
                for j, k in ks.items():
                    if valor(k, suyas[0][j]) is not None:
                        topic.setdefault(k, valor(k, suyas[0][j]))
            hallado = True
            break
        if not hallado and g and all(len(f) <= 2 for f in g):  # etiqueta | cifra, sin códigos: total de la call
            codigos = {c for f in g for x in f for c in CODIGO.findall(x)}
            if not codigos or codigos == {ident}:
                for f in g:
                    k = campo(f[0])[0] if len(f) == 2 else None
                    if k and valor(k, f[1]) is not None:
                        (topic if codigos else call).setdefault(k, valor(k, f[1]))
    return topic, call


def desglose(t, ident):
    """Listas «código: 15 proposals», «código: 15» o «código | 4 Submitted | … | 1 Above threshold». La lista sin la palabra
    «proposals» solo se acepta si sus cifras suman el total que anuncia el propio aviso."""
    i = ident.upper()
    m = re.search(re.escape(ident) + r"\s*\|\s*(\d+) Submitted\s*\|\s*\d+ Evaluated\s*\|\s*(\d+) Above threshold", t, re.I)
    if m:
        return {"presentadas": int(m[1]), "sobre_umbral": int(m[2])}
    d = {n for c, n in DESGLOSE.findall(t) if c.upper().strip("-") == i}
    if len(d) == 1:
        return {"presentadas": int(d.pop())}
    tot = re.search(r"(\d+)\s+(?:full |stage 1 )?proposals (?:have been|were|has been) submitted", t, re.I)
    if tot and not d:
        pares = re.findall(r"([A-Z][A-Za-z0-9]+(?:-[A-Za-z0-9]+){3,})\s*(?:\([^)]{0,40}\))?\s*[:–-]?\s*(\d{1,4})(?![\w.,/-]*\w)", t[tot.end():])
        if len({c for c, _ in pares}) == len(pares) and sum(int(n) for _, n in pares) == int(tot[1]):
            return next(({"presentadas": int(n)} for c, n in pares if c.upper() == i), {})
    return {}


def de_texto(lineas, ident):
    topic, call = {}, {}
    todo = " ".join(lineas)
    topic.update(desglose(todo, ident))
    actual, bloques = None, []  # [código o None, {cifras}]
    for n, l in enumerate(lineas):
        k, resto = campo(l)
        if not k:
            cods = [c for c in CODIGO.findall(l) if c.upper() == ident.upper() or re.search(r"\d", c)]
            if len(set(cods)) == 1 and len(l) < 260:
                actual = cods[0]
            elif cods:
                actual = "?"  # varios códigos en la línea: no se sabe de quién son las cifras que siguen
            continue
        if not resto and n + 1 < len(lineas) and not campo(lineas[n + 1])[0]:
            resto = lineas[n + 1]
        v = valor(k, resto)
        if k == "presentadas" or not bloques or bloques[-1][0] != actual:
            bloques.append([actual, {}])
        if v is not None:
            bloques[-1][1].setdefault(k, v)
    suyos = [b for c, b in bloques if c and c.upper() == ident.upper() and b]
    if len(suyos) == 1:
        topic.update(suyos[0])
    elif not suyos and len(bloques) == 1 and bloques[0][1]:
        c = bloques[0][0]
        if c is None or c == "?" or ident.upper().startswith(c.upper()):
            call = bloques[0][1]
    return topic, call


def coherente(d):
    p = d.get("presentadas")
    return p is not None and p < 60000 and all(d.get(k, 0) <= p for k in ("inadmisibles", "no_elegibles", "sobre_umbral", "financiadas", "reserva")) \
        and d.get("inadmisibles", 0) + d.get("no_elegibles", 0) + d.get("sobre_umbral", 0) <= p


def evaluacion(ident, infos):
    """Reúne todos los avisos de un topic (del más antiguo al más nuevo) y devuelve sus cifras, o None si no hay avisos de resultados."""
    topic, call, avisos, fecha = {}, {}, [], ""
    for i in sorted(infos, key=lambda i: str(i.get("approvalDate") or i.get("lastChangeDate") or "")):
        h = i.get("content") or ""
        if not re.search(r"evaluation\s+results|results\s+of\s+the\s+evaluation|call\s+results|proposals\s+(?:have\s+been\s+)?submitted|submitted\s+proposals", limpio(re.sub(r"<[^>]+>", " ", h)), re.I):
            continue
        p = _Lector()
        p.feed(h)
        p.close()
        p._linea()
        t1, c1 = de_tablas(p.tablas, ident)
        t2, c2 = de_texto(p.lineas, ident)
        t, c = {**t2, **t1}, {**c2, **c1}
        if t.get("presentadas") is None and len(t) > 0:
            t = {**({"presentadas": topic["presentadas"]} if "presentadas" in topic else {}), **t}
        if coherente(t):
            topic = {**topic, **t} if coherente({**topic, **t}) else t
        if coherente(c):
            call = c
        f = str(i.get("approvalDate") or i.get("lastChangeDate") or "")[:10]
        txt = limpio(re.sub(r"<[^>]+>", " ", h))
        if txt not in [a["texto"] for a in avisos]:
            avisos.append({"fecha": f, "texto": txt[:8000]})
        fecha = max(fecha, f)
    if not avisos:
        return None
    d, ambito = (topic, "topic") if topic else (call, "convocatoria") if call else ({}, "texto")
    return {"ambito": ambito, **d, "publicado": fecha, "avisos": avisos}
