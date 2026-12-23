// Documentos descargables: una lista de bloques [tipo, contenido] que se convierte en Word (.docx) o en página para imprimir y guardar en PDF.
// Tipos: h1, h2, p, li, nota y tab (contenido = [cabeceras, filas]). El texto admite **negrita** y [enlace](https://…)
const WEB = 'https://calls.ullswaterinvestments.com/cascade-board/';
const xml = s => String(s).replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const trozos = s => String(s).split(/(\*\*[^*]+\*\*|\[[^\]\n]+\]\(https?:\/\/[^\s)]+\))/).filter(Boolean).map(t => {
  const n = t.match(/^\*\*([^*]+)\*\*$/), l = t.match(/^\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)$/);
  return n ? { t: n[1].replace(/\[([^\]\n]+)\]\(https?:[^\s)]+\)/g, '$1'), b: 1 } : l ? { t: l[1].replace(/\*\*/g, ''), u: l[2] } : { t };
});
const nombreArchivo = s => plano(s).replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '').slice(0, 70) || 'documento';

// ZIP sin compresión, suficiente para un .docx
const CRC = Array.from({ length: 256 }, (_, n) => { let c = n; for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1; return c >>> 0; });
function zip(archivos) {
  const enc = new TextEncoder(), partes = [], indice = []; let pos = 0;
  for (const [nombre, texto] of archivos) {
    const n = enc.encode(nombre), d = enc.encode(texto); let c = ~0; for (const b of d) c = CRC[(c ^ b) & 255] ^ (c >>> 8); c = ~c >>> 0;
    const cab = (firma, extra) => { const v = new DataView(new ArrayBuffer(extra ? 46 : 30)); let o = 0; const p = (x, k) => { k === 2 ? v.setUint16(o, x, true) : v.setUint32(o, x, true); o += k; };
      p(firma, 4); if (extra) p(20, 2); p(20, 2); p(0x800, 2); p(0, 2); p(0, 2); p(0x5b96, 2); p(c, 4); p(d.length, 4); p(d.length, 4); p(n.length, 2); p(0, 2); if (extra) { p(0, 2); p(0, 2); p(0, 2); p(0, 4); p(pos, 4); } return new Uint8Array(v.buffer); };
    indice.push(cab(0x02014b50, true), n); const l = cab(0x04034b50); partes.push(l, n, d); pos += l.length + n.length + d.length;
  }
  const tam = indice.reduce((t, x) => t + x.length, 0), f = new DataView(new ArrayBuffer(22));
  f.setUint32(0, 0x06054b50, true); f.setUint16(8, archivos.length, true); f.setUint16(10, archivos.length, true); f.setUint32(12, tam, true); f.setUint32(16, pos, true);
  return new Blob([...partes, ...indice, new Uint8Array(f.buffer)], { type: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document' });
}
function docx(bloques) {
  const enlaces = [], W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"', R = 'http://schemas.openxmlformats.org/officeDocument/2006/relationships';
  const r = (t, pr = '') => `<w:r>${pr ? `<w:rPr>${pr}</w:rPr>` : ''}<w:t xml:space="preserve">${xml(t)}</w:t></w:r>`;
  const runs = (s, pr = '') => trozos(s).map(x => x.u ? (enlaces.push(x.u), `<w:hyperlink r:id="e${enlaces.length}">${r(x.t, '<w:color w:val="13807A"/><w:u w:val="single"/>')}</w:hyperlink>`) : r(x.t, (x.b ? '<w:b/>' : '') + pr)).join('');
  const par = (est, s, pr) => `<w:p><w:pPr><w:pStyle w:val="${est}"/></w:pPr>${runs(s, pr)}</w:p>`;
  const tabla = ([h, f]) => { const n = h.length, a = Math.floor(9638 / n), celda = (s, cab) => `<w:tc><w:tcPr><w:tcW w:w="${a}" w:type="dxa"/>${cab ? '<w:shd w:val="clear" w:color="auto" w:fill="0B2545"/>' : ''}</w:tcPr>${par('Celda', s, cab ? '<w:b/><w:color w:val="FFFFFF"/>' : '')}</w:tc>`;
    return `<w:tbl><w:tblPr><w:tblW w:w="${a * n}" w:type="dxa"/><w:tblBorders>${['top', 'bottom', 'insideH'].map(b => `<w:${b} w:val="single" w:sz="4" w:space="0" w:color="D5DAE1"/>`).join('')}</w:tblBorders><w:tblLayout w:type="fixed"/><w:tblCellMar><w:left w:w="100" w:type="dxa"/><w:right w:w="100" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>${`<w:gridCol w:w="${a}"/>`.repeat(n)}</w:tblGrid><w:tr><w:trPr><w:cantSplit/><w:tblHeader/></w:trPr>${h.map(x => celda(x, true)).join('')}</w:tr>${f.map(c => `<w:tr><w:trPr><w:cantSplit/></w:trPr>${h.map((_, i) => celda(c[i] ?? '')).join('')}</w:tr>`).join('')}</w:tbl><w:p><w:pPr><w:pStyle w:val="Hueco"/></w:pPr></w:p>`; };
  const E = { h1: 'Title', h2: 'Heading1', p: 'Normal', li: 'Lista', nota: 'Nota' }, cuerpo = bloques.map(([t, x]) => t === 'tab' ? tabla(x) : par(E[t], x)).join('');
  const est = (id, nombre, p, c, base = 'Normal') => `<w:style w:type="paragraph" ${id === 'Normal' ? 'w:default="1" ' : ''}w:styleId="${id}"><w:name w:val="${nombre}"/>${id === 'Normal' ? '' : `<w:basedOn w:val="${base}"/>`}<w:qFormat/><w:pPr>${p}</w:pPr><w:rPr>${c}</w:rPr></w:style>`;
  const col = (c, t, b) => `${b ? '<w:b/>' : ''}<w:color w:val="${c}"/><w:sz w:val="${t}"/>`;
  const X = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>', T = 'application/vnd.openxmlformats-officedocument.wordprocessingml.';
  return zip([
    ['[Content_Types].xml', `${X}<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>${[['document', 'document.main'], ['styles', 'styles'], ['numbering', 'numbering'], ['footer1', 'footer']].map(([a, b]) => `<Override PartName="/word/${a}.xml" ContentType="${T}${b}+xml"/>`).join('')}</Types>`],
    ['_rels/.rels', `${X}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="r1" Type="${R}/officeDocument" Target="word/document.xml"/></Relationships>`],
    ['word/document.xml', `${X}<w:document ${W}><w:body>${cuerpo}<w:sectPr><w:footerReference w:type="default" r:id="pie"/><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1134" w:right="1134" w:bottom="1134" w:left="1134" w:header="567" w:footer="567" w:gutter="0"/></w:sectPr></w:body></w:document>`],
    ['word/_rels/document.xml.rels', `${X}<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">${[['est', 'styles'], ['num', 'numbering'], ['pie', 'footer', 'footer1']].map(([i, t, a]) => `<Relationship Id="${i}" Type="${R}/${t}" Target="${a || t}.xml"/>`).join('')}${enlaces.map((u, i) => `<Relationship Id="e${i + 1}" Type="${R}/hyperlink" Target="${xml(u)}" TargetMode="External"/>`).join('')}</Relationships>`],
    ['word/styles.xml', `${X}<w:styles ${W}><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri" w:eastAsia="Calibri"/><w:sz w:val="22"/><w:lang w:val="es-ES"/></w:rPr></w:rPrDefault></w:docDefaults>${est('Normal', 'Normal', '<w:spacing w:after="120" w:line="271" w:lineRule="auto"/>', '')}${est('Title', 'Title', '<w:pBdr><w:bottom w:val="single" w:sz="12" w:space="6" w:color="B8912F"/></w:pBdr><w:spacing w:after="240" w:line="240" w:lineRule="auto"/>', col('0B2545', 44, 1))}${est('Heading1', 'heading 1', '<w:keepNext/><w:spacing w:before="280" w:after="100"/><w:outlineLvl w:val="0"/>', col('13807A', 28, 1))}${est('Lista', 'List Bullet', '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr><w:spacing w:after="60"/>', '')}${est('Nota', 'Nota', '<w:spacing w:before="60"/>', '<w:i/>' + col('5A6472', 19))}${est('Celda', 'Celda', '<w:spacing w:before="50" w:after="50" w:line="252" w:lineRule="auto"/>', '<w:sz w:val="20"/>')}${est('Hueco', 'Hueco', '<w:spacing w:after="0" w:line="160" w:lineRule="exact"/>', '<w:sz w:val="8"/>')}</w:styles>`],
    ['word/numbering.xml', `${X}<w:numbering ${W}><w:abstractNum w:abstractNumId="0"><w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/><w:pPr><w:ind w:left="340" w:hanging="227"/></w:pPr><w:rPr><w:color w:val="B8912F"/></w:rPr></w:lvl></w:abstractNum><w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>`],
    ['word/footer1.xml', `${X}<w:ftr ${W}><w:p><w:pPr><w:pStyle w:val="Nota"/><w:tabs><w:tab w:val="right" w:pos="9638"/></w:tabs></w:pPr>${r('Ullswater Investments · Cascade Funding Intelligence Board')}<w:r><w:tab/></w:r><w:r><w:fldChar w:fldCharType="begin"/></w:r><w:r><w:instrText xml:space="preserve"> PAGE </w:instrText></w:r><w:r><w:fldChar w:fldCharType="separate"/></w:r>${r('1')}<w:r><w:fldChar w:fldCharType="end"/></w:r></w:p></w:ftr>`]
  ]);
}
function bajaWord(bloques, nombre) {
  const a = document.createElement('a'); a.href = URL.createObjectURL(docx(bloques)); a.download = nombreArchivo(nombre) + '.docx'; document.body.append(a); a.click(); a.remove(); setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}
function paginaDoc(bloques) {
  const x = s => trozos(s).map(y => y.u ? `<a href="${esc(y.u)}">${esc(y.t)}</a>` : y.b ? `<b>${esc(y.t)}</b>` : esc(y.t)).join('');
  return bloques.map(([t, c]) => t === 'tab' ? `<table><thead><tr>${c[0].map(h => `<th>${x(h)}</th>`).join('')}</tr></thead><tbody>${c[1].map(f => `<tr>${c[0].map((_, i) => `<td>${x(f[i] ?? '')}</td>`).join('')}</tr>`).join('')}</tbody></table>` : t === 'li' ? `<p class="vi">${x(c)}</p>` : t === 'nota' ? `<p class="no">${x(c)}</p>` : `<${t}>${x(c)}</${t}>`).join('');
}
function imprime(bloques, nombre) {
  let z = document.getElementById('imp'); if (!z) { z = document.createElement('div'); z.id = 'imp'; document.body.append(z); }
  z.innerHTML = paginaDoc(bloques) + '<p class="no">Ullswater Investments · Cascade Funding Intelligence Board · ' + WEB.replace('https://', '') + '</p>';
  const t = document.title, c = document.documentElement.classList; document.title = nombreArchivo(nombre); c.add('imprime');
  addEventListener('afterprint', () => { c.remove('imprime'); document.title = t; }, { once: true });
  (document.fonts?.ready || Promise.resolve()).then(() => print());
}
// Texto del asesor (títulos con #, listas con -) convertido en bloques
function bloquesDeTexto(t) {
  const o = []; let p = [];
  const cierra = () => { if (p.length) o.push(['p', p.join(' ')]); p = []; };
  for (const l of String(t).split('\n').map(x => x.trim())) {
    const h = l.match(/^(#{1,6})\s+(.+)$/), v = l.match(/^(?:[-*•]|\d+[.)])\s+(.+)$/);
    if (!l || /^-{3,}$/.test(l)) cierra(); else if (h) { cierra(); o.push([h[1].length === 1 ? 'h1' : 'h2', h[2].replace(/\*\*/g, '')]); } else if (v) { cierra(); o.push(['li', /^\d/.test(l) ? l : v[1]]); } else p.push(l);
  }
  cierra(); return o;
}
// Ficha completa de una convocatoria, con los mismos datos que sus diez pestañas
function bloquesDeFicha(f) {
  const s = x => String(x).replace(/\s*(\[F\d+\])+/g, ''), n = o => o.map(r => r.map(s)), L = a => a.map(x => ['li', s(x)]), P = a => [].concat(a).map(x => ['p', s(x)]), q = dias(HOY, D(f.cierra)), m = f.dinero, t = f.retos.trl, u = f.ull;
  return [['h1', `${f.acr}: ${f.corto}`], ['nota', `Ficha de convocatoria. ${f.prog}. Grupo ${f.grupo}, ${GR[f.grupo].toLowerCase()}. ${estado(f)}. Descargada el ${fd(HOY)}; datos consultados el 22 de diciembre de 2026.`], ...P(f.tesis),
    ...(f.nuevo ? [['p', `**El portal europeo indica ahora otro cierre: ${fd(D(f.cierra))}.** Los textos describen el plazo anterior, del ${fd(D(f.antes))}.`]] : []), ...(f.retirada ? [['p', '**Esta convocatoria ya no figura en el portal europeo.** Consulte en la web del organizador si sigue abierta.']] : []),
    ['h2', 'Resumen'], ['tab', [['Dato', 'Valor', 'Detalle'], n(f.kpi.map(k => { const v = kpiVivo(f, k); return [v[1], `**${v[0]}**`, v[2]]; }))]], ...P(f.esencial), ['p', `**Para quién es.** ${s(f.para)}`],
    ['tab', [['Datos clave', ''], n([['Convocatoria', f.nombre], ['Cierre', f.cierre_txt], ['Tiempo restante', q < 0 ? 'Plazo cerrado' : q === 1 ? '1 día' : `${q} días`], ['Modelo', f.modelo], ['Duración', f.dur], ['Topic', f.topic], ['Acuerdo de subvención', f.ga]])]],
    ['h2', 'Proyecto de origen'], ['p', `**${s(f.proy)}.**`], ...P(f.origen.p), ['tab', [['Quién', 'Importe', 'Qué hace'], n(f.origen.flujo)]], ['p', '**Objetivos generales**'], ...L(f.origen.og), ['p', '**Objetivos técnicos**'], ...L(f.origen.ot), ['tab', [['Dato', 'Valor'], n(f.origen.datos)]],
    ['h2', 'Retos'], ...P(f.retos.p), ['tab', [['Reto', 'Respuesta del proyecto', 'Lo que pide la convocatoria'], n(f.retos.x)]], ...(t ? [['p', `**Madurez tecnológica.** Entrada: TRL ${[...new Set(t[0])].join(' a ')}${t[1] ? `. Llegada: TRL ${[...new Set(t[1])].join(' a ')}` : ''}.`]] : []), ...P(f.retos.l),
    ['h2', 'Qué financia'], ...P(f.fin.p), ['tab', [['Línea', 'Detalle', 'Tipo'], n(f.fin.x)]], ['p', `**${s(f.fin.h)}**`], ...L(f.fin.u), ...P(f.fin.l),
    ['h2', 'Quién puede participar'], ...P(f.quien.p), ['p', '**Puede participar**'], ...L(f.quien.si), ['p', '**Queda fuera**'], ...L(f.quien.no), ['p', `**${s(f.quien.dec[0])}**`], ['li', `Sí: ${s(f.quien.dec[1])}`], ['li', `No: ${s(f.quien.dec[2])}`], ['tab', [['Elemento', 'Regla', 'Qué implica'], n(f.quien.tab)]],
    ['h2', 'Dinero'], ...P(m.p), ['tab', [[m.bt, 'Importe'], m.b.map(([a, b]) => [s(a), nf(b) + ' €'])]], ['tab', [[m.at, 'Porcentaje'], m.a.map(([a, b]) => [s(b), pct(a)])]], ['tab', [['Concepto', 'Tratamiento'], n(m.g)]], ...P(m.l),
    ['h2', 'Plazos'], ...P(f.cal.p), ['tab', [['Fecha', 'Hito'], f.cal.h.map(([a, b]) => [fd(D(a)), s(b)])]], ...P(f.cal.l),
    ['h2', 'Solicitud'], ...P(f.sol.p), ['tab', [['Paso', 'Qué hacer', 'Cuándo'], n(f.sol.x)]], ['p', '**Documentos**'], ...L(f.sol.docs), ['p', '**Consejos prácticos**'], ...L(f.sol.tips),
    ['h2', 'Evaluación'], ...P(f.eva.p), ...(f.eva.b ? [['tab', [[f.eva.bt, 'Peso'], f.eva.b.map(([a, b]) => [s(a), nf(b, 1)])]]] : []), ['tab', [['Umbral', 'Qué significa'], n(f.eva.um)]], ['tab', [['Criterio', 'Qué mira el evaluador', 'Qué recomendamos aportar'], n(f.eva.c)]],
    ['h2', 'Valoración de Ullswater'], ...P(u.p), ['tab', [['Criterio', 'Nota de 1 a 5', 'Motivo'], n(u.s)]], ['p', `**Suma: ${total(f)} de 25.** Es un análisis propio, no una nota oficial.`], ['tab', [['Riesgo', 'Nivel', 'Cómo mitigarlo'], n(u.r)]], ['p', '**Plan de acción**'], ...u.a.map(([a, b]) => ['li', `**${s(a)}:** ${s(b)}`]),
    ['h2', 'Por verificar'], ...L(u.v.length ? u.v : ['Nada pendiente a 23 de diciembre de 2026.']), ['h2', 'Fuentes'], ...f.fuentes.map(([a, b]) => ['li', /^https?:\/\/[^\s)]+$/.test(b) ? `[${a.replace(/[[\]]/g, '')}](${b})` : a]), ['nota', 'La guía oficial de la convocatoria prevalece sobre esta ficha.']];
}
