// Recomendador por perfil y conexión con el asesor virtual (el chat de la red Ullswater, servido por api.ullswaterinvestments.com)
const PERFIL0 = { tipo: '', pais: 'ES', tema: '', trl: '', importe: '', inicio: '0', texto: '' };
const TIPO = { pyme: 'Pyme o empresa emergente', gran: 'Empresa mediana o grande', centro: 'Universidad o centro de investigación', publica: 'Administración o entidad pública', ong: 'ONG, asociación o entidad cultural', persona: 'Persona: estudiante, investigador o profesional' };
const PAIS = { ES: 'España', UE: 'Otro país de la UE', AS: 'Fuera de la UE' }, INICIO = { 0: 'Ya mismo', 14: 'En dos semanas', 30: 'En un mes' };
const REG = { pyme: /pyme|startup|emergente|micro|empresas?\b/, gran: /gran(des)? empresa|medianas|cualquier (entidad|empresa|tamano|organizacion)|entidad(es)? (juridica|legal)|empresas de cualquier|grandes/, centro: /universidad|centros? (de investig|tecnolog)|organismos? de investig/, publica: /public[ao]s?\b|municip|ayuntam|administraci/, ong: /\bong\b|asociaci|sin animo|sin fines|fundaci|sociedad civil|entidad(es)? cultural|organizaciones culturales/, persona: /persona|estudiant|alumn|titulad|investigador|artista|profesional|ciudadan|nacionales|espanoles/ };
const ORG = /pyme|empresa|universidad|centro|entidad|organizaci|asociaci|fundaci|\bong\b|consorcio|autoridad|municip|ayuntam/;
let perfil = { ...PERFIL0, ...mem.get('perfil', {}) };
const perfilLleno = () => !!(perfil.tipo || perfil.tema.trim() || perfil.texto.trim());
const ayudaMax = f => { const b = f.dinero.b, x = b.find(y => /ayuda|beca|m[áa]ximo|tope/i.test(y[0]) && !/gasto|m[íi]nim|coste/i.test(y[0])); return f.dinero.ref || (x || b[0])[1]; };
const raices = t => [...new Set(plano(t).split(/[^a-z0-9]+/).filter(x => x.length > 3 || /^(ia|iot|5g|6g|xr)$/.test(x)).map(x => x.length > 5 ? x.replace(/(ciones|cion|es|as|os|s|a|o)$/, '') : x))].filter(x => !/^(para|sobre|proyect|empres|desarroll|sistem|nuev|soluci|nuestr|quere|necesit)/.test(x));
// Encaje orientativo: primero lo que descarta y después puntos sobre los criterios que el perfil permite medir
function encaje(f) {
  const si = plano(f.quien.si.join('. ')), no = plano(f.quien.no.join('. ')), q = dias(HOY, D(f.cierra)), m = [], fuera = []; let p = 0, mx = 0, duda = false;
  const pon = (n, de, ok, t) => { p += n; mx += de; m.push([ok, t]); };
  if (q < 0) fuera.push('El plazo ha terminado');
  if (f.inv) fuera.push('Solo continúan equipos ya seleccionados');
  if (f.noe && perfil.pais === 'ES') fuera.push('No paga a entidades españolas');
  if (perfil.tipo) {
    const r = REG[perfil.tipo], persona = perfil.tipo === 'persona', dentro = r.test(si) || (perfil.tipo === 'pyme' && f.grupo === 'A'), soloP = f.grupo === 'D' && !ORG.test(si);
    if (persona ? !REG.persona.test(si) && f.grupo !== 'D' : soloP) fuera.push(persona ? 'Pide una entidad, no una persona' : 'Es para personas, no para entidades');
    else if (persona && /personas? fisicas?/.test(no)) fuera.push('Excluye a las personas físicas');
    else if (dentro) pon(30, 30, 1, `Menciona entre los admitidos a su tipo de solicitante`);
    else duda = true, pon(8, 30, 0, 'La ficha no menciona su tipo de solicitante: compruebe la elegibilidad');
  }
  if (perfil.pais !== 'ES') m.push([0, 'Compruebe que su país puede recibir la ayuda']);
  const k = raices(perfil.tema);
  if (k.length) { const h = k.filter(x => f.busca.includes(x)), clave = plano([f.nombre, f.corto, f.tesis, f.para, JSON.stringify(f.fin.x)].join(' ')), c = k.filter(x => clave.includes(x)); pon(15 * h.length / k.length + 20 * c.length / k.length, 35, c.length ? 1 : 0, c.length ? `Coincide con su tema en ${c.length} de ${k.length} ${k.length === 1 ? 'palabra' : 'palabras'}` : h.length ? 'Su tema solo aparece de pasada' : 'Su tema no aparece en la ficha'); }
  const z = +perfil.importe, a = ayudaMax(f); if (z > 0) pon(a >= z ? 15 : a >= z / 2 ? 8 : 0, 15, a >= z ? 1 : 0, a >= z ? `Llega a ${eur(a)}, suficiente para lo que necesita` : `Llega a ${eur(a)}, menos de lo que necesita`);
  const t = +perfil.trl, tr = f.retos.trl; if (t && tr) { const ok = t >= tr[0][0] && t <= Math.max(tr[0][1], tr[1]?.[0] || 0); pon(ok ? 12 : 0, 12, ok ? 1 : 0, ok ? `Su TRL ${t} encaja con la entrada exigida` : `Pide entrar en TRL ${[...new Set(tr[0])].join(' a ')} y usted está en ${t}`); } else if (t) m.push([0, 'La ficha no recoge un TRL de entrada']);
  const u = q - +perfil.inicio; if (q >= 0) pon(u >= 30 ? 15 : u >= 14 ? 9 : u >= 7 ? 3 : 0, 15, u >= 14 ? 1 : 0, u < 0 ? 'Cuando usted empiece ya habrá cerrado' : u >= 30 ? `Tendría ${u} días para prepararla` : `Solo tendría ${u} días para prepararla`);
  pon(total(f) / 25 * 15, 15, total(f) >= 17 ? 1 : 0, `Valoración de Ullswater: ${total(f)} de 25`);
  return { f, n: Math.round(p / mx * 100), m, fuera, duda };
}
const recomienda = F => F.map(encaje).sort((a, b) => a.duda - b.duda || b.n - a.n || total(b.f) - total(a.f) || a.f.cierra.localeCompare(b.f.cierra));
const campo = (id, l, h) => `<label class="cam" for="pf-${id}"><span>${l}</span>${h}</label>`, lista = (id, o, v) => `<select id="pf-${id}" data-pf="${id}">${o.map(([a, b]) => `<option value="${a}" ${String(a) === String(v) ? 'selected' : ''}>${b}</option>`).join('')}</select>`;
let verTodas = false;
function resultados(F) {
  if (!perfilLleno()) return '<div class="vac"><b>Indique al menos quién solicita o en qué trabaja.</b><br>Las recomendaciones aparecen aquí según escribe.</div>';
  const r = recomienda(F), ok = r.filter(x => !x.fuera.length), no = {}; r.forEach(x => { if (x.fuera.length) no[x.fuera[0]] = (no[x.fuera[0]] || 0) + 1; });
  return `<div class="st"><h2>${ok.length ? `Empiece por ${e(ok[0].f.acr)}` : 'Ninguna convocatoria encaja con este perfil'}</h2>${ok.length ? `<p>${ok.filter(x => !x.duda).length} de ${F.length} convocatorias parecen accesibles para usted${ok.some(x => x.duda) ? `, y en otras ${ok.filter(x => x.duda).length} hay que comprobar si admiten a su tipo de solicitante` : ''}. El orden es orientativo: confirme siempre los requisitos en la guía oficial.</p>` : ''}<div class="fr"><button class="btn" data-asesor="recomienda">Pedir una recomendación razonada al asesor</button></div></div>
  <div class="rec">${ok.slice(0, verTodas ? 94 : 6).map(({ f, n, m }) => `<div class="card st"><div class="fr" style="justify-content:space-between;flex-wrap:nowrap">${gp(f.grupo)}<h3 style="flex:1"><a href="#ficha-${f.slug}">${e(f.acr)}</a></h3><span class="big s">${n}<small>/100</small></span></div><div class="bar"><i style="width:${n}%"></i></div><p class="cx">${e(f.tesis)}</p><ul class="mot">${m.map(([o, t]) => `<li class="${o ? 'si' : 'av'}">${e(t)}</li>`).join('')}</ul><div class="fr"><button class="btn b2" data-asesor="analisis" data-s="${f.slug}">Análisis a medida</button><button class="btn b2" data-doc="word" data-s="${f.slug}">Ficha en Word</button></div></div>`).join('')}</div>
  ${ok.length > 6 && !verTodas ? `<div><button class="btn b2" id="vertodas">Ver las ${ok.length}</button></div>` : ''}${Object.keys(no).length ? `<div class="st"><h2>Por qué se descartan las demás</h2>${tabla(['Motivo', 'Convocatorias'], Object.entries(no).sort((a, b) => b[1] - a[1]).map(([a, b]) => [a, String(b)]))}</div>` : ''}`;
}
function recomendador(F) {
  const p = perfil;
  return `<div class="w sec"><div class="st"><h1>Qué convocatorias encajan con usted</h1><p>Describa a quien va a solicitar la ayuda. El panel ordena las 94 fichas y explica el motivo de cada posición; el asesor virtual usa el mismo perfil en sus respuestas.</p></div>
  <div class="fig"><form id="pf" class="pf">${campo('tipo', 'Quién solicita', lista('tipo', [['', 'Elija una opción'], ...Object.entries(TIPO)], p.tipo))}${campo('pais', 'Dónde está', lista('pais', Object.entries(PAIS), p.pais))}${campo('tema', 'Sector y tecnología', `<input id="pf-tema" data-pf="tema" maxlength="120" value="${esc(p.tema)}" placeholder="Robótica, agricultura, salud…">`)}${campo('importe', 'Ayuda que necesita, en euros', `<input id="pf-importe" data-pf="importe" type="number" min="0" step="5000" inputmode="numeric" value="${esc(p.importe)}" placeholder="100000">`)}${campo('trl', 'Madurez de su solución', lista('trl', [['', 'No aplica o no lo sé'], ...Array.from({ length: 9 }, (_, i) => [i + 1, 'TRL ' + (i + 1)])], p.trl))}${campo('inicio', 'Cuándo puede empezar', lista('inicio', Object.entries(INICIO), p.inicio))}
  <label class="cam an" for="pf-texto"><span>Su proyecto, en dos o tres frases (solo lo usa el asesor)</span><textarea id="pf-texto" data-pf="texto" maxlength="500" rows="3" placeholder="Qué hace su organización, qué quiere desarrollar y con qué experiencia cuenta">${esc(p.texto)}</textarea></label></form>
  <div class="fr" style="justify-content:space-between"><p class="cx" style="flex:1 1 280px">El perfil se guarda en este navegador y solo se envía al asesor cuando usted le pregunta. No incluya datos personales ni confidenciales.</p><button class="btn b2" id="pf0">Borrar el perfil</button></div></div><div id="rec" class="st">${resultados(F)}</div></div>`;
}
const textoPerfil = () => perfilLleno() ? [perfil.tipo && 'Solicitante: ' + TIPO[perfil.tipo], 'País: ' + PAIS[perfil.pais], perfil.tema && 'Sector: ' + perfil.tema, +perfil.importe && `Necesita: ${+perfil.importe} EUR`, perfil.trl && 'TRL: ' + perfil.trl, 'Puede empezar: ' + INICIO[perfil.inicio].toLowerCase(), perfil.texto && 'Descripción: ' + perfil.texto].filter(Boolean).join('. ') : '';

// --- Asesor virtual ---
const CASA = /(^|\.)ullswaterinvestments\.com$|^localhost$/.test(location.hostname), fichaVista = () => { const h = decodeURIComponent(location.hash.slice(1)); return h.startsWith('ficha-') ? h.split('-')[1] : ''; };
let FICHAS = {};
window.UAA_PAGE = () => {
  const f = FICHAS[fichaVista()], n = f && f.acr;
  return { ficha: f ? f.slug : undefined, profile: textoPerfil() || undefined, questions: n ? [`¿Encaja mi organización en ${n}?`, `Cree un análisis de ${n} para mi organización`, `Prepare un plan de propuesta para ${n}`, `¿Qué puede salir mal en ${n}?`]
    : [...(perfilLleno() ? ['Recomiéndeme tres convocatorias para mi perfil'] : []), '¿Qué ayudas pagan el 100 % a una pyme?', '¿Qué convocatorias cierran en enero?', 'Compare las dos mejores ayudas para una pyme de IA', '¿Cómo se prepara una propuesta de cascade funding?'] };
};
function pregunta(q) {
  if (!CASA) { avisa('El asesor virtual funciona en calls.ullswaterinvestments.com/cascade-board.'); return; }
  if (window.UAA) window.UAA.ask(q); else if (document.getElementById('uaa-script')?.dataset.fallo) avisa('El asesor no está disponible ahora. Inténtelo más tarde.'); else (window.UAA_Q ||= []).push(q);
}
function avisa(t) { let a = document.getElementById('avisa'); if (!a) { a = document.createElement('div'); a.id = 'avisa'; a.setAttribute('role', 'status'); document.body.append(a); } a.textContent = t; a.className = 'on'; clearTimeout(avisa.t); avisa.t = setTimeout(() => { a.className = ''; }, 5000); }
function iniciaAsesor(F, porSlug) {
  FICHAS = porSlug;
  if (!CASA) return;
  const s = document.createElement('script'); s.id = 'uaa-script'; s.src = window.UAA_API || 'https://api.ullswaterinvestments.com/widget.js'; s.dataset.site = 'cascade-board'; s.onerror = () => { s.dataset.fallo = 1; if (window.UAA_Q?.length) avisa('El asesor no está disponible ahora. Inténtelo más tarde.'); }; document.body.append(s);
}
// Cada respuesta larga del asesor se puede descargar
document.addEventListener('uaa-answer', ev => {
  const { box, text, stop } = ev.detail, b = bloquesDeTexto(text), h = b.find(x => x[0] === 'h1'); if (!h && text.length < 350) return;
  const t = h ? h[1] : 'Respuesta del asesor virtual', d = [...(h ? [] : [['h1', t]]), ...b, ['nota', `Texto redactado con IA por el asesor virtual de Ullswater el ${fd(HOY)}. Compruébelo con la guía oficial de la convocatoria.`]], z = document.createElement('div'); z.className = 'uaa-doc';
  if (stop === 'max_tokens') z.innerHTML = '<p>El documento ha llegado al límite de longitud y puede estar incompleto. Pida que continúe desde la última sección.</p>';
  for (const [l, k] of [['Descargar en Word', bajaWord], ['Guardar en PDF', imprime]]) { const x = document.createElement('button'); x.type = 'button'; x.textContent = l; x.onclick = () => k(d, t); z.append(x); }
  box.append(z);
});
document.addEventListener('click', ev => {
  const b = ev.target.closest('[data-asesor],[data-doc]'); if (!b) return; const f = FICHAS[b.dataset.s], n = f?.acr;
  if (b.dataset.doc) return (b.dataset.doc === 'word' ? bajaWord : imprime)(bloquesDeFicha(f), 'Ficha ' + n);
  pregunta({ recomienda: 'Recomiéndeme las tres convocatorias que mejor encajan con mi perfil y explique por qué, con lo que me falta por demostrar en cada una.', encaja: `¿Encaja mi organización en ${n}? Dígame qué cumplo, qué me bloquea y qué debo demostrar.`, analisis: `Cree un análisis de ${n} para mi organización, en formato documento.`, plan: `Prepare un plan de propuesta para ${n}, en formato documento, con el guion de la memoria y qué escribir en cada apartado.`, ficha: `Cree la ficha de la convocatoria ${b.dataset.n} (identificador ${b.dataset.c}), en formato documento.` }[b.dataset.asesor]);
});
function activaPerfil(F) {
  const app = document.getElementById('app'); let r;
  const pinta = () => { const z = document.getElementById('rec'); if (z) z.innerHTML = resultados(F); window.UAA?.refresh?.(); };
  app.addEventListener('submit', ev => ev.preventDefault());
  app.addEventListener('input', ev => { const k = ev.target.dataset.pf; if (!k) return; perfil[k] = ev.target.value; mem.set('perfil', perfil); clearTimeout(r); r = setTimeout(pinta, 200); });
  app.addEventListener('click', ev => { if (ev.target.id === 'vertodas') { verTodas = true; pinta(); } else if (ev.target.id === 'pf0') { perfil = { ...PERFIL0 }; mem.set('perfil', perfil); verTodas = false; document.querySelectorAll('[data-pf]').forEach(x => { x.value = perfil[x.dataset.pf]; }); pinta(); } });
  addEventListener('hashchange', () => window.UAA?.refresh?.());
}
