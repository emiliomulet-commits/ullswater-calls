// Utilidades comunes: textos, fechas, dinero y piezas gráficas
const MES = 'ene feb mar abr may jun jul ago sep oct nov dic'.split(' ');
const MESL = 'enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre'.split(' ');
const D = s => { const [a, m, d] = s.split('-').map(Number); return new Date(a, m - 1, d); };
const _h = new Date(), HOY = new Date(_h.getFullYear(), _h.getMonth(), _h.getDate());
const CORTE = D('2026-12-22');               // fecha de consulta de los datos
const dias = (a, b) => Math.round((b - a) / 864e5);
const mas = (d, n) => new Date(d.getFullYear(), d.getMonth(), d.getDate() + n);
const fd = (d, y = true) => `${d.getDate()} ${MES[d.getMonth()]}${y ? ' ' + d.getFullYear() : ''}`;
const nf = (v, m = 0) => v.toLocaleString('es-ES', { maximumFractionDigits: m, useGrouping: 'always' });
const eur = v => v >= 1e6 ? nf(v / 1e6, 2) + ' M€' : nf(Math.round(v)) + ' €';
const pct = v => nf(v, 1) + ' %';
const esc = s => String(s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// Texto del documento: negritas **así** y referencias [F1] convertidas en botones que llevan a la fuente
const e = s => esc(s).replace(/\*\*(.+?)\*\*/g, '<b>$1</b>').replace(/(\d) (€|M€|%|días|meses|semanas)(?![\wáéíóú])/g, '$1\u00a0$2')
  .replace(/\[F(\d+)\]/g, '<button class="ref" data-f="$1">F$1</button>');
const plano = s => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
const GR = { A: 'Empresas', B: 'Consorcios de I+D', C: 'Entidades y cultura', D: 'Personas y becas' };
const GD = { A: 'Pymes, empresas emergentes y pilotos', B: 'Convocatorias conjuntas entre países', C: 'ONG, redes, administraciones y cultura', D: 'Becas, prácticas y expertos' };
const GC = { A: '#0B2545', B: '#13807A', C: '#B8912F', D: '#5A6472' };
const CR = ['Atractivo económico', 'Facilidad de acceso', 'Ventaja para España', 'Margen de tiempo', 'Tasa de éxito esperable'];
const gp = g => `<span class="gp g${g}" data-tip="${GR[g]}">${g}</span>`;
const li = (x, c = 'li') => `<ul class="${c}">${x.map(t => `<li>${e(t)}</li>`).join('')}</ul>`;
const box = (t, x, c = '') => `<div class="box ${c}"><b>${e(t)}</b>${e(x)}</div>`;
const fig = (h, cap, src) => `<figure><div class="fig">${h}</div><figcaption>${e(cap)}${src ? ' Fuente: ' + e(src) + '.' : ''}</figcaption></figure>`;
const tabla = (h, r) => `<div class="scroll"><table class="stack"><thead><tr>${h.map(x => `<th>${e(x)}</th>`).join('')}</tr></thead><tbody>${r.map(f => `<tr>${f.map(c => `<td>${e(c)}</td>`).join('')}</tr>`).join('')}</tbody></table></div>`;
const kv = r => `<table class="kv"><tbody>${r.map(([a, b]) => `<tr><th scope="row">${e(a)}</th><td>${e(b)}</td></tr>`).join('')}</tbody></table>`;
const dots = n => `<span class="dots" role="img" aria-label="${n} de 5">${[0, 1, 2, 3, 4].map(i => `<i class="${i < n ? 'on' : ''}"></i>`).join('')}</span>`;
const barras = (b, f = eur) => { const m = Math.max(...b.map(x => x[1])); return b.map(([l, v], i) => `<div class="hb" data-tip="${esc(l)}: ${f(v)}"><span>${e(l)}</span><span><i style="width:${Math.max(v / m * 100, .6)}%;${i ? '' : 'background:#0B2545'}"></i><b>${f(v)}</b></span></div>`).join(''); };
const PALA = ['#0B2545', '#13807A', '#B8912F', '#5A6472', '#8FA3BC', '#B9C3CF'];
const apilada = a => `<div class="ap">${a.map(([p, l], i) => `<div style="flex:${p};background:${PALA[i % 6]};${[2, 4, 5].includes(i % 6) ? 'color:#0B2545' : ''}" data-tip="${pct(p)}: ${esc(l)}">${p > 7 ? pct(p) : ''}</div>`).join('')}</div><div class="apl">${a.map(([p, l], i) => `<div><i style="background:${PALA[i % 6]}"></i><span><b>${pct(p)}</b> ${e(l)}</span></div>`).join('')}</div>`;
// Gantt: filas [etiqueta, inicio, fin, texto, color]
function gantt(filas, a, b, marcas = [], hoy = true) {
  const n = Math.max(dias(a, b), 1), x = d => Math.min(100, Math.max(0, dias(a, d) / n * 100));
  return filas.map(([l, i, j, t, c]) => {
    const p = x(i), w = Math.max(x(j) - p, .8), q = p + w;
    const lab = w > 34 ? `<em style="left:${p}%;width:${w}%;text-align:center;font-weight:700;color:${c === '#B8912F' ? '#0B2545' : '#fff'}">${e(t)}</em>` : q < 62 ? `<em style="left:calc(${q}% + 6px)">${e(t)}</em>` : `<em style="right:calc(${100 - p}% + 6px)">${e(t)}</em>`;
    return `<div class="gw"><b>${e(l)}</b><div class="gt" data-tip="${esc(l)}: ${esc(t)}"><i style="left:${p}%;width:${w}%;background:${c}"></i>${lab}${hoy && HOY >= a && HOY <= b ? `<span class="hoy" style="left:${x(HOY)}%"></span>` : ''}</div></div>`;
  }).join('') + `<div class="gw"><b></b><div class="gx">${marcas.map(([d, t]) => { const p = x(d); return `<span style="left:${p}%;transform:translateX(${p < 8 ? 0 : p > 92 ? -100 : -50}%)">${e(t)}</span>`; }).join('')}</div></div>`;
}
// Los textos cuentan días desde el 22 de diciembre de 2026: se restan los transcurridos. Devuelve null si el plazo ya pasó
const NUM = { seis: 6, siete: 7, nueve: 9, doce: 12, diecinueve: 19, veinte: 20 };
function vivo(t, pasados) {
  if (!pasados) return t;
  let vencido = false;
  const r = t.replace(/(\d+|seis|siete|nueve|doce|diecinueve|veinte)(?= días?\b)|\b\d+(?= para (?:el último|la propuesta))|\b43(?= si )/gi, x => { const n = (NUM[x.toLowerCase()] || +x) - pasados; if (n < 0) vencido = true; return n; });
  return vencido ? null : r.replace(/\b1 días/g, '1 día').replace(/Quedan 1 día y son/, 'Queda 1 día y es').replace(/Quedan 1 día/, 'Queda 1 día');
}
// Memoria del visitante (solo en su navegador)
const mem = { get(k, d) { try { return JSON.parse(localStorage.getItem('cfib-' + k)) ?? d; } catch { return d; } }, set(k, v) { try { localStorage.setItem('cfib-' + k, JSON.stringify(v)); } catch { } } };
// Ayuda emergente para cualquier marca con data-tip
{ const tip = document.getElementById('tip');
  const pon = (t, x, y) => { tip.textContent = t; tip.hidden = false; const r = tip.getBoundingClientRect(); tip.style.left = Math.max(6, Math.min(innerWidth - r.width - 6, x + 12)) + 'px'; tip.style.top = (y + 18 + r.height > innerHeight ? y - r.height - 10 : y + 16) + 'px'; };
  addEventListener('pointermove', ev => { const m = ev.target.closest?.('[data-tip]'); m ? pon(m.dataset.tip, ev.clientX, ev.clientY) : tip.hidden = true; });
  addEventListener('focusin', ev => { const m = ev.target.closest?.('[data-tip]'); if (m && ev.target.matches(':focus-visible')) { const r = m.getBoundingClientRect(); pon(m.dataset.tip, r.left, r.bottom - 10); } });
  addEventListener('focusout', () => tip.hidden = true); addEventListener('scroll', () => tip.hidden = true, true); }
