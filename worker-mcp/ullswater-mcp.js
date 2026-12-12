// ullswater-mcp · «Ullswater · Funding & Tenders»
// Servidor MCP remoto (Streamable HTTP, sin estado) con las convocatorias UE, las ayudas nacionales de España, Italia y
// Portugal y las licitaciones públicas que ya publica Ullswater. Fase 1: abierto, solo lectura, 30 consultas al día por usuario.
// Las licitaciones se muestran como escaparate: título, organismo, importe y plazo (sin resumen).

const NOMBRE = "ullswater-funding-tenders";
const TITULO = "Ullswater · Funding & Tenders";
const VERSION = "1.1.0";
const PROTOCOLOS = ["2025-11-25", "2025-06-18", "2025-03-26"];

const FUENTES = {
  ue: "https://calls.ullswaterinvestments.com/data/calls.json",
  es: "https://www.ullswaterinvestments.com/es/ayudas/ayudas.json",
  it: "https://www.ullswaterinvestments.com/it/agevolazioni/agevolazioni.json",
  pt: "https://www.ullswaterinvestments.com/pt/apoios/apoios.json",
  lic_ue: "https://tenders.ullswaterinvestments.com/data/eu.json",
  lic: (c) => `https://tenders.ullswaterinvestments.com/data/ted/${c}.json`,
};
const PAISES_TED = ["ESP", "ITA", "PRT", "FRA", "DEU", "BEL", "NLD", "POL", "AUT", "IRL", "GRC", "SWE", "FIN", "DNK",
  "CZE", "ROU", "HRV", "SVN", "SVK", "HUN", "BGR", "LTU", "LVA", "EST", "LUX", "MLT", "CYP", "NOR", "CHE"];
const PIE = "Fuente: Ullswater Investments (www.ullswaterinvestments.com). Fichas completas y asesoramiento para preparar la solicitud o la oferta: https://www.ullswaterinvestments.com/";
const ANOT = { readOnlyHint: true, destructiveHint: false, idempotentHint: true, openWorldHint: false };

const HERRAMIENTAS = [
  {
    name: "buscar_convocatorias_ue",
    title: "Buscar convocatorias europeas",
    description: "Busca convocatorias de financiación de la UE (Horizonte Europa, Digital Europe, LIFE, CEF, EDF, Erasmus+, Interreg, cascada…) abiertas o próximas. Devuelve título, programa, estado, fechas, presupuesto y enlace a la ficha de Ullswater.",
    inputSchema: {
      type: "object",
      properties: {
        texto: { type: "string", description: "Palabras clave (en inglés funciona mejor): p. ej. 'artificial intelligence health', 'hydrogen'" },
        programa: { type: "string", description: "Código del programa, p. ej. HORIZON, DIGITAL, LIFE, CEF, EDF, ERASMUS2027" },
        estado: { type: "string", enum: ["open", "forthcoming", "any"], description: "Abiertas, próximas o todas (por defecto, todas)" },
        cierra_antes_de: { type: "string", description: "Fecha AAAA-MM-DD: solo las que cierran antes" },
        limite: { type: "integer", minimum: 1, maximum: 20, description: "Número de resultados (máximo 20, por defecto 10)" },
      },
    },
    annotations: { ...ANOT, title: "Buscar convocatorias europeas" },
  },
  {
    name: "resumen_convocatoria_ue",
    title: "Resumen de una convocatoria europea",
    description: "Devuelve el resumen de una convocatoria europea por su id (el que da buscar_convocatorias_ue): condiciones básicas, fechas, presupuesto, enlaces oficiales y ficha de Ullswater.",
    inputSchema: { type: "object", properties: { id: { type: "string", description: "Id de la convocatoria" } }, required: ["id"] },
    annotations: { ...ANOT, title: "Resumen de una convocatoria europea" },
  },
  {
    name: "buscar_ayudas_nacionales",
    title: "Buscar ayudas de España, Italia o Portugal",
    description: "Busca ayudas y subvenciones públicas para empresas en España (BDNS, estatales y autonómicas), Italia (Incentivi) o Portugal (Portugal 2030). Devuelve título, organismo, región, presupuesto, plazo y enlace.",
    inputSchema: {
      type: "object",
      properties: {
        pais: { type: "string", enum: ["ES", "IT", "PT"], description: "ES = España, IT = Italia, PT = Portugal" },
        texto: { type: "string", description: "Palabras clave en el idioma del país, p. ej. 'digitalización', 'energia', 'inovação'" },
        region: { type: "string", description: "Comunidad autónoma o región, p. ej. 'Andalucía', 'Lombardia', 'Norte'" },
        solo_abiertas: { type: "boolean", description: "Solo las abiertas (por defecto, sí)" },
        limite: { type: "integer", minimum: 1, maximum: 20 },
      },
      required: ["pais"],
    },
    annotations: { ...ANOT, title: "Buscar ayudas nacionales" },
  },
  {
    name: "resumen_ayuda_nacional",
    title: "Resumen de una ayuda nacional",
    description: "Devuelve el resumen de una ayuda de España, Italia o Portugal por su id (el que da buscar_ayudas_nacionales).",
    inputSchema: {
      type: "object",
      properties: { pais: { type: "string", enum: ["ES", "IT", "PT"] }, id: { type: "string" } },
      required: ["pais", "id"],
    },
    annotations: { ...ANOT, title: "Resumen de una ayuda nacional" },
  },
  {
    name: "buscar_licitaciones",
    title: "Buscar licitaciones públicas",
    description: "Busca licitaciones públicas abiertas de las instituciones de la UE o publicadas en TED por país. Devuelve título, organismo, importe, plazo, fecha de publicación y CPV. " +
      "Para TI, software o informática usa sector='ti' (o 'ciberseguridad', 'cloud', 'consultoria'); usa cpv solo si el usuario da códigos concretos. " +
      "Para 'publicadas esta semana / este mes' usa publicadas_desde con la fecha de inicio del periodo y orden='publicacion_desc'. " +
      "Los pliegos analizados y las fichas de licitación son un servicio de suscripción de Ullswater.",
    inputSchema: {
      type: "object",
      properties: {
        texto: { type: "string", description: "Palabras clave, p. ej. 'software', 'ciberseguridad', 'cloud'. Se buscan en el título y el objeto del contrato" },
        ambito: { type: "string", description: "EU para instituciones de la UE, o código de país ISO de 3 letras para TED (ESP, ITA, PRT, FRA, DEU…). Por defecto, ESP" },
        importe_minimo: { type: "number", description: "Importe mínimo en euros" },
        sector: { type: "string", enum: ["ti", "ciberseguridad", "cloud", "consultoria"], description: "Atajo a grupos de códigos CPV del sector" },
        cpv: { type: "array", items: { type: "string" }, description: "Códigos CPV o prefijos, p. ej. ['72', '48']. Coincide con cualquier CPV del anuncio" },
        publicadas_desde: { type: "string", description: "Fecha AAAA-MM-DD: solo las publicadas ese día o después" },
        publicadas_hasta: { type: "string", description: "Fecha AAAA-MM-DD: solo las publicadas ese día o antes" },
        orden: { type: "string", enum: ["relevancia", "plazo_asc", "publicacion_desc", "importe_desc"], description: "Por defecto, relevancia si hay texto y plazo más próximo si no" },
        campos_texto: { type: "string", enum: ["titulo_objeto", "todo"], description: "Dónde buscar el texto: título y objeto (por defecto) o también organismo y referencia" },
        limite: { type: "integer", minimum: 1, maximum: 20 },
      },
    },
    annotations: { ...ANOT, title: "Buscar licitaciones públicas" },
  },
];

// ---------- utilidades ----------
const norm = (s) => String(s ?? "").normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();
const hoy = () => new Date().toISOString().slice(0, 10);
const eur = (n) => (typeof n === "number" && n > 0 ? new Intl.NumberFormat("es-ES", { maximumFractionDigits: 0 }).format(n) + " €" : "no indicado");
const corta = (s, n = 400) => { s = String(s ?? "").replace(/\s+/g, " ").trim(); return s.length > n ? s.slice(0, n - 1) + "…" : s; };
const lim = (x, d = 10) => Math.max(1, Math.min(20, parseInt(x, 10) || d));

function puntua(campos, texto) {
  const t = norm(texto).split(/\s+/).filter((w) => w.length > 2);
  if (!t.length) return 1;
  const h = norm(campos.join(" "));
  let p = 0;
  for (const w of t) if (h.includes(w)) p++;
  return p / t.length;
}
function filtra(lista, campos, texto, extra, n) {
  const r = [];
  for (const x of lista) {
    if (extra && !extra(x)) continue;
    const s = puntua(campos(x), texto);
    if (texto && s < 0.5) continue;
    r.push([s, x]);
  }
  r.sort((a, b) => b[0] - a[0]);
  return { total: r.length, items: r.slice(0, n).map((e) => e[1]) };
}

async function datos(url) {
  const r = await fetch(url, { cf: { cacheTtl: 3600, cacheEverything: true }, headers: { "User-Agent": "ullswater-mcp" } });
  if (!r.ok) throw new Error(`No se pudo leer ${url} (${r.status})`);
  return r.json();
}

// ---------- herramientas ----------
async function buscarUE(a) {
  const d = await datos(FUENTES.ue);
  const est = a.estado && a.estado !== "any" ? a.estado : null;
  const prog = a.programa ? norm(a.programa) : null;
  const { total, items } = filtra(d.calls || [], (c) => [c.title, c.callTitle, c.programmeName, c.summary, (c.tags || []).join(" ")], a.texto,
    (c) => (!est || c.status === est) && (!prog || norm(c.programme).includes(prog) || norm(c.programmeName).includes(prog)) &&
      (!a.cierra_antes_de || (c.deadline && c.deadline <= a.cierra_antes_de)), lim(a.limite));
  if (!items.length) return `No he encontrado convocatorias europeas con esos criterios.\n\n${PIE}`;
  const l = items.map((c, i) => `${i + 1}. ${c.title}\n   id: ${c.id} · ${c.programmeName || c.programme} · ${c.status === "open" ? "abierta" : c.status === "forthcoming" ? "próxima" : c.status}\n   Apertura ${c.opening || "—"} · cierre ${c.deadline || "—"} · presupuesto ${eur(c.budget)}\n   ${fichaUE(c)}`);
  return `Convocatorias europeas (${items.length} de ${total}):\n\n${l.join("\n\n")}\n\n${PIE}`;
}
const fichaUE = (c) => `https://calls.ullswaterinvestments.com/call/${String(c.id).toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "")}/`;

async function resumenUE(a) {
  const d = await datos(FUENTES.ue);
  const c = (d.calls || []).find((x) => String(x.id) === String(a.id));
  if (!c) return `No encuentro la convocatoria ${a.id}. Búscala primero con buscar_convocatorias_ue.`;
  const filas = [
    `${c.title}`,
    `Programa: ${c.programmeName || c.programme}${c.call ? ` · convocatoria ${c.call}` : ""}`,
    `Estado: ${c.status} · apertura ${c.opening || "—"} · cierre ${c.deadline || "—"}${c.deadlineModel ? ` (${c.deadlineModel})` : ""}`,
    `Presupuesto: ${eur(c.budget)}${c.grants ? ` · nº de proyectos previsto: ${c.grants}` : ""}${c.minEU || c.maxEU ? ` · aportación UE por proyecto: ${eur(c.minEU)} – ${eur(c.maxEU)}` : ""}`,
    c.actions && c.actions.length ? `Tipos de acción: ${c.actions.join(", ")}` : "",
    `Resumen: ${corta(c.summary, 900)}`,
    `Portal oficial: ${c.url || "—"}`,
    `Ficha de Ullswater: ${fichaUE(c)}`,
  ].filter(Boolean);
  return `${filas.join("\n")}\n\n${PIE}`;
}

function normAyuda(pais, x) {
  if (pais === "ES") return { id: x.id, titulo: x.titulo, org: x.organismo, region: x.region || x.ambito, importe: x.presupuesto, fin: x.fin, abierta: x.estado === "abierta", resumen: x.resumen, ficha: `https://www.ullswaterinvestments.com/es/ayudas/convocatoria/${x.id}/`, oficial: x.bdns || x.sede || x.bases, extra: [x.finalidad, (x.beneficiarios || []).join(", ")] };
  if (pais === "IT") return { id: x.id, titulo: x.titolo, org: x.ente, region: (x.regioni || []).join(", ") || x.regione, importe: x.stanziamento, fin: x.chiusura, abierta: x.stato === "aperto", resumen: [ (x.forme || []).join(", "), (x.obiettivi || []).join(", "), (x.settori || []).join(", ") ].filter(Boolean).join(" · "), ficha: x.url, oficial: x.link, extra: [(x.dimensioni || []).join(", ")] };
  return { id: x.codigo, titulo: x.titulo, org: x.programa, region: x.regiao, importe: x.dotacao, fin: x.fim, abierta: x.estado === "aberto", resumen: [x.para, (x.fundos || []).join(", "), (x.tipologias || []).slice(0, 5).join("; ")].filter(Boolean).join(" · "), ficha: x.url || "https://www.ullswaterinvestments.com/pt/apoios/", oficial: (x.documentos && x.documentos[0] && (x.documentos[0].url || x.documentos[0])) || "", extra: [x.titulo_en] };
}
async function listaAyudas(pais) {
  const d = await datos(pais === "ES" ? FUENTES.es : pais === "IT" ? FUENTES.it : FUENTES.pt);
  const l = pais === "ES" ? d.calls : pais === "IT" ? d.incentives : d.notices;
  return (l || []).map((x) => normAyuda(pais, x));
}
async function buscarAyudas(a) {
  const pais = String(a.pais || "").toUpperCase();
  if (!["ES", "IT", "PT"].includes(pais)) return "Indica el país: ES, IT o PT.";
  const abiertas = a.solo_abiertas !== false;
  const reg = a.region ? norm(a.region) : null;
  const { total, items } = filtra(await listaAyudas(pais), (x) => [x.titulo, x.org, x.resumen, ...x.extra], a.texto,
    (x) => (!abiertas || x.abierta) && (!reg || norm(x.region).includes(reg)), lim(a.limite));
  const nombre = { ES: "España", IT: "Italia", PT: "Portugal" }[pais];
  if (!items.length) return `No he encontrado ayudas en ${nombre} con esos criterios.\n\n${PIE}`;
  const l = items.map((x, i) => `${i + 1}. ${x.titulo}\n   id: ${x.id} · ${x.org || "—"} · ${x.region || "—"}\n   Presupuesto ${eur(x.importe)} · plazo hasta ${x.fin || "—"}\n   ${x.ficha}`);
  return `Ayudas en ${nombre} (${items.length} de ${total}):\n\n${l.join("\n\n")}\n\n${PIE}`;
}
async function resumenAyuda(a) {
  const pais = String(a.pais || "").toUpperCase();
  if (!["ES", "IT", "PT"].includes(pais)) return "Indica el país: ES, IT o PT.";
  const x = (await listaAyudas(pais)).find((y) => String(y.id) === String(a.id));
  if (!x) return `No encuentro la ayuda ${a.id}. Búscala primero con buscar_ayudas_nacionales.`;
  return [x.titulo, `Organismo: ${x.org || "—"}`, `Ámbito: ${x.region || "—"}`, `Presupuesto: ${eur(x.importe)}`,
    `Plazo: hasta ${x.fin || "—"} (${x.abierta ? "abierta" : "cerrada o próxima"})`, x.resumen ? `Resumen: ${corta(x.resumen, 900)}` : "",
    x.oficial ? `Fuente oficial: ${x.oficial}` : "", `Ficha de Ullswater: ${x.ficha}`].filter(Boolean).join("\n") + `\n\n${PIE}`;
}

// Grupos de CPV por sector. "ti" usa los mismos prefijos que la clasificación TI de tenders/ (fetch_italy.py, fetch_portugal.py).
// Los demás grupos son una primera propuesta: revisar contra el vocabulario CPV 2008.
const SECTORES = {
  ti: { cpv: ["302", "32", "48", "72", "50312", "50313", "50314", "50315", "50316", "50320", "50323", "50324", "50330", "50331",
    "50332", "50333", "50334", "51300", "51600", "64200", "45314"], excl: ["3232", "3235", "3236"], incl: ["32323500"],
    titulo: /\b(software|cloud|nube|informatic\w*|hardware|servidor(es)?|data ?center|ciber\w*|cyber\w*|saas|licencias?|aplicaci[oó]n|plataforma digital|digitalizaci\w*)\b/i },
  ciberseguridad: { cpv: ["72212730", "72212731", "4873", "4876", "48761", "79714"], titulo: /\b(ciber\w*|cyber\w*|seguridad (informatica|de la informacion)|ens\b|soc\b|siem|pentest\w*)\b/i },
  cloud: { cpv: ["7231", "72315", "72317", "72318", "72415", "72416", "72512"], titulo: /\b(cloud|nube|saas|iaas|paas|hosting|alojamiento|centro de (proceso de )?datos)\b/i },
  consultoria: { cpv: ["794", "732", "7222"], titulo: /\b(consultor\w*|asesor\w*|asistencia t[eé]cnica|oficina de proyectos|pmo)\b/i },
};
// CPV principales que nunca son de un sector tecnológico (limpieza, vigilancia, catering, cultura y eventos, obras salvo cableado)
const CPV_AJENOS = ["909", "7971", "555", "92", "7995", "4521", "4523", "4526", "4545"];
// Palabras genéricas de los anuncios que no deben bastar para que un contrato coincida
const GENERICAS = new Set(["servicio", "servicios", "suministro", "suministros", "contrato", "contratacion", "lote", "lotes", "para", "del", "los", "las",
  "con", "por", "una", "uno", "acuerdo", "marco", "expediente", "procedimiento", "servizi", "servizio", "fornitura", "servicos", "servico", "fornecimento", "services", "service", "supply"]);

const cpvsDe = (t) => (Array.isArray(t.cpv) ? t.cpv : t.cpv ? [t.cpv] : []).map((c) => String(c).replace(/\D/g, "")).filter(Boolean);
const empieza = (c, lista) => lista.some((p) => c.startsWith(p));
const esFecha = (s) => /^\d{4}-\d{2}-\d{2}$/.test(String(s || ""));

function enSector(t, s) {
  const cpvs = cpvsDe(t);
  if (cpvs[0] && empieza(cpvs[0], CPV_AJENOS)) return false;
  const porCpv = cpvs.some((c) => empieza(c, s.cpv) && !(s.excl && empieza(c, s.excl) && !(s.incl && empieza(c, s.incl))));
  return porCpv || s.titulo.test(norm(t.title));
}

// Puntuación de licitaciones: una palabra en el título vale el doble que en el objeto; las palabras genéricas no cuentan.
function puntuaLic(t, texto, todo) {
  const ws = norm(texto).split(/[^a-z0-9+]+/).filter((w) => w.length > 1 && !GENERICAS.has(w));
  if (!ws.length) return 1;
  const tit = norm(t.title), obj = norm([t.summary, t.nature].join(" ")), otros = todo ? norm([t.buyer, t.ref].join(" ")) : "";
  const re = (w) => new RegExp(`(^|[^a-z0-9])${w.replace(/[+]/g, "\\+")}${w.length <= 3 ? "($|[^a-z0-9])" : ""}`); // palabras cortas (TI, IA): palabra entera
  let p = 0;
  for (const w of ws) { const r = re(w); p += r.test(tit) ? 2 : r.test(obj) || (otros && r.test(otros)) ? 1 : 0; }
  return p / (2 * ws.length);
}

async function buscarLicitaciones(a) {
  let amb = String(a.ambito || "ESP").toUpperCase();
  if (amb === "ES") amb = "ESP"; if (amb === "IT") amb = "ITA"; if (amb === "PT") amb = "PRT"; if (amb === "UE") amb = "EU";
  if (amb !== "EU" && !PAISES_TED.includes(amb)) return `Ámbito no disponible. Usa EU o uno de: ${PAISES_TED.join(", ")}.`;
  for (const k of ["publicadas_desde", "publicadas_hasta"]) if (a[k] && !esFecha(a[k])) return `La fecha de ${k} debe tener el formato AAAA-MM-DD (recibido: ${a[k]}).`;
  if (a.publicadas_desde && a.publicadas_hasta && a.publicadas_desde > a.publicadas_hasta) return "publicadas_desde no puede ser posterior a publicadas_hasta.";
  const sector = a.sector ? SECTORES[String(a.sector).toLowerCase()] : null;
  if (a.sector && !sector) return `Sector no disponible. Usa uno de: ${Object.keys(SECTORES).join(", ")}.`;
  const cpvF = (Array.isArray(a.cpv) ? a.cpv : a.cpv ? [a.cpv] : []).map((c) => String(c).replace(/\D/g, "")).filter(Boolean);

  const d = await datos(amb === "EU" ? FUENTES.lic_ue : FUENTES.lic(amb));
  const lista = Array.isArray(d) ? d : d.tenders || [];
  const h = hoy();
  const todo = a.campos_texto === "todo";
  const r = [];
  for (const t of lista) {
    if (t.status === "closed" || (t.deadline && t.deadline < h)) continue;
    if (a.importe_minimo && (t.value || 0) < a.importe_minimo) continue;
    if (a.publicadas_desde && (!t.published || t.published < a.publicadas_desde)) continue;
    if (a.publicadas_hasta && (!t.published || t.published > a.publicadas_hasta)) continue;
    if (cpvF.length && !cpvsDe(t).some((c) => empieza(c, cpvF))) continue;
    if (sector && !enSector(t, sector)) continue;
    const s = puntuaLic(t, a.texto, todo);
    if (a.texto && s < 0.5) continue;
    r.push([s, t]);
  }
  const orden = a.orden || (a.texto ? "relevancia" : "plazo_asc");
  const plazo = (t) => t.deadline || "9999-12-31";
  const cmp = {
    relevancia: (x, y) => y[0] - x[0] || plazo(x[1]).localeCompare(plazo(y[1])),
    plazo_asc: (x, y) => plazo(x[1]).localeCompare(plazo(y[1])),
    publicacion_desc: (x, y) => String(y[1].published || "").localeCompare(String(x[1].published || "")),
    importe_desc: (x, y) => (y[1].value || 0) - (x[1].value || 0),
  }[orden] || ((x, y) => y[0] - x[0]);
  r.sort(cmp);
  const total = r.length, items = r.slice(0, lim(a.limite)).map((e) => e[1]);

  const filtros = [sector && `sector ${a.sector}`, cpvF.length && `CPV ${cpvF.join(", ")}`, a.publicadas_desde && `publicadas desde ${a.publicadas_desde}`,
    a.publicadas_hasta && `hasta ${a.publicadas_hasta}`].filter(Boolean).join(" · ");
  if (!items.length) return `No he encontrado licitaciones abiertas con esos criterios${filtros ? ` (${filtros})` : ""}${a.texto ? `; texto buscado: «${a.texto}»` : ""}. Prueba con términos más amplios o sin alguno de los filtros.\n\n${PIE}`;
  const l = items.map((t, i) => {
    const c = cpvsDe(t)[0];
    return `${i + 1}. ${t.title}\n   Organismo: ${t.buyer || "—"}\n   Importe: ${t.value ? eur(t.value) : "no indicado"} · plazo: ${t.deadline || "—"} · publicada: ${t.published || "—"}${c ? ` · CPV ${c}` : ""}`;
  });
  return `Licitaciones abiertas · ${amb === "EU" ? "instituciones de la UE" : amb}${filtros ? ` · ${filtros}` : ""} (${items.length} de ${total}, orden: ${orden.replace("_", " ")}):\n\n${l.join("\n\n")}\n\n` +
    `Pliegos analizados, fichas de licitación y alertas: servicio de suscripción en https://tenders.ullswaterinvestments.com/\n${PIE}`;
}

const EJECUTA = {
  buscar_convocatorias_ue: buscarUE, resumen_convocatoria_ue: resumenUE, buscar_ayudas_nacionales: buscarAyudas,
  resumen_ayuda_nacional: resumenAyuda, buscar_licitaciones: buscarLicitaciones,
};

// ---------- límite gratuito: 30 consultas al día por usuario (IP, guardada solo como hash diario) ----------
async function cuota(env, req) {
  const max = parseInt(env.LIMITE_DIARIO || "30", 10);
  if (!env.DB) return { ok: true, usadas: 0, max };
  const ip = req.headers.get("CF-Connecting-IP") || "0";
  const dia = hoy();
  const buf = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(`${env.SAL || "ullswater-mcp"}|${dia}|${ip}`));
  const quien = [...new Uint8Array(buf)].slice(0, 16).map((b) => b.toString(16).padStart(2, "0")).join("");
  await env.DB.prepare("CREATE TABLE IF NOT EXISTS mcp_uso (dia TEXT, quien TEXT, n INTEGER, PRIMARY KEY (dia, quien))").run();
  const r = await env.DB.prepare("INSERT INTO mcp_uso (dia, quien, n) VALUES (?1, ?2, 1) ON CONFLICT(dia, quien) DO UPDATE SET n = n + 1 RETURNING n")
    .bind(dia, quien).first();
  return { ok: (r?.n || 1) <= max, usadas: r?.n || 1, max };
}

// ---------- JSON-RPC / MCP ----------
const rpc = (id, result) => ({ jsonrpc: "2.0", id, result });
const rpcErr = (id, code, message) => ({ jsonrpc: "2.0", id, error: { code, message } });

async function maneja(m, env, req, ctx) {
  const { id, method, params = {} } = m;
  const esNotificacion = id === undefined || id === null;
  switch (method) {
    case "initialize": {
      const v = PROTOCOLOS.includes(params.protocolVersion) ? params.protocolVersion : PROTOCOLOS[1];
      return rpc(id, {
        protocolVersion: v,
        capabilities: { tools: { listChanged: false } },
        serverInfo: { name: NOMBRE, title: TITULO, version: VERSION, websiteUrl: "https://www.ullswaterinvestments.com/" },
        instructions: "Convocatorias de financiación de la UE, ayudas públicas de España, Italia y Portugal y licitaciones públicas, mantenidas a diario por Ullswater Investments. Cita siempre el enlace de la ficha de Ullswater que devuelve cada herramienta. Uso gratuito: 30 consultas al día por usuario.",
      });
    }
    case "ping": return rpc(id, {});
    case "tools/list": return rpc(id, { tools: HERRAMIENTAS });
    case "tools/call": {
      const fn = EJECUTA[params.name];
      if (!fn) return rpcErr(id, -32602, `Herramienta desconocida: ${params.name}`);
      const q = await cuota(env, req);
      if (!q.ok) return rpc(id, { isError: true, content: [{ type: "text", text: `Has llegado al límite gratuito de ${q.max} consultas de hoy. Vuelve mañana o consulta directamente https://calls.ullswaterinvestments.com/ y https://tenders.ullswaterinvestments.com/. Para uso ilimitado, fichas completas y alertas: https://www.ullswaterinvestments.com/contact/` }] });
      try {
        const text = await fn(params.arguments || {});
        return rpc(id, { content: [{ type: "text", text }], isError: false });
      } catch (e) {
        return rpc(id, { isError: true, content: [{ type: "text", text: `No se pudo completar la consulta: ${e.message}` }] });
      }
    }
    default:
      if (esNotificacion) return null;
      return rpcErr(id, -32601, `Método no disponible: ${method}`);
  }
}

const CORS = {
  "Access-Control-Allow-Origin": "*",
  "Access-Control-Allow-Methods": "GET, POST, OPTIONS, DELETE",
  "Access-Control-Allow-Headers": "Content-Type, Accept, Mcp-Session-Id, Mcp-Protocol-Version, Authorization",
  "Access-Control-Expose-Headers": "Mcp-Session-Id",
};
const json = (o, s = 200) => new Response(JSON.stringify(o), { status: s, headers: { "Content-Type": "application/json", ...CORS } });

const PORTADA = `<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>${TITULO} · conector MCP</title><meta name="description" content="Conector MCP para usar las convocatorias europeas, ayudas de España, Italia y Portugal y licitaciones públicas de Ullswater desde ChatGPT, Claude, Gemini y Perplexity.">
<style>body{font-family:Inter,system-ui,sans-serif;max-width:760px;margin:40px auto;padding:0 20px;color:#16233f;line-height:1.55}h1{color:#233567}code{background:#f1f3f8;padding:2px 6px;border-radius:4px}.u{font-size:1.1em;background:#233567;color:#fff;padding:10px 14px;border-radius:6px;display:inline-block}h2{margin-top:28px;color:#233567}</style></head><body>
<h1>${TITULO}</h1><p>Conector MCP gratuito (30 consultas al día) de <a href="https://www.ullswaterinvestments.com/">Ullswater Investments</a>: convocatorias de la UE, ayudas de España, Italia y Portugal y licitaciones públicas, actualizadas a diario.</p>
<p>URL del servidor:</p><p class="u">https://mcp-funding-tenders.ullswaterinvestments.com/mcp</p>
<h2>Cómo añadirlo</h2><ul>
<li><b>Claude</b>: Ajustes → Conectores → Añadir conector personalizado → pega la URL.</li>
<li><b>ChatGPT</b>: Ajustes → Apps y conectores → Crear (modo desarrollador) → pega la URL, sin autenticación.</li>
<li><b>Gemini</b>: gemini.google.com → Apps conectadas → Añadir app personalizada → pega la URL.</li>
<li><b>Perplexity</b>: Ajustes → Conectores → + Conector personalizado → Remoto → pega la URL.</li></ul>
<h2>Herramientas</h2><ul>${HERRAMIENTAS.map((h) => `<li><code>${h.name}</code>: ${h.description}</li>`).join("")}</ul>
<p>Solo lectura. No pedimos datos personales; para aplicar el límite diario usamos un identificador cifrado que cambia cada día. <a href="https://www.ullswaterinvestments.com/privacy/">Privacidad</a>.</p></body></html>`;

export default {
  async fetch(req, env, ctx) {
    const url = new URL(req.url);
    if (req.method === "OPTIONS") return new Response(null, { status: 204, headers: CORS });
    if (url.pathname === "/" && req.method === "GET") return new Response(PORTADA, { headers: { "Content-Type": "text/html; charset=utf-8" } });
    if (url.pathname === "/salud") return json({ ok: true, nombre: NOMBRE, version: VERSION, d1: !!env.DB });
    if (url.pathname === "/mcp") {
      if (req.method === "GET") return new Response("Este servidor no abre canal SSE: usa POST.", { status: 405, headers: { Allow: "POST", ...CORS } });
      if (req.method === "DELETE") return new Response(null, { status: 204, headers: CORS });
      if (req.method !== "POST") return new Response("Method Not Allowed", { status: 405, headers: CORS });
      let body;
      try { body = await req.json(); } catch { return json(rpcErr(null, -32700, "JSON no válido"), 400); }
      const lote = Array.isArray(body) ? body : [body];
      const res = (await Promise.all(lote.map((m) => maneja(m, env, req, ctx)))).filter(Boolean);
      if (!res.length) return new Response(null, { status: 202, headers: CORS });
      return json(Array.isArray(body) ? res : res[0]);
    }
    return new Response("Not found", { status: 404, headers: CORS });
  },
  async scheduled(evento, env) {
    if (!env.DB) return;
    await env.DB.prepare("CREATE TABLE IF NOT EXISTS mcp_uso (dia TEXT, quien TEXT, n INTEGER, PRIMARY KEY (dia, quien))").run();
    await env.DB.prepare("DELETE FROM mcp_uso WHERE dia < date('now', '-7 days')").run();
  },
};
