// Panel: navegación, filtros cruzados y vistas generales
{
const NAV = [['panorama', 'Panorama'], ['convocatorias', 'Convocatorias'], ['recomendador', 'Recomendador'], ['comparativa', 'Comparativa'], ['calendario', 'Calendario'], ['perfiles', 'Por perfil'], ['seleccion', 'Mi selección'], ['metodo', 'Método']];
const app = document.getElementById('app'), $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
let NUEVAS = [], AL = '', F = [], P = {}, porSlug = {}, porIdx = {}, sel = mem.get('sel', []), vista = '';
const VACIO = { q: '', g: '', fam: '', dias: '', mes: '', inv: false, noe: false, cer: false, orden: 'cierra', asc: true, modo: 'tabla', horiz: '120', pesos: [1, 1, 1, 1, 1] };
let S = { ...VACIO }; try { S = { ...VACIO, ...JSON.parse(sessionStorage.getItem('cfib-f') || '{}') }; } catch { }
const guarda = () => { try { sessionStorage.setItem('cfib-f', JSON.stringify(S)); } catch { } };
const mesDe = f => +f.cierra.slice(0, 4) > 2027 ? '2028' : f.cierra.slice(0, 7);
const quedan = f => dias(HOY, D(f.cierra));
const suma = (x, k = f => f.presupuesto) => x.reduce((t, f) => t + k(f), 0);
// Filtro único para todo el panel. "menos" deja fuera una dimensión para que su propio gráfico conserve el contexto
function filtra(menos = '') {
  const q = plano(S.q).split(/\s+/).filter(Boolean);
  return F.filter(f => (S.cer || quedan(f) >= 0) && q.every(t => f.busca.includes(t)) && (menos === 'g' || !S.g || f.grupo === S.g) && (menos === 'fam' || !S.fam || f.familia === S.fam)
    && (menos === 'mes' || !S.mes || mesDe(f) === S.mes) && (!S.dias || quedan(f) <= +S.dias) && !(S.inv && f.inv) && !(S.noe && f.noe));
}
const nota = f => f.inv ? ' *' : f.noe ? ' †' : '';
const enl = f => `<a href="#ficha-${f.slug}">${e(f.acr)}</a>${nota(f)}`;
const est = f => `<button class="sel" data-sel="${f.slug}" aria-pressed="${sel.includes(f.slug)}" aria-label="Selección: ${esc(f.acr)}">${sel.includes(f.slug) ? '★' : '☆'}</button>`;
const opc = (l, v) => l.map(([a, b]) => `<option value="${a}" ${String(a) === String(v) ? 'selected' : ''}>${b}</option>`).join('');
const NOTA = '<p class="cx">* Solo continúan equipos ya seleccionados. † Una entidad española no puede cobrar la ayuda como solicitante.</p>';
const filtros = () => `<div class="fil"><div class="w"><div class="fr"><input type="search" id="q" placeholder="Buscar en todos los textos: robótica, Valencia, TRL 6…" aria-label="Buscar en todos los textos" value="${esc(S.q)}">
  <select id="fam" aria-label="Programa">${opc([['', 'Todos los programas'], ...[...new Set(F.map(f => f.familia))].sort().map(x => [x, x])], S.fam)}</select>
  <select id="dias" aria-label="Plazo">${opc([['', 'Cualquier plazo'], [15, 'Cierran en 15 días'], [40, 'Cierran en 40 días'], [90, 'Cierran en 90 días']], S.dias)}</select></div>
  <div class="fr gs">${Object.keys(GR).map(g => `<button class="chip" data-g="${g}" aria-pressed="${S.g === g}">${gp(g)}${GR[g]}</button>`).join('')}</div>
  <div class="fr"><label class="ck"><input type="checkbox" id="inv" ${S.inv ? 'checked' : ''}>Ocultar las de solo invitados</label><label class="ck"><input type="checkbox" id="noe" ${S.noe ? 'checked' : ''}>Ocultar las que no pagan a entidades españolas</label><label class="ck"><input type="checkbox" id="cer" ${S.cer ? 'checked' : ''}>Mostrar cerradas</label><span id="quita"></span></div></div></div>`;
const activos = () => S.q || S.g || S.fam || S.dias || S.mes || S.inv || S.noe;
const vacio = '<div class="vac"><b>Ninguna convocatoria cumple estos filtros.</b><br>Quite alguno o pulse «Limpiar filtros».</div>';
const marcaH = (v, t = v) => `<span class="hm h${Math.max(1, Math.min(5, Math.round(v)))}">${t}</span>`;

const VG = {
  recomendador: () => recomendador(F),
  panorama() {
    const x = filtra(), n40 = x.filter(f => quedan(f) <= 40).length, m = filtra('mes'), g = filtra('g'), fa = filtra('fam');
    const meses = [...new Set(['2026-12', ...Array.from({ length: 12 }, (_, i) => `2027-${String(i + 1).padStart(2, '0')}`), '2028'])];
    const cm = meses.map(k => Object.keys(GR).map(z => m.filter(f => mesDe(f) === k && f.grupo === z).length)), tm = cm.map(c => c.reduce((a, b) => a + b, 0)), mx = Math.max(...tm, 1), pico = tm.indexOf(Math.max(...tm));
    const et = k => k === '2028' ? '2028' : `${MES[+k.slice(5) - 1]} ${k.slice(2, 4)}`, nomb = k => k === '2028' ? '2028' : `${MESL[+k.slice(5) - 1]} de ${k.slice(0, 4)}`;
    const hb = (attr, k, l, v, t, M, c, on) => `<button class="hb" data-${attr}="${esc(k)}" aria-pressed="${on}" data-tip="${esc(l)}: ${t}. Pulse para filtrar"><span>${l}</span><span><i style="width:${Math.max(v / M * 100, .6)}%;background:${c}"></i><b>${t}</b></span></button>`;
    const pg = Object.keys(GR).map(z => [z, suma(g.filter(f => f.grupo === z)), g.filter(f => f.grupo === z).length]), M1 = Math.max(...pg.map(y => y[1]), 1), M2 = Math.max(...pg.map(y => y[2]), 1);
    const pf = [...new Set(F.map(f => f.familia))].map(k => [k, fa.filter(f => f.familia === k).length]).sort((a, b) => b[1] - a[1]), M3 = Math.max(...pf.map(y => y[1]), 1);
    const top = x.filter(f => !f.inv && !f.noe).sort((a, b) => total(b) - total(a) || a.cierra.localeCompare(b.cierra)).slice(0, 6);
    return `<div class="hero"><div class="w st"><h1>${x.length === 1 ? 'Hay 1 convocatoria' : `Hay ${x.length} convocatorias`}${S.cer ? '' : x.length === 1 ? ' viva' : ' vivas'} y ${n40} ${n40 === 1 ? 'cierra' : 'cierran'} en 40 días</h1><p class="sub">Dinero europeo a la medida de una pyme: quién lo da, cuánto y cómo pedirlo. Pulse cualquier barra para filtrar todo el panel.</p>
      <div class="kp" style="margin-top:8px">${[[x.length, 'Convocatorias', `${x.filter(f => estado(f) === 'Próxima').length} próximas a abrir`], [n40, 'Cierran en 40 días', 'Conviene decidir ya'], [x.filter(f => f.grupo === 'A').length, 'Para empresas', eur(suma(x.filter(f => f.grupo === 'A'))) + ' declarados'], [eur(suma(x)), 'Presupuesto', 'Declarado en el portal europeo']].map(([a, b, c], i) => `<div class="card ${i ? '' : 'nv'}"><div class="big">${a}</div><div class="nm">${b}</div><div class="cx">${c}</div></div>`).join('')}</div></div></div>${filtros()}
    <div class="w sec">${x.length ? '' : vacio}
      <div class="st"><h2>${tm[pico] ? `${nomb(meses[pico])[0].toUpperCase() + nomb(meses[pico]).slice(1)} concentra ${tm[pico]} ${tm[pico] === 1 ? 'cierre' : 'cierres'}` : 'Cierres por mes'}</h2>${fig(`<div class="scroll"><div class="mo">${meses.map((k, i) => `<button data-mes="${k}" aria-pressed="${S.mes === k}" data-tip="${nomb(k)}: ${tm[i]} cierres (${Object.keys(GR).map((z, j) => z + ' ' + cm[i][j]).join(', ')})"><b>${tm[i]}</b>${Object.keys(GR).map((z, j) => cm[i][j] ? `<i style="height:${cm[i][j] / mx * 150}px;background:${GC[z]}"></i>` : '').join('')}${et(k)}</button>`).join('')}</div></div><div class="leg">${Object.keys(GR).map(z => `<span><i style="background:${GC[z]}"></i>${z}, ${GR[z]}</span>`).join('')}</div>`, 'Próximo cierre de cada convocatoria, por mes y grupo. Varias tienen más cortes durante 2027.', 'portal Funding & Tenders, recuento propio')}</div>
      <div class="c2"><div class="st"><h2>El dinero grande está en los consorcios</h2>${fig(pg.map(([z, v]) => hb('g', z, `${z}, ${GR[z]}`, v, eur(v), M1, GC[z], S.g === z)).join(''), 'Presupuesto declarado por grupo.')}</div><div class="st"><h2>El accesible, en las empresas</h2>${fig(pg.map(([z, , v]) => hb('g', z, `${z}, ${GR[z]}`, v, v, M2, GC[z], S.g === z)).join(''), 'Número de convocatorias por grupo.')}</div></div>
      <div class="c2"><div class="st"><h2>Quién pone el dinero</h2>${fig(pf.map(([k, v]) => hb('fam', k, e(k), v, v, M3, '#8FA3BC', S.fam === k)).join(''), 'Convocatorias por programa europeo.')}</div><div class="st"><h2>Las mejor valoradas con estos filtros</h2>${fig(top.length ? top.map(f => `<a class="hb" href="#ficha-${f.slug}" style="color:inherit;text-decoration:none"><span><b style="white-space:normal">${e(f.acr)}</b></span><span><i style="width:${total(f) / 25 * 65}%;background:var(--t)"></i><b>${total(f)}</b> ${fd(D(f.cierra), false)}</span></a>`).join('') : 'Sin resultados.', 'Suma de cinco criterios, máximo 25, y fecha de cierre. Sin las de solo invitados ni las que no pagan a entidades españolas.', 'análisis propio')}</div></div>
      ${novedades()}<div class="st"><h2>Cómo funciona la financiación en cascada</h2><p>Un proyecto europeo reparte parte de su presupuesto entre pymes, entidades y personas que no están en el consorcio. Los formularios son más cortos y los importes, más manejables.</p>${fig(`<div class="fl">${[['Comisión Europea', 'Financia un proyecto que reserva dinero para terceros'], ['Consorcio', 'Publica su convocatoria con reglas propias'], ['Beneficiario', 'Firma con el consorcio, no con la Comisión'], ['Resultado', 'Alimenta el proyecto y abre mercado']].map(([a, b], i) => `<div class="card ${i === 1 ? 'nv' : ''}"><div class="nm">${a}</div><div class="cx">${b}</div></div>`).join('<span class="ar">→</span>')}</div>`, 'Del presupuesto europeo al beneficiario.', 'elaboración propia')}</div>
      <div class="st"><h2>A quién se dirige cada grupo</h2>${tabla(['Grupo', 'A quién se dirige', 'Qué cabe esperar'], [['A', 'Ayudas directas, a menudo al 100 % y con pocos socios'], ['B', 'Consorcios de varios países y reglas de cada agencia nacional'], ['C', 'Muchas limitadas a un país o a miembros de una red'], ['D', 'Importes pequeños para estudiantes, investigadores o expertos']].map(([z, t]) => [`${z}, ${GR[z]}`, GD[z], t]))}</div>
      ${box('Lectura', 'El orden recomendado es sencillo: primero la elegibilidad, después el calendario y solo entonces el importe.', 'te')}</div>`;
  },
  convocatorias() {
    const C = [['acr', 'Convocatoria', f => plano(f.acr)], ['grupo', 'Grupo', f => f.grupo], ['cierra', 'Cierre', f => f.cierra], ['ayuda', 'Dato principal'], ['presupuesto', 'Presupuesto', f => f.presupuesto], ['total', 'Suma', total]];
    const k = C.find(c => c[0] === S.orden)?.[2] || (f => f.cierra), x = filtra().sort((a, b) => (k(a) > k(b) ? 1 : k(a) < k(b) ? -1 : a.n - b.n) * (S.asc ? 1 : -1)), t = S.modo === 'tabla';
    return `${filtros()}<div class="w sec"><div class="fr" style="justify-content:space-between"><h1>${x.length} ${x.length === 1 ? 'convocatoria' : 'convocatorias'}, ${eur(suma(x))}</h1><div class="fr"><button class="chip" data-modo="tabla" aria-pressed="${t}">Tabla</button><button class="chip" data-modo="tarjetas" aria-pressed="${!t}">Tarjetas</button></div></div>
    ${!x.length ? vacio : t ? `<div class="scroll"><table><thead><tr><th><span aria-label="Selección">★</span></th><th>Vídeo</th>${C.map(([id, l, o]) => `<th ${o ? `aria-sort="${S.orden === id ? (S.asc ? 'ascending' : 'descending') : 'none'}"` : ''} class="${id === 'presupuesto' ? 'r' : ''}">${o ? `<button data-orden="${id}">${l}${S.orden === id ? (S.asc ? ' ↑' : ' ↓') : ''}</button>` : l}</th>`).join('')}<th>Estado</th></tr></thead><tbody>${x.map(f => `<tr><td>${est(f)}</td><td>${botonVideo(f)}</td><td style="min-width:210px"><b>${enl(f)}</b><div class="cx">${e(f.corto)}</div></td><td>${gp(f.grupo)}</td><td class="r">${fd(D(f.cierra))}</td><td><b>${e(f.kpi[1][0])}</b><div class="cx">${e(f.kpi[1][1])}</div></td><td class="r">${eur(f.presupuesto)}</td><td>${marcaH(total(f) / 5, total(f))}</td><td>${estado(f)}</td></tr>`).join('')}</tbody></table></div>`
      : `<div class="c3">${x.map(f => `<div class="card st"><div class="fr" style="justify-content:space-between;flex-wrap:nowrap">${gp(f.grupo)}<span class="cx">${estado(f)}, ${quedan(f) < 0 ? 'cerró' : 'cierra'} el ${fd(D(f.cierra), false)}</span>${botonVideo(f)}${est(f)}</div><h3>${enl(f)}</h3><p class="cx">${e(f.tesis)}</p><div class="fr"><span class="big s">${e(f.kpi[1][0])}</span><span class="cx">${e(f.kpi[1][1])}</span></div></div>`).join('')}</div>`}${NOTA}${novedades()}</div>`;
  },
  comparativa() {
    const w = S.pesos, sw = w.reduce((a, b) => a + b, 0) || 1, pt = f => f.ull.s.reduce((t, x, i) => t + x[1] * w[i], 0) / sw * 5, igual = w.every(v => v === w[0]);
    const x = filtra().sort((a, b) => (a.inv * 2 + a.noe) - (b.inv * 2 + b.noe) || pt(b) - pt(a) || a.cierra.localeCompare(b.cierra));
    return `${filtros()}<div class="w sec"><div class="st"><h1>${x.length > 1 ? `${e(x[0].acr)} y ${e(x[1].acr)} encabezan la selección` : 'Comparativa'}</h1><p>Mueva los pesos para que el orden responda a sus prioridades. La suma ayuda a ordenar la conversación, pero un requisito incumplido descarta cualquier convocatoria.</p></div>
      ${fig(`<div class="pe">${CR.map((c, i) => `<label>${c} <output>× ${w[i]}</output><input type="range" min="0" max="3" step="1" value="${w[i]}" data-p="${i}"></label>`).join('')}</div>${igual ? '' : '<div><button class="btn b2" id="p0">Volver a los pesos del documento</button></div>'}`, igual ? 'Pesos iguales: el mismo orden que en el documento.' : 'Pesos personalizados. La nota se mantiene sobre 25.')}
      ${x.length ? `<div class="scroll"><table><thead><tr><th>Convocatoria</th><th>Cierre</th>${['Dinero', 'Acceso', 'España', 'Tiempo', 'Éxito'].map(h => `<th>${h}</th>`).join('')}<th>Total</th><th>★</th></tr></thead><tbody>${x.map(f => `<tr><td style="min-width:150px">${enl(f)}</td><td class="r">${fd(D(f.cierra), false)}</td>${f.ull.s.map(([a, k, b]) => `<td data-tip="${esc(a)}: ${esc(b)}">${marcaH(k)}</td>`).join('')}<td><b>${nf(pt(f), 1)}</b></td><td>${est(f)}</td></tr>`).join('')}</tbody></table></div>` : vacio}${NOTA}<p class="cx">Notas de 1 a 5, más oscuro es más favorable. Análisis propio, a 22 de diciembre de 2026.</p></div>`;
  },
  calendario() {
    const h = +S.horiz, fin = mas(HOY, h), x = filtra().sort((a, b) => a.cierra.localeCompare(b.cierra) || a.n - b.n), y = x.filter(f => dias(HOY, D(f.cierra)) <= h || h > 900), pos = d => Math.min(100, Math.max(0, dias(HOY, d) / h * 100)), g = {};
    y.forEach(f => (g[f.cierra.slice(0, 7)] ??= []).push(f));
    return `${filtros()}<div class="w sec"><div class="fr" style="justify-content:space-between"><h1>${y.length} ${y.length === 1 ? 'cierre' : 'cierres'} hasta el ${fd(fin)}</h1><label class="fr">Horizonte <select id="horiz">${opc([[60, '2 meses'], [120, '4 meses'], [365, '1 año'], [920, 'Todo']], S.horiz)}</select></label></div>
      ${y.length ? Object.entries(g).map(([k, l]) => `<div class="st"><h2>${MESL[+k.slice(5) - 1][0].toUpperCase() + MESL[+k.slice(5) - 1].slice(1)} de ${k.slice(0, 4)}, ${l.length} ${l.length === 1 ? 'cierre' : 'cierres'}</h2><div>${l.map(f => { const a = pos(D(f.abre)), b = pos(D(f.cierra)), t = quedan(f) < 0 ? 'Cerrada' : quedan(f) + ' días'; return `<div class="ro"><b>${fd(D(f.cierra), false)}</b>${gp(f.grupo)}<span>${enl(f)}</span><div class="gt" data-tip="${esc(f.oficial)}. Del ${fd(D(f.abre))} al ${fd(D(f.cierra))}. ${eur(f.presupuesto)}"><i style="left:${a}%;width:${Math.max(b - a, .5)}%;background:${GC[f.grupo]}"></i><em style="${b < 78 ? `left:calc(${b}% + 8px)` : `right:calc(${100 - b}% + 8px);color:${f.grupo === 'C' ? '#0B2545' : '#fff'}`}">${t}</em></div></div>`; }).join('')}</div></div>`).join('') : vacio}
      ${NOTA}<p class="cx">Cada barra va desde hoy, o desde la apertura, hasta el siguiente cierre. CodeSupply, EWA, VERTA! y Aspektus+ usan las fechas del gestor, distintas de las del portal.</p></div>`;
  },
  perfiles() {
    const bus = n => { const k = plano(n).replace(/[^a-z0-9]/g, ''); return F.find(f => plano(f.acr).replace(/[^a-z0-9]/g, '') === k); };
    const ent = { S: ['Solicita', 'h5'], P: ['Como socia', 'h3'], H: ['Acoge', 'h2'], N: ['No', 'hx'], M: ['Con el máster', 'h3'] }, z = (k, abre) => `<span class="hm ${ent[k][1]}" style="padding-inline:8px">${abre && k === 'S' ? 'Abierta' : ent[k][0]}</span>`;
    const tb = (h, r) => `<div class="scroll"><table><thead><tr>${h.map(t => `<th>${t}</th>`).join('')}</tr></thead><tbody>${r.map(c => `<tr>${c.map(d => `<td>${d}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`, li2 = i => enl(porIdx[i]);
    return `<div class="w sec"><div class="st"><h1>Qué ficha abrir primero, según quién sea</h1><p>Doce perfiles y su mejor puerta de entrada.</p></div><div class="c3">${P.perfiles.map(([a, b, c]) => { const f = bus(b); return `<a class="card" href="#ficha-${f.slug}" style="text-decoration:none"><span class="tag">${e(a)}</span><div class="nm">${e(b)}</div><div class="cx">${e(c)}</div></a>`; }).join('')}</div>${box('Decisión recomendada', 'Elija como máximo dos convocatorias para enero. Preparar tres a la vez con el mismo equipo reduce la calidad de todas.')}
      <div class="st"><h2>Cuatro convocatorias de empresa que casi nadie podrá pedir</h2>${tabla(['Ficha', 'Por qué está limitada', 'Qué puede hacer una empresa española'], P.limitadas)}</div>
      <div class="st"><h2>Consorcios de I+D: seis siguen abiertas y seis son solo para invitados</h2>${tb(['Convocatoria', 'Nuevas', 'Próxima fecha útil', 'AEI', 'CDTI', 'ISCIII', '¿Entra una empresa española?'], P.consorcios.map(([i, a, ...r]) => [li2(i), `<span class="hm ${a === 'Sí' ? 'h5' : 'hx'}">${a}</span>`, ...r.map(e)]))}<p class="cx">Compromisos por agencia. Límite para cambios de socio en RAMP: 31 de enero.</p>${box('Lectura', 'AEI financia universidades y centros sin ánimo de lucro. Para una empresa, la primera pregunta es si CDTI participa; la segunda, si el tema de la convocatoria está entre los que cubre.', 'te')}</div>
      <div class="st"><h2>Entidades y cultura: ocho de las 17 pueden pedirse desde España</h2>${tb(['Convocatoria', 'España', 'Próximo cierre', 'Ayuda máxima', 'A quién se dirige'], P.entidades.map(([i, k, ...r]) => [li2(i), z(k), ...r.map(e)]))}${box('Lectura', 'Para una asociación española, el orden es CoPower, VERTA! y ZMINA. Para una universidad, EIT HEI. Para una aceleradora, EWA.', 'te')}</div>
      <div class="st"><h2>Personas y becas: 16 de las 30 no exigen estar ya matriculado en un centro concreto</h2>${tb(['Convocatoria', 'Entrada', 'Próximo cierre', 'Ayuda máxima', 'Para quién'], P.personas.map(([i, k, a, b]) => [li2(i), z(k, 1), fd(D(porIdx[i].cierra)), e(a), e(b)]))}${tabla(['Si ya estudia en…', 'Mire estas fichas'], P.matricula)}${box('Lectura', 'Para un estudiante, abra primero AI4GreenDeal, EMAI4EU y Gnomon. Para un profesional, StandICT. Para una pyme que quiera un investigador sin coste, InnoNext.', 'te')}</div></div>`;
  },
  seleccion() {
    const x = sel.map(s => porSlug[s]).filter(Boolean);
    return `<div class="w sec"><h1>${x.length ? `Comparando ${x.length} ${x.length === 1 ? 'convocatoria' : 'convocatorias'}` : 'Aún no ha elegido convocatorias'}</h1>${x.length ? `<div class="scroll"><div class="cmp">${x.map(f => `<div class="card"><div class="fr" style="justify-content:space-between;flex-wrap:nowrap">${gp(f.grupo)}<h3 style="flex:1">${enl(f)}</h3>${est(f)}</div><p class="cx">${e(f.tesis)}</p>${cuenta(f)}${f.kpi.map(k => kpiVivo(f, k)).map(([a, b, c]) => `<div><span class="big s">${e(a)}</span> <b>${e(b)}</b><div class="cx">${e(c)}</div></div>`).join('')}<div>${f.ull.s.map(([a, k, b]) => `<div class="fr" style="justify-content:space-between" data-tip="${esc(b)}"><span class="cx">${e(a)}</span>${dots(k)}</div>`).join('')}<div class="nm">Suma: ${total(f)} de 25</div></div><div><b>Quién puede</b>${li(f.quien.si)}</div><div><b>Riesgo principal</b><p class="cx">${e([...f.ull.r].sort((a, b) => 'AMB'.indexOf(a[1][0]) - 'AMB'.indexOf(b[1][0]))[0][0])}</p></div></div>`).join('')}</div></div>` : '<p>Pulse la estrella de cualquier convocatoria para compararla aquí, hasta un máximo de cuatro. <a href="#convocatorias">Ver las convocatorias</a>.</p>'}</div>`;
  },
  metodo() {
    return `<div class="w sec"><div class="st"><h1>Cómo se ha hecho y qué conviene confirmar</h1><p>Primero se analiza el proyecto europeo de origen, con sus objetivos y retos, y después la convocatoria. Los datos se consultaron el 21 y el 22 de diciembre de 2026.</p></div>
      ${tabla(['Paso', 'Qué se ha hecho', 'Alcance'], [['Inventario', 'Lectura de las 94 fichas del portal europeo', 'Completo'], ['Origen', 'CORDIS y web de cada proyecto', 'Completo con CORDIS en la mayoría; los datos no localizados se indican en cada ficha'], ['Convocatoria', 'Guías y textos oficiales accesibles', 'Con las lagunas que indica cada ficha'], ['Valoración', 'Puntuación de 1 a 5 con criterio propio', 'Orientativa']])}
      <div class="st"><h2>Límites que conviene conocer</h2>${li(['Se usan entre tres y ocho fuentes por ficha: oficiales siempre que ha sido posible y resúmenes de terceros cuando la guía no era accesible.', 'Las fechas marcadas como estimadas son cálculos nuestros y no comprometen al organizador.', 'Los repartos y ejemplos señalados como ilustrativos no proceden de las guías.', 'Las notas miden conveniencia para una empresa o entidad española y no probabilidad de concesión.', '«(verificar)» señala los datos que no se han podido confirmar en una fuente oficial.'])}</div>
      <div class="st"><h2>Diferencias con el inventario del 21 de diciembre</h2>${tabla(['Dato', '21 de diciembre', '22 de diciembre'], [['Convocatorias', '93, dos de ellas con plazo vencido', '94 vivas'], ['Salidas', '—', 'Las dos vencidas y EUCF, cerrada el 21 de diciembre'], ['Próximas aperturas', 'Una', 'FFplus (14 de enero) y MANUFACTergy (4 de enero)']])}</div>
      ${box('Fuente general', 'Portal Funding & Tenders de la Comisión Europea, apartado de convocatorias en cascada (competitive calls), consultado el 22 de diciembre de 2026. Las demás referencias aparecen en la última pestaña de cada ficha.', 'te')}</div>`;
  }
};
function pinta(foco) {
  const h = decodeURIComponent(location.hash.slice(1)) || 'panorama'; let f, p;
  if (h.startsWith('ficha-')) { const [, s, q] = h.split('-'); f = porSlug[s]; p = PEST.some(x => x[0] === q) ? q : 'resumen'; }
  vista = f ? 'ficha' : VG[h] ? h : 'panorama';
  app.innerHTML = f ? pintaFicha(f, p, sel.includes(f.slug)) : VG[vista]();
  document.getElementById('nav').innerHTML = NAV.map(([a, b]) => `<a href="#${a}" class="${a === vista ? 'on' : ''}" ${a === vista ? 'aria-current="page"' : ''}>${b}${a === 'seleccion' && sel.length ? ` (${sel.length})` : ''}</a>`).join('');
  document.title = (f ? f.acr + ' · ' : '') + 'Cascade Funding Intelligence Board';
  if (f) { activaFicha(f, p, app); const o = $('#tabs .on'), c = $('#tabs'); c.scrollLeft = o.offsetLeft - c.offsetLeft - 40; }
  const qt = $('#quita'); if (qt) qt.innerHTML = (S.mes ? `<button class="chip" data-mes="${S.mes}" aria-pressed="true">Mes: ${S.mes === '2028' ? S.mes : fd(D(S.mes + '-01')).slice(2)} ✕</button> ` : '') + (activos() ? '<button class="btn b2" id="limpia">Limpiar filtros</button>' : '');
  if (foco) { const x = $(foco); if (x) { x.focus({ preventScroll: true }); if (x.type === 'search') x.setSelectionRange(x.value.length, x.value.length); } }
}
const cambia = (o, foco) => { Object.assign(S, o); guarda(); const y = scrollY; pinta(foco); scrollTo(0, y); };
app.addEventListener('click', ev => {
  const b = ev.target.closest('button'); if (!b) return; const d = b.dataset;
  if (d.video) abreVideo(porSlug[d.video]);
  else if (d.sel) { if (sel.includes(d.sel)) sel = sel.filter(x => x !== d.sel); else if (sel.length < 4) sel = [...sel, d.sel]; else { b.dataset.tip = 'Máximo cuatro. Quite una antes de añadir otra.'; return; } mem.set('sel', sel); const y = scrollY; pinta(`[data-sel="${d.sel}"]`); scrollTo(0, y); }
  else if (d.f) { const s = decodeURIComponent(location.hash.slice(1)).split('-')[1], ir = () => { $$('.fu').forEach(x => x.classList.toggle('on', x.id === 'fuente-' + d.f)); $('#fuente-' + d.f)?.scrollIntoView({ block: 'center' }); }; location.hash = `ficha-${s}-valoracion`; setTimeout(ir, 60); }
  else if (d.g) cambia({ g: S.g === d.g ? '' : d.g }, `[data-g="${d.g}"]`);
  else if (d.mes) cambia({ mes: S.mes === d.mes ? '' : d.mes });
  else if (d.fam) cambia({ fam: S.fam === d.fam ? '' : d.fam });
  else if (d.modo) cambia({ modo: d.modo }, `[data-modo="${d.modo}"]`);
  else if (d.orden) cambia(S.orden === d.orden ? { asc: !S.asc } : { orden: d.orden, asc: !['presupuesto', 'total'].includes(d.orden) }, `[data-orden="${d.orden}"]`);
  else if (b.id === 'limpia') cambia({ q: '', g: '', fam: '', dias: '', mes: '', inv: false, noe: false }, '#q');
  else if (b.id === 'p0') cambia({ pesos: [1, 1, 1, 1, 1] });
});
let tq; app.addEventListener('input', ev => { if (ev.target.id === 'q') { clearTimeout(tq); tq = setTimeout(() => cambia({ q: ev.target.value }, '#q'), 220); } });
app.addEventListener('change', ev => { const t = ev.target; if (['fam', 'dias', 'horiz'].includes(t.id)) cambia({ [t.id]: t.value }, '#' + t.id); else if (['inv', 'noe', 'cer'].includes(t.id)) cambia({ [t.id]: t.checked }, '#' + t.id); else if (t.dataset.p) { const w = [...S.pesos]; w[t.dataset.p] = +t.value; if (!w.some(Boolean)) w[t.dataset.p] = 1; cambia({ pesos: w }, `[data-p="${t.dataset.p}"]`); } });
addEventListener('hashchange', () => { pinta(); scrollTo(0, 0); });
// Exportar la página desde el visor entrega siempre las 94 convocatorias
addEventListener('claude:export', ev => ev.detail?.setRows?.('#app table', F.map(f => ({ Convocatoria: f.acr, Descripción: f.corto, Grupo: GR[f.grupo], Programa: f.prog, Cierre: f.cierra, Presupuesto: f.presupuesto, Suma: total(f), Estado: estado(f) }))));
// data/portal.json lo escribe cada día la web de convocatorias. Si falta, el panel funciona con los datos del 22 de diciembre
function actualiza(c) {
  if (!c || !Array.isArray(c.calls) || c.calls.length < 20) return;
  const pc = new Map(c.calls.map(x => [String(x.n), x])), hoy = `${HOY.getFullYear()}-${String(HOY.getMonth() + 1).padStart(2, '0')}-${String(HOY.getDate()).padStart(2, '0')}`;
  F.forEach(f => {
    const x = pc.get(f.pid); pc.delete(f.pid);
    if (!x) { f.retirada = f.cierra >= hoy; return; }
    if (f.fija || !/^\d{4}-\d\d-\d\d$/.test(x.deadline || '')) return;
    if ((x.deadline !== f.pcierre && x.deadline > f.cierra) || (f.cierra < hoy && x.deadline >= hoy)) { f.nuevo = true; f.antes = f.cierra; f.cierra = x.deadline; f.cierre_txt = `${fd(D(x.deadline))}, según el portal europeo`; }
  });
  NUEVAS = [...pc.values()].filter(x => !x.deadline || x.deadline >= hoy); AL = String(c.updated || '').slice(0, 10);
  if (/^\d{4}-\d\d-\d\d$/.test(AL)) document.getElementById('fecha').firstChild.textContent = `Fechas y novedades del portal europeo a ${fd(D(AL))}. Fichas redactadas el 22 de diciembre de 2026. Las valoraciones son análisis propio y no sustituyen a la guía oficial de cada convocatoria.`;
}
const novedades = () => NUEVAS.length ? `<div class="st"><h2>${NUEVAS.length} ${NUEVAS.length === 1 ? 'convocatoria nueva' : 'convocatorias nuevas'} en el portal, aún sin ficha</h2><p>No cuentan en las cifras del panel ni responden a los filtros.</p><div class="scroll"><table><thead><tr><th>Proyecto</th><th>Convocatoria</th><th>Cierre</th><th class="r">Presupuesto</th></tr></thead><tbody>${NUEVAS.map(x => `<tr><td>${esc(x.call)}</td><td><a href="https://calls.ullswaterinvestments.com/call/${encodeURIComponent(x.slug)}/">${esc(x.title)}</a><div><button class="btn b2" data-asesor="ficha" data-c="${esc(x.slug)}" data-n="${esc(x.call)}">Crear la ficha con el asesor</button></div></td><td class="r">${/^\d{4}-\d\d-\d\d$/.test(x.deadline || '') ? fd(D(x.deadline)) : 'Sin fecha'}</td><td class="r">${typeof x.budget === 'number' && x.budget ? eur(x.budget) : 'Por confirmar'}</td></tr>`).join('')}</tbody></table></div></div>` : '';
const trae = u => fetch(u).then(r => { if (!r.ok) throw new Error(u + ' ' + r.status); return r.json(); });
Promise.all([trae('data/fichas.json'), trae('data/panorama.json'), trae('data/portal.json').catch(() => null), trae('data/videos.json').catch(() => null)]).then(([a, b, c, v]) => {
  if (v && v.base && v.v) VIDEOS = v;
  F = a; P = b; actualiza(c); const pas = Math.max(0, dias(CORTE, HOY));
  F.forEach(f => { const t = f.ull.s[3]; t[2] = vivo(t[2], pas) ?? 'La fecha que se valoró ya ha pasado'; f.cal.t = vivo(f.cal.t, pas) ?? 'Calendario de la convocatoria'; });
  F.forEach(f => { porSlug[f.slug] = f; porIdx[f.idx] = f; f.busca = plano(JSON.stringify(f)); }); sel = sel.filter(s => porSlug[s]); activaPerfil(F); iniciaAsesor(F, porSlug); pinta();
}).catch(x => { document.getElementById('carga').textContent = 'No se han podido cargar los datos. Recargue la página. (' + x.message + ')'; });
}
