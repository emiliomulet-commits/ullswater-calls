// Prueba del chat con la base de licitaciones de España (sin desplegar nada): node tools/kb_es/prueba_chat.mjs <kb_es.sqlite> <salida_dir>
// Hace al agente del chat (worker/ullswater-ai.js, runAgent) las preguntas de preguntas.json en páginas en español y algunas
// en inglés (comprobación: en inglés no debe usar la base). Necesita ANTHROPIC_API_KEY. Escribe resultados.json e informe.md.
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { d1, loadWorker } from "./kb_local.mjs";
const [, , kbPath, out = "salida"] = process.argv;
mkdirSync(out, { recursive: true });
const w = await loadWorker();
const env = { ANTHROPIC_API_KEY: process.env.ANTHROPIC_API_KEY, KB: d1(kbPath), CLAUDE_MODEL: process.env.CLAUDE_MODEL || undefined };
const Q = JSON.parse(readFileSync(process.env.KB_PREGUNTAS || new URL("./preguntas.json", import.meta.url), "utf8"));
const res = [];
for (const x of Q) {
  const page = { lang: x.lang || "es", host: x.host || "www.ullswaterinvestments.com", path: x.path || "/es/", title: "" };
  const t0 = Date.now(), status = [];
  let r;
  try { r = await w.runAgent(env, { q: x.q, page }, e => { if (e.type === "status") status.push(e.text); }); }
  catch (e) { r = { answer: "ERROR: " + (e.message || e), tools: [] }; }
  const kb = (r.tools || []).filter(t => w.KB_TOOLS.some(k => k.name === t));
  const u = r.usage || {}, cost = ((u.input_tokens || 0) * 3 + (u.cache_read_input_tokens || 0) * 0.3 + (u.output_tokens || 0) * 15) / 1e6;
  res.push({ ...x, page, answer: r.answer, tools: r.tools, kb_tools: kb, status, seconds: (Date.now() - t0) / 1000, usage: u, cost_usd: +cost.toFixed(4) });
  console.log(`[${page.lang}] ${x.q}\n  tools: ${(r.tools || []).join(", ")}  ${((Date.now() - t0) / 1000).toFixed(1)} s  ${cost.toFixed(4)} $`);
}
writeFileSync(`${out}/resultados.json`, JSON.stringify(res, null, 1));
const md = res.map((r, i) => `## ${i + 1}. ${r.q}\n\n*Página ${r.page.lang} ${r.page.host}${r.page.path} · herramientas: ${(r.tools || []).join(", ") || "ninguna"} · ${r.seconds.toFixed(1)} s · ${r.cost_usd} $*` +
  (r.lang === "en" && r.kb_tools.length ? "\n\n**FALLO: en inglés ha usado la base española**" : "") + `\n\n${r.answer}\n`).join("\n---\n\n");
writeFileSync(`${out}/informe.md`, `# Prueba del chat con la base de licitaciones\n\n${md}`);
