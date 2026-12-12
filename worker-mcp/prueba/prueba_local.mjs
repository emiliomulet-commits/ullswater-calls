// Prueba local del Worker MCP con los datos públicos en vivo: protocolo, las 5 herramientas y el límite diario.
// node worker-mcp/prueba/prueba_local.mjs
import worker from "../ullswater-mcp.js";

const usos = new Map();
const DB = {
  prepare(sql) {
    return {
      bind(...a) { this.a = a; return this; },
      async run() { return {}; },
      async first() {
        const k = this.a.join("|");
        usos.set(k, (usos.get(k) || 0) + 1);
        return { n: usos.get(k) };
      },
    };
  },
};
const env = { DB, LIMITE_DIARIO: "30" };
let id = 0, fallos = 0;
const ok = (c, m) => { console.log(`${c ? "✔" : "✘"} ${m}`); if (!c) fallos++; };

async function llamar(method, params, ip = "1.1.1.1") {
  const req = new Request("https://mcp-funding-tenders.ullswaterinvestments.com/mcp", {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json, text/event-stream", "CF-Connecting-IP": ip },
    body: JSON.stringify({ jsonrpc: "2.0", id: ++id, method, params }),
  });
  const r = await worker.fetch(req, env, {});
  return r.json();
}
const herr = async (name, args, ip) => (await llamar("tools/call", { name, arguments: args }, ip)).result;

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
ok(tope.isError && /límite gratuito/.test(tope.content[0].text), "límite de 30 consultas al día");

console.log("\nEjemplo de respuesta:\n" + lic.content[0].text.split("\n").slice(0, 9).join("\n"));
if (fallos) { console.error(`\n${fallos} comprobación(es) fallida(s)`); process.exit(1); }
console.log("\nTodas las comprobaciones han pasado.");
