// Prueba local del Worker MCP con los datos públicos en vivo: protocolo, las 5 herramientas y el límite diario.
// node worker-mcp/prueba/prueba_local.mjs
import worker from "../ullswater-mcp.js";

// D1 simulada: contadores de mcp_uso y tabla mcp_claves
const usos = new Map(), claves = new Map();
const DB = {
  prepare(sql) {
    return {
      bind(...a) { this.a = a; return this; },
      async run() {
        if (/INSERT INTO mcp_claves/.test(sql)) { const [hash, prefijo, email, empresa, creada, ilimitada] = this.a; claves.set(hash, { hash, prefijo, email, empresa, creada, revocada: 0, ilimitada }); return { meta: { changes: 1 } }; }
        if (/UPDATE mcp_claves/.test(sql)) { let n = 0; for (const k of claves.values()) if ((/hash/.test(sql) && k.hash === this.a[0]) || (/prefijo/.test(sql) && k.prefijo === this.a[0])) { k.revocada = 1; n++; } return { meta: { changes: n } }; }
        return {};
      },
      async first() {
        if (/FROM mcp_claves/.test(sql)) return claves.get(this.a[0]) || null;
        const k = this.a.join("|");
        usos.set(k, (usos.get(k) || 0) + 1);
        return { n: usos.get(k) };
      },
      async all() { return { results: [...claves.values()] }; },
    };
  },
};
const env = { DB, LIMITE_IP: "30", LIMITE_CLAVE: "5", ADMIN_TOKEN: "token-de-prueba-largo" };
let id = 0, fallos = 0;
const ok = (c, m) => { console.log(`${c ? "✔" : "✘"} ${m}`); if (!c) fallos++; };

async function llamar(method, params, ip = "1.1.1.1", clave = null) {
  const req = new Request("https://mcp-funding-tenders.ullswaterinvestments.com/mcp" + (clave ? `?key=${clave}` : ""), {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream", "CF-Connecting-IP": ip },
    body: JSON.stringify({ jsonrpc: "2.0", id: ++id, method, params }),
  });
  const r = await worker.fetch(req, env, {});
  return r.json();
}
const herr = async (name, args, ip, clave) => (await llamar("tools/call", { name, arguments: args }, ip, clave)).result;

const ini = await llamar("initialize", { protocolVersion: "2025-06-18", capabilities: {}, clientInfo: { name: "prueba", version: "1" } });
ok(ini.result?.protocolVersion === "2025-06-18" && ini.result?.capabilities?.tools, "initialize");
const notif = await worker.fetch(new Request("https://x/mcp", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ jsonrpc: "2.0", method: "notifications/initialized" }) }), env, {});
ok(notif.status === 202, "notifications/initialized → 202");
const lista = await llamar("tools/list", {});
ok(lista.result?.tools?.length === 5 && lista.result.tools.every((t) => t.annotations?.readOnlyHint), "tools/list: 5 herramientas de solo lectura");

const ue = await herr("buscar_convocatorias_ue", { texto: "artificial intelligence", estado: "open", limite: 3 });
ok(!ue.isError && /Convocatorias europeas/.test(ue.content[0].text), "buscar_convocatorias_ue");
const idUE = ue.content[0].text.match(/id: (\S+)/)?.[1];
const rUE = await herr("resumen_convocatoria_ue", { id: idUE });
ok(!rUE.isError && /Ficha de Ullswater: https:\/\/calls\./.test(rUE.content[0].text), "resumen_convocatoria_ue");

for (const [pais, texto] of [["ES", "digitalizacion"], ["IT", "investimenti"], ["PT", "inovacao"]]) {
  const a = await herr("buscar_ayudas_nacionales", { pais, texto, limite: 2 });
  ok(!a.isError && /Ayudas en|No he encontrado/.test(a.content[0].text), `buscar_ayudas_nacionales ${pais}`);
}
const es = await herr("buscar_ayudas_nacionales", { pais: "ES", limite: 1 });
const idES = es.content[0].text.match(/id: (\S+)/)?.[1];
const rES = await herr("resumen_ayuda_nacional", { pais: "ES", id: idES });
ok(!rES.isError && /Ficha de Ullswater/.test(rES.content[0].text), "resumen_ayuda_nacional ES");

const lic = await herr("buscar_licitaciones", { texto: "software", ambito: "ESP", limite: 3 });
ok(!lic.isError && /Organismo:/.test(lic.content[0].text) && !/Resumen/.test(lic.content[0].text), "buscar_licitaciones ESP (sin resumen)");
const licEU = await herr("buscar_licitaciones", { ambito: "EU", limite: 2 });
ok(!licEU.isError, "buscar_licitaciones EU");

// v1.1: fecha de publicación, sector/CPV y orden
const mes = new Date().toISOString().slice(0, 8) + "01";
const pub = await herr("buscar_licitaciones", { ambito: "ESP", sector: "ti", publicadas_desde: mes, orden: "publicacion_desc", limite: 20 });
const fechas = [...pub.content[0].text.matchAll(/publicada: (\d{4}-\d{2}-\d{2})/g)].map((m) => m[1]);
ok(!pub.isError && (fechas.length === 0 || (fechas.every((f) => f >= mes) && fechas.join() === [...fechas].sort().reverse().join())), `publicadas_desde ${mes} + orden publicacion_desc`);
const ti = await herr("buscar_licitaciones", { texto: "software servicios TI", ambito: "ESP", sector: "ti", limite: 20 });
ok(!ti.isError && !/limpieza|vigilancia|catering/i.test(ti.content[0].text), "sector=ti sin limpieza, vigilancia ni catering");
const cpv = await herr("buscar_licitaciones", { ambito: "ESP", cpv: ["72"], limite: 10 });
const cpvs = [...cpv.content[0].text.matchAll(/CPV (\d+)/g)].map((m) => m[1]);
ok(!cpv.isError && cpvs.length > 0, "filtro cpv=72 devuelve resultados");
const mal = await herr("buscar_licitaciones", { ambito: "ESP", publicadas_desde: "12/2026" });
ok(/AAAA-MM-DD/.test(mal.content[0].text), "fecha mal formada → mensaje claro");

// límite: otra IP hace 30 consultas y la 31.ª se rechaza
for (let i = 0; i < 30; i++) await herr("buscar_licitaciones", { ambito: "PRT", limite: 1 }, "9.9.9.9");
const tope = await herr("buscar_licitaciones", { ambito: "PRT", limite: 1 }, "9.9.9.9");
ok(tope.isError && /límite gratuito/.test(tope.content[0].text) && /key=/.test(tope.content[0].text), "límite por IP (sin clave) → mensaje con la clave gratuita");

// v1.2: búsqueda flexible de ayudas
const idx = await herr("buscar_ayudas_nacionales", { pais: "ES", texto: "I+D pymes tecnológicas", limite: 20 });
const nIdx = [...idx.content[0].text.matchAll(/^\d+\. /gm)].length;
ok(!idx.isError && nIdx >= 5, `ayudas «I+D pymes tecnológicas» con modo cualquiera: ${nIdx} resultados (≥ 5)`);
const tod = await herr("buscar_ayudas_nacionales", { pais: "ES", texto: "I+D pymes tecnológicas", modo_texto: "todas", limite: 20 });
ok(!tod.isError && [...tod.content[0].text.matchAll(/^\d+\. /gm)].length <= nIdx, "modo_texto=todas es más estricto");
const vac = await herr("buscar_ayudas_nacionales", { pais: "ES", texto: "xyzzy" });
ok(/Términos buscados: xyzzy/.test(vac.content[0].text), "resultado vacío indica los términos buscados");

// v1.2: claves
const adm = (ruta, body, tok = env.ADMIN_TOKEN, method = "POST") => worker.fetch(new Request(`https://x${ruta}`, { method, headers: { Authorization: `Bearer ${tok}`, "Content-Type": "application/json" }, body: method === "POST" ? JSON.stringify(body) : undefined }), env, {});
ok((await adm("/admin/claves", { email: "a@b.com" }, "malo")).status === 401, "admin sin token válido → 401");
const nueva = await (await adm("/admin/claves", { email: "prueba@ullswater.com", empresa: "Prueba" })).json();
ok(/^ull_[0-9a-f]{40}$/.test(nueva.clave || ""), "admin crea una clave");
const lista2 = await (await adm("/admin/claves", null, env.ADMIN_TOKEN, "GET")).json();
ok(lista2.claves?.length === 1 && !JSON.stringify(lista2).includes(nueva.clave), "admin lista claves sin mostrarlas");
// dos usuarios en la misma IP (ya agotada sin clave): con clave siguen pudiendo consultar
const c1 = await herr("buscar_licitaciones", { ambito: "PRT", limite: 1 }, "9.9.9.9", nueva.clave);
ok(!c1.isError, "con clave se puede consultar aunque la IP haya agotado su límite");
for (let i = 0; i < 4; i++) await herr("buscar_licitaciones", { ambito: "PRT", limite: 1 }, "9.9.9.9", nueva.clave);
const c6 = await herr("buscar_licitaciones", { ambito: "PRT", limite: 1 }, "9.9.9.9", nueva.clave);
ok(c6.isError && /con tu clave/.test(c6.content[0].text), "límite por clave (5 en la prueba)");
const malo = await herr("buscar_licitaciones", { ambito: "PRT", limite: 1 }, "8.8.8.8", "ull_inventada");
ok(malo.isError && /no es válida/.test(malo.content[0].text), "clave inventada → no válida");
await adm("/admin/claves/revocar", { prefijo: nueva.clave.slice(0, 10) });
const rev = await herr("buscar_licitaciones", { ambito: "PRT", limite: 1 }, "7.7.7.7", nueva.clave);
ok(rev.isError && /ya no está activa/.test(rev.content[0].text), "clave revocada deja de funcionar al momento");

// v1.2.1: los plazos se comprueban en cada consulta, aunque los datos no se hayan actualizado
const real = globalThis.fetch, dia = (n) => new Date(Date.now() + n * 864e5).toISOString().slice(0, 10);
const conv = (id, x) => ({ id, title: `Prueba ${id}`, programme: "TEST", programmeName: "Programa TEST", status: "open", summary: "", ...x });
globalThis.fetch = async () => new Response(JSON.stringify({ calls: [conv("VENCIDA", { deadline: dia(-2) }), conv("VIVA", { deadline: dia(5) }), conv("SINPLAZO", { deadline: null }),
  conv("CORTES", { deadline: dia(-2), deadlines: [dia(-2), dia(30)] }), conv("CORTESFIN", { deadline: dia(-9), deadlines: [dia(-9), dia(-2)] })] }));
const ven = (await herr("buscar_convocatorias_ue", { programa: "TEST" }, "5.5.5.5")).content[0].text;
ok(!/id: (VENCIDA|CORTESFIN) /.test(ven) && /id: VIVA /.test(ven) && /id: SINPLAZO /.test(ven) && /\(3 de 3\)/.test(ven), "las convocatorias con plazo vencido no salen en la búsqueda");
ok(new RegExp(`id: CORTES [^]*cierre ${dia(30)}`).test(ven), "con varios cortes se muestra el siguiente");
ok(/Estado: cerrada/.test((await herr("resumen_convocatoria_ue", { id: "VENCIDA" }, "5.5.5.5")).content[0].text), "el resumen de una vencida dice cerrada");
globalThis.fetch = real;

console.log("\nEjemplo de respuesta:\n" + lic.content[0].text.split("\n").slice(0, 9).join("\n"));
if (fallos) { console.error(`\n${fallos} comprobación(es) fallida(s)`); process.exit(1); }
console.log("\nTodas las comprobaciones han pasado.");
