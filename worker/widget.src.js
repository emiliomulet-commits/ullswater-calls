/* "Asistente de ayudas" chat widget for the Ullswater network. Served by the Worker at /widget.js.
   Embed: <script src="https://api.ullswaterinvestments.com/widget.js" defer data-site="www"></script>
   data-site: www | calls | tenders | news | events | project | erasmus-youth, cascade-board (their own advisors: name, greeting and questions below) (suggested questions); language from a /es/, /it/ or /pt/ path or <html lang> (es, it, pt; anything else is English).
   No backtick strings or dollar-brace sequences in this file: it is embedded in the Worker as String.raw. */
(function () {
  if (window.__uaaLoaded) return; window.__uaaLoaded = 1;
  var me = document.currentScript || document.querySelector('script[src*="widget.js"]');
  var API = me ? me.src.replace(/\/widget\.js.*$/, '') : '';
  var site = (me && me.getAttribute('data-site')) || (/calls\./.test(location.host) ? 'calls' : /tenders\.|tenders-preview\./.test(location.host) ? 'tenders' : /news\./.test(location.host) ? 'news' : /events\./.test(location.host) ? 'events' : /^www\.|^ullswater/.test(location.host) ? 'www' : 'project');
  var hl = (document.documentElement.lang || '').slice(0, 2).toLowerCase(), pm = location.pathname.match(/^\/(es|it|pt)(\/|$)/);
  var lang = pm ? pm[1] : (['es', 'it', 'pt'].indexOf(hl) >= 0 ? hl : 'en');
  var BOOK = 'https://outlook.office.com/bookwithme/user/e458fce3fc324c73bf552650547cf141@ullswaterinvestments.com/meetingtype/nBIRMB9DAUGZ7TZQg15B-A2?anonymous';
  var T = {
    en: { name: 'Funding Assistant', open: 'Ask about funding', ai: 'You are chatting with an AI assistant.', ph: 'Your question…', send: 'Send', expert: 'Talk to an expert',
      hi: 'Hi! I can help you with EU calls, public tenders across Europe, grants in Spain, our services, news and events. What are you looking for?',
      foot: 'AI answers can be wrong: always check the official source. Questions and answers are stored anonymously for 12 months to improve the service; do not include personal data.',
      privacy: 'Privacy', srcs: 'Sources', rel: 'Related topics', fresh: 'New conversation', think: 'Thinking', prep: 'Preparing the answer', busy: 'The assistant is busy. Please try again.', cut: 'The answer was interrupted. Please try again.', close: 'Close', mn: 'Minimise', unmn: 'Restore', mx: 'Maximise', unmx: 'Restore size', nt: 'Open in a new tab', drag: 'Drag to move. Arrow keys move it; Shift + arrows change its size. Double-click to maximise.',
      q: { www: ['Which of your services fits a startup looking for EU funding?', 'How do you help with a Horizon Europe proposal?', 'Which European projects are open to new partners?'],
           calls: ['RIA calls in Cluster 4 on AI closing before April 2027', 'Calls open to SMEs on clean energy', 'EIC calls for deep-tech startups'],
           tenders: ['IT services tenders of the EU institutions', 'Public tenders in Spain closing this month', 'Consulting tenders in France and Belgium'],
           tender: ['Explain this tender in plain words', 'Can an SME bid for this tender?', 'How can you help me bid for this tender?'],
           call: ['Explain this call in plain words', 'Can SMEs apply to this call?', 'Similar calls with a later deadline'],
           news: ['What are the latest EU funding news?', 'News about funding in Spain this month', 'What changes in the next EU budget (2028-2034)?'],
           article: ['Explain this news and what it means for a company', 'Which open calls are related to this?', 'What are the latest EU funding news?'],
           events: ['Which tender events are coming up?', 'Which info days are coming up this month?', 'Brokerage events to find consortium partners', 'Is there a webinar on writing a proposal?'],
           event: ['Is this event worth attending for my organisation?', 'Which calls does this event cover?', 'Other events on the same programme'],
           project: ['What is this project about?', 'How can my organisation join the consortium?', 'Which other projects does Ullswater run?'] } },
    es: { name: 'Asistente de ayudas', open: 'Pregunta por ayudas', ai: 'Estás hablando con un asistente de IA.', ph: 'Tu pregunta…', send: 'Enviar', expert: 'Hablar con un experto',
      hi: '¡Hola! Te ayudo con convocatorias europeas, licitaciones públicas de toda Europa, ayudas en España, nuestros servicios, noticias y eventos. ¿Qué estás buscando?',
      foot: 'Las respuestas de la IA pueden contener errores: comprueba siempre la fuente oficial. Las preguntas y respuestas se guardan de forma anónima 12 meses para mejorar el servicio; no incluyas datos personales.',
      privacy: 'Privacidad', srcs: 'Fuentes', rel: 'Temas relacionados', fresh: 'Nueva conversación', think: 'Pensando', prep: 'Preparando la respuesta', busy: 'El asistente está ocupado. Inténtalo de nuevo.', cut: 'La respuesta se interrumpió. Inténtalo de nuevo.', close: 'Cerrar', mn: 'Minimizar', unmn: 'Restaurar', mx: 'Maximizar', unmx: 'Tamaño normal', nt: 'Abrir en una pestaña nueva', drag: 'Arrastra para moverla. Con las flechas también se mueve; Mayús + flechas cambia el tamaño. Doble clic para maximizar.',
      q: { www: ['Ayudas abiertas para pymes en mi comunidad', '¿Qué servicio vuestro encaja con una startup que busca fondos europeos?', '¿Qué proyectos europeos admiten nuevos socios?'],
           calls: ['Convocatorias RIA del Clúster 4 sobre IA que cierran antes de abril de 2027', 'Convocatorias abiertas a pymes sobre energía limpia', 'Convocatorias del EIC para startups deep-tech'],
           tenders: ['Licitaciones de servicios TI de las instituciones de la UE', 'Licitaciones públicas en España que cierran este mes', 'Licitaciones de consultoría en Francia y Bélgica'],
           tender: ['Explícame esta licitación en palabras sencillas', '¿Puede presentarse una pyme a esta licitación?', '¿Cómo me ayudáis a presentar una oferta?'],
           call: ['Explícame esta convocatoria en palabras sencillas', '¿Pueden presentarse pymes a esta convocatoria?', 'Convocatorias parecidas con plazo más tarde'],
           news: ['¿Cuáles son las últimas noticias de financiación europea?', 'Noticias de ayudas en España este mes', '¿Qué cambia en el próximo presupuesto de la UE (2028-2034)?'],
           article: ['Explícame esta noticia y qué supone para una empresa', '¿Qué convocatorias abiertas tienen relación con esto?', '¿Cuáles son las últimas noticias de financiación europea?'],
           events: ['¿Qué citas de tenders hay próximamente?', '¿Qué jornadas informativas hay este mes?', 'Eventos de brokerage para encontrar socios', '¿Hay algún webinar sobre cómo escribir una propuesta?'],
           event: ['¿Merece la pena este evento para mi organización?', '¿Qué convocatorias cubre este evento?', 'Otros eventos del mismo programa'],
           project: ['¿De qué trata este proyecto?', '¿Cómo puede mi organización unirse al consorcio?', '¿Qué otros proyectos tiene Ullswater?'] } },
    it: { name: 'Assistente finanziamenti', open: 'Chiedi sui finanziamenti', ai: 'Stai parlando con un assistente di IA.', ph: 'La tua domanda…', send: 'Invia', expert: 'Parla con un esperto',
      hi: 'Ciao! Ti aiuto con i bandi europei, le gare pubbliche in tutta Europa, i nostri servizi, le notizie e gli eventi. Che cosa stai cercando?',
      foot: "Le risposte dell'IA possono contenere errori: verifica sempre la fonte ufficiale. Domande e risposte vengono conservate in forma anonima per 12 mesi per migliorare il servizio; non inserire dati personali.",
      privacy: 'Privacy', srcs: 'Fonti', rel: 'Argomenti correlati', fresh: 'Nuova conversazione', think: 'Sto pensando', prep: 'Preparo la risposta', busy: "L'assistente è occupato. Riprova.", cut: 'La risposta si è interrotta. Riprova.', close: 'Chiudi', mn: 'Riduci', unmn: 'Ripristina', mx: 'Ingrandisci', unmx: 'Dimensione normale', nt: 'Apri in una nuova scheda', drag: 'Trascina per spostarla. Anche le frecce la spostano; Maiusc + frecce cambia la dimensione. Doppio clic per ingrandire.',
      q: { www: ['Quale vostro servizio è adatto a una startup che cerca fondi europei?', 'Come aiutate con una proposta Horizon Europe?', 'Quali progetti europei accettano nuovi partner?'],
           calls: ['Bandi RIA del Cluster 4 sull\u2019IA che chiudono prima di aprile 2027', 'Bandi aperti alle PMI sull\u2019energia pulita', 'Bandi EIC per startup deep-tech'],
           tenders: ['Gare di servizi IT delle istituzioni UE', 'Gare pubbliche in Italia che chiudono questo mese', 'Gare di consulenza in Francia e Belgio'],
           tender: ['Spiegami questa gara in parole semplici', 'Una PMI può partecipare a questa gara?', 'Come mi aiutate a presentare un\u2019offerta?'],
           call: ['Spiegami questo bando in parole semplici', 'Le PMI possono partecipare a questo bando?', 'Bandi simili con scadenza più avanti'],
           news: ['Quali sono le ultime notizie sui finanziamenti UE?', 'Notizie sui fondi europei di questo mese', 'Cosa cambia nel prossimo bilancio UE (2028-2034)?'],
           article: ['Spiegami questa notizia e cosa significa per un\u2019impresa', 'Quali bandi aperti sono collegati a questo?', 'Quali sono le ultime notizie sui finanziamenti UE?'],
           events: ['Quali eventi sugli appalti sono in arrivo?', 'Quali info day ci sono questo mese?', 'Eventi di brokerage per trovare partner', 'C\u2019è un webinar su come scrivere una proposta?'],
           event: ['Vale la pena partecipare a questo evento?', 'Quali bandi copre questo evento?', 'Altri eventi dello stesso programma'],
           project: ['Di cosa tratta questo progetto?', 'Come può la mia organizzazione entrare nel consorzio?', 'Quali altri progetti gestisce Ullswater?'] } },
    pt: { name: 'Assistente de financiamento', open: 'Pergunte sobre financiamento', ai: 'Está a falar com um assistente de IA.', ph: 'A sua pergunta…', send: 'Enviar', expert: 'Falar com um especialista',
      hi: 'Olá! Ajudo-o com concursos europeus, concursos públicos em toda a Europa, Interreg Espanha-Portugal, os nossos serviços, notícias e eventos. O que procura?',
      foot: 'As respostas da IA podem conter erros: confirme sempre a fonte oficial. As perguntas e respostas são guardadas de forma anónima durante 12 meses para melhorar o serviço; não inclua dados pessoais.',
      privacy: 'Privacidade', srcs: 'Fontes', rel: 'Temas relacionados', fresh: 'Nova conversa', think: 'A pensar', prep: 'A preparar a resposta', busy: 'O assistente está ocupado. Tente novamente.', cut: 'A resposta foi interrompida. Tente novamente.', close: 'Fechar', mn: 'Minimizar', unmn: 'Restaurar', mx: 'Maximizar', unmx: 'Tamanho normal', nt: 'Abrir num novo separador', drag: 'Arraste para mover. As setas também a movem; Shift + setas muda o tamanho. Duplo clique para maximizar.',
      q: { www: ['Que serviço vosso se adequa a uma startup que procura fundos europeus?', 'Como ajudam numa candidatura ao Horizonte Europa?', 'Como funciona o Interreg Espanha-Portugal?'],
           calls: ['Concursos RIA do Cluster 4 sobre IA que encerram antes de abril de 2027', 'Concursos abertos a PME sobre energia limpa', 'Concursos do EIC para startups deep-tech'],
           tenders: ['Concursos de serviços de TI das instituições da UE', 'Concursos públicos em Portugal que encerram este mês', 'Concursos de consultoria em Espanha e França'],
           tender: ['Explique-me este concurso em palavras simples', 'Uma PME pode concorrer a este concurso?', 'Como me ajudam a apresentar uma proposta?'],
           call: ['Explique-me este concurso em palavras simples', 'As PME podem candidatar-se a este concurso?', 'Concursos semelhantes com prazo mais tarde'],
           news: ['Quais são as últimas notícias de financiamento da UE?', 'Notícias sobre fundos europeus este mês', 'O que muda no próximo orçamento da UE (2028-2034)?'],
           article: ['Explique-me esta notícia e o que significa para uma empresa', 'Que concursos abertos estão relacionados?', 'Quais são as últimas notícias de financiamento da UE?'],
           events: ['Que eventos sobre concursos públicos há em breve?', 'Que dias de informação há este mês?', 'Eventos de brokerage para encontrar parceiros', 'Há algum webinar sobre como escrever uma candidatura?'],
           event: ['Vale a pena participar neste evento?', 'Que concursos abrange este evento?', 'Outros eventos do mesmo programa'],
           project: ['De que trata este projeto?', 'Como pode a minha organização entrar no consórcio?', 'Que outros projetos gere a Ullswater?'] } }
  }[lang];
  // Erasmus+ Youth pages: the widget is the "Asesor Erasmus+ Juventud" (the Worker answers from the Erasmus+ Youth knowledge base)
  if (site === 'erasmus-youth') {
    var YA = { es: { name: 'Asesor Erasmus+ Juventud', open: 'Asesor virtual', ai: 'Asesor virtual con IA.',
        hi: '¡Hola! Soy el asesor virtual de Ullswater en Erasmus+ Juventud. Conozco las seis convocatorias de 2027, quién puede presentarse, cómo formar el consorcio, cómo se puntúa y qué proyectos han ganado antes. ¿Por dónde empezamos?',
        q: ['¿Qué convocatoria nos encaja mejor?', '¿Qué consorcio necesitamos para European Youth Together?', '¿Cómo se puntúa una propuesta?', '¿Qué hay que hacer antes del 2 de marzo?'] },
      en: { name: 'Erasmus+ Youth Advisor', open: 'Virtual advisor', ai: 'AI virtual advisor.',
        hi: 'Hello! I am the Ullswater virtual advisor for Erasmus+ Youth. I know the six 2027 calls, who can apply, how to build the consortium, how proposals are scored and which projects won before. Where shall we start?',
        q: ['Which call fits us best?', 'Which consortium does European Youth Together need?', 'How is a proposal scored?', 'What must we do before 2 March?'] } }[lang === 'es' ? 'es' : 'en'];
    T.name = YA.name; T.open = YA.open; T.ai = YA.ai; T.hi = YA.hi; T.q[site] = YA.q;
  }
  // Cascade Funding Intelligence Board: the widget is its "Asesor virtual". The page adds what is on screen to each question
  // (window.UAA_PAGE returns {ficha, profile, questions}) and its download buttons (event «uaa-answer» after each answer).
  if (site === 'cascade-board') {
    T.name = 'Asesor virtual'; T.open = 'Asesor virtual'; T.ai = 'Está hablando con un asesor de IA.'; T.ph = 'Pregunte o pida un documento…';
    T.hi = 'Hola. Conozco las 94 fichas del panel. Puedo explicarle una convocatoria, ver si su organización encaja, ayudarle a preparar la propuesta o redactar un análisis que podrá descargar en Word o PDF.';
    T.busy = 'El asesor está ocupado. Inténtelo de nuevo.'; T.cut = 'La respuesta se interrumpió. Inténtelo de nuevo.'; T.rel = 'Para seguir';
    T.foot = 'La IA puede equivocarse: compruebe siempre la guía oficial. Las preguntas y respuestas se guardan de forma anónima 12 meses; no incluya datos personales ni confidenciales.';
    T.q[site] = ['¿Qué ayudas pagan el 100 % a una pyme?', '¿Qué cierra antes del 31 de enero?', '¿Cómo se prepara una propuesta de cascade funding?'];
  }
  function onpage() { var x = null; try { x = window.UAA_PAGE && window.UAA_PAGE(); } catch (e) {} return x || {}; }
  function answered(box, text, stop) { try { document.dispatchEvent(new CustomEvent('uaa-answer', { detail: { box: box, text: text, stop: stop } })); } catch (e) {} }
  // page context (grant pages of /es/ayudas/): {"tipo":"ayuda","id","titulo","sugeridas":[...]} in <script type="application/json" id="uaa-ctx">
  var CTX = null; try { var ce = document.getElementById('uaa-ctx'); if (ce) CTX = JSON.parse(ce.textContent); } catch (e) { CTX = null; }
  if (CTX && CTX.tipo === 'ayuda') T.hi = lang === 'es' ? 'Pregúntame lo que quieras sobre esta ayuda: quién puede pedirla, qué gastos cubre, cuánto puedes recibir o cómo se solicita. Respondo con sus documentos oficiales.'
    : 'Ask me anything about this grant: who can apply, eligible costs, amounts or how to apply. I answer from its official documents.';
  var PRIV = 'https://www.ullswaterinvestments.com/' + (lang === 'en' ? '' : lang + '/') + 'privacy/';
  var css = '#uaa{position:fixed;right:18px;bottom:18px;z-index:2147483000;font:14px/1.5 Inter,system-ui,-apple-system,Segoe UI,sans-serif;color:#1f2937}' +
    '#uaa *{box-sizing:border-box}#uaa-b{background:#233567;color:#fff;border:0;border-radius:999px;padding:12px 18px;font:inherit;font-weight:700;box-shadow:0 6px 20px rgba(0,0,0,.22);cursor:pointer;display:flex;align-items:center;gap:8px}' +
    '#uaa-b:focus-visible,#uaa button:focus-visible,#uaa a:focus-visible,#uaa input:focus-visible{outline:3px solid #c9a646;outline-offset:2px}' +
    '#uaa-p{display:none;width:min(410px,94vw);height:min(620px,80vh);background:#fff;border:1px solid #e5e7eb;border-radius:14px;box-shadow:0 12px 40px rgba(0,0,0,.25);flex-direction:column;overflow:hidden}' +
    '#uaa-p{position:relative}#uaa-h{background:#233567;color:#fff;padding:6px 8px 9px 14px;cursor:move;user-select:none;-webkit-user-select:none;touch-action:none}#uaa-h:focus-visible{outline:3px solid #c9a646;outline-offset:-3px}' +
    '#uaa-h strong{font-size:15px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}#uaa-h small{color:#dfe5f3;font-size:12px}#uaa-h .t,#uaa-h .t2{display:flex;align-items:center;justify-content:space-between;gap:8px}#uaa-h .t2{margin-top:1px}' +
    '#uaa-h .ctl{display:flex;gap:2px;flex-shrink:0}#uaa-h .ctl button{background:none;border:0;color:#fff;width:30px;height:30px;border-radius:6px;cursor:pointer;display:flex;align-items:center;justify-content:center;padding:0}' +
    '#uaa-h .ctl button:hover{background:rgba(255,255,255,.16)}#uaa-h .ctl svg{width:16px;height:16px;stroke:currentColor;fill:none;stroke-width:2;stroke-linecap:round;stroke-linejoin:round}' +
    '.uaa-rz{position:absolute;z-index:3}.uaa-rz[data-d=n]{top:0;left:14px;right:14px;height:6px;cursor:ns-resize}.uaa-rz[data-d=s]{bottom:0;left:14px;right:14px;height:6px;cursor:ns-resize}' +
    '.uaa-rz[data-d=e]{right:0;top:14px;bottom:14px;width:6px;cursor:ew-resize}.uaa-rz[data-d=w]{left:0;top:14px;bottom:14px;width:6px;cursor:ew-resize}' +
    '.uaa-rz[data-d=nw]{left:0;top:0;width:14px;height:14px;cursor:nwse-resize}.uaa-rz[data-d=se]{right:0;bottom:0;width:16px;height:16px;cursor:nwse-resize}.uaa-rz[data-d=ne]{right:0;top:0;width:14px;height:14px;cursor:nesw-resize}.uaa-rz[data-d=sw]{left:0;bottom:0;width:14px;height:14px;cursor:nesw-resize}' +
    '.uaa-rz[data-d=se]:after{content:"";position:absolute;right:3px;bottom:3px;width:8px;height:8px;border-right:2px solid #b6bccb;border-bottom:2px solid #b6bccb}' +
    '#uaa.free #uaa-p,#uaa.drag #uaa-p{transition:none}#uaa.drag,#uaa.drag *{user-select:none;-webkit-user-select:none}' +
    '#uaa.max #uaa-p{position:fixed!important;left:10px!important;top:10px!important;width:calc(100vw - 20px)!important;height:calc(100vh - 20px)!important;height:calc(100dvh - 20px)!important}#uaa.max .uaa-rz{display:none}#uaa.max #uaa-m{font-size:16px}' +
    '#uaa.mini #uaa-p{height:auto!important}#uaa.mini #uaa-m,#uaa.mini #uaa-f,#uaa.mini #uaa-n,#uaa.mini .uaa-rz,#uaa.mini #uaa-h .t2{display:none}#uaa.mini #uaa-h{cursor:pointer;padding-bottom:6px}' +
    '#uaa-e{background:#c9a646;color:#233567;border-radius:999px;padding:3px 10px;font-size:12px;font-weight:700;text-decoration:none;white-space:nowrap;cursor:pointer}' +
    '#uaa-m{flex:1;overflow:auto;padding:12px}#uaa-m .msg{margin-top:8px;border-radius:10px;padding:10px 12px;background:#f5f6f8;overflow-wrap:anywhere}#uaa-m .me{background:#233567;color:#fff;margin-left:34px}' +
    '#uaa-m a{color:#233567}#uaa-m .me a{color:#fff}#uaa-s{display:flex;flex-direction:column;gap:6px;margin-top:10px}#uaa-s button{text-align:left;background:#fff;border:1px solid #d7dbe6;border-radius:10px;padding:8px 10px;font:inherit;font-size:13px;color:#233567;cursor:pointer}' +
    '#uaa-s button:hover{border-color:#233567}.uaa-st{color:#6b7280;font-style:italic;font-size:13px}.uaa-src{margin-top:8px;display:flex;flex-wrap:wrap;gap:4px;align-items:center}.uaa-src small{font-size:11px;color:#6b7280;margin-right:2px}.uaa-src a{font-size:11px;background:#fff;border:1px solid #e5e7eb;border-radius:999px;padding:2px 8px;text-decoration:none;max-width:100%;overflow:hidden;text-overflow:ellipsis;white-space:nowrap}' +
    '#uaa-f{display:flex;gap:6px;padding:10px;border-top:1px solid #e5e7eb}#uaa-i{flex:1;font:inherit;border:1px solid #d7dbe6;border-radius:8px;padding:9px;min-width:0}#uaa-f button{background:#c9a646;color:#233567;border:0;border-radius:8px;padding:0 14px;font:inherit;font-weight:700;cursor:pointer}' +
    '.uaa-sg{margin-top:10px}.uaa-sg small{display:block;color:#6b7280;font-size:11px;margin-bottom:4px}.uaa-sg button{background:#fff;border:1px solid #c9a646;border-radius:999px;padding:5px 11px;margin:0 6px 6px 0;font:inherit;font-size:12.5px;color:#233567;cursor:pointer;text-align:left}.uaa-sg button:hover{background:#fbf6e6}' +
    '#uaa-n{font-size:11px;color:#6b7280;padding:0 12px 8px}#uaa-n a{color:#6b7280}' +
    '#uaa.wide #uaa-p{width:min(640px,94vw);height:min(780px,86vh)}#uaa.wide #uaa-m{font-size:15px}' +
    '#uaa-p{transition:width .35s ease,height .35s ease}#uaa.big #uaa-p{width:min(533px,96vw);height:min(806px,92vh)}#uaa.big #uaa-m{font-size:15px}' +
    '#uaa.big.wide #uaa-p{width:min(832px,96vw);height:min(1014px,92vh)}#uaa.big.wide #uaa-m{font-size:16px}' +
    '.uaa-wait{font-size:12px;color:#4b5563;margin-top:2px}.uaa-tr{height:8px;border-radius:99px;background:#e3e7f1;overflow:hidden;margin:4px 0 5px}' +
    '.uaa-fi{height:100%;width:0;border-radius:99px;background:repeating-linear-gradient(115deg,#c9a646 0 12px,#d9bb62 12px 24px);background-size:200% 100%;animation:uaas 1s linear infinite;transition:width .4s ease}' +
    '@keyframes uaas{to{background-position:-34px 0}}.uaa-row{display:flex;justify-content:space-between;gap:8px}.uaa-sec{white-space:nowrap;font-variant-numeric:tabular-nums}' +
    '.uaa-cur{display:inline-block;width:.5em;height:1.05em;margin-left:1px;vertical-align:-.15em;background:#233567;animation:uaab 1s steps(1) infinite}@keyframes uaab{50%{opacity:0}}' +
    '@media (prefers-reduced-motion:reduce){#uaa-p{transition:none}.uaa-cur,.uaa-fi{animation:none}}' +
    '#uaa[data-site=erasmus-youth]:not(.o){top:12px;bottom:auto}' +
    '@media (max-width:600px){#uaa{right:10px;bottom:10px}#uaa.o{inset:0}#uaa.o #uaa-p{position:relative!important;left:auto!important;top:auto!important;width:100vw!important;height:100vh!important;height:100dvh!important;border-radius:0}' +
    '#uaa:not(.o) #uaa-b{padding:12px;gap:0;font-size:0}#uaa:not(.o) #uaa-b span{font-size:22px;line-height:1}body{padding-bottom:76px}' +
    '#uaa-mx,.uaa-rz{display:none!important}#uaa-h{cursor:default}#uaa[data-site=erasmus-youth]:not(.o) #uaa-b{padding:9px 13px;gap:6px;font-size:13px}#uaa[data-site=erasmus-youth]:not(.o) #uaa-b span{font-size:15px}#uaa.o.mini{inset:auto 0 0 0}#uaa.o.mini #uaa-p{height:auto!important}#uaa.o.mini #uaa-h{cursor:pointer}}';
  var SV = function (d) { return '<svg viewBox="0 0 24 24" aria-hidden="true">' + d + '</svg>'; };
  var ICO = { mn: SV('<path d="M5 18h14"/>'), mx: SV('<rect x="4" y="4" width="16" height="16" rx="2"/>'), un: SV('<rect x="4" y="9" width="11" height="11" rx="2"/><path d="M9 9V6a2 2 0 0 1 2-2h7a2 2 0 0 1 2 2v7a2 2 0 0 1-2 2h-3"/>'),
    up: SV('<path d="M6 15l6-6 6 6"/>'), nt: SV('<path d="M14 4h6v6"/><path d="M20 4l-9 9"/><path d="M18 14v4a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h4"/>'), x: SV('<path d="M6 6l12 12M18 6L6 18"/>') };
  var st = document.createElement('style'); st.textContent = css; document.head.appendChild(st);
  var w = document.createElement('div'); w.id = 'uaa'; w.setAttribute('data-site', site); // erasmus-youth pages: the button goes at the top, the controls of the video are at the bottom
  w.innerHTML = '<button id="uaa-b" type="button" aria-expanded="false" aria-controls="uaa-p"><span aria-hidden="true">💬</span>' + T.open + '</button>' +
    '<div id="uaa-p" role="dialog" aria-label="' + T.name + '"><div id="uaa-h" tabindex="0" title="' + T.drag + '"><div class="t"><strong>' + T.name + ' <span style="color:#c9a646">· IA</span></strong><span class="ctl">' +
    '<button id="uaa-mn" type="button" title="' + T.mn + '" aria-label="' + T.mn + '">' + ICO.mn + '</button><button id="uaa-mx" type="button" title="' + T.mx + '" aria-label="' + T.mx + '">' + ICO.mx + '</button>' +
    '<button id="uaa-nt" type="button" title="' + T.nt + '" aria-label="' + T.nt + '">' + ICO.nt + '</button><button id="uaa-x" type="button" title="' + T.close + '" aria-label="' + T.close + '">' + ICO.x + '</button></span></div>' +
    '<div class="t2"><small>' + T.ai + '</small><a id="uaa-e" target="_blank" rel="noopener" href="' + BOOK + '">' + T.expert + ' ↗</a></div></div>' +
    '<div id="uaa-m" aria-live="polite"></div><form id="uaa-f"><label for="uaa-i" style="position:absolute;left:-9999px">' + T.ph + '</label><input id="uaa-i" maxlength="1000" autocomplete="off" placeholder="' + T.ph + '"><button type="submit">' + T.send + '</button></form>' +
    '<div id="uaa-n">' + T.foot + ' <a href="' + PRIV + '" target="_blank" rel="noopener">' + T.privacy + '</a></div>' +
    ['n', 's', 'e', 'w', 'ne', 'nw', 'se', 'sw'].map(function (d) { return '<div class="uaa-rz" data-d="' + d + '" aria-hidden="true"></div>'; }).join('') + '</div>';
  if (lang === 'en') w.innerHTML = w.innerHTML.replace('· IA', '· AI');
  document.body.appendChild(w);
  var $ = function (id) { return document.getElementById(id); };
  // Audit item 65: on a page with its own big question box (www home, tenders home), the floating button hides while that box is on screen
  (function () {
    var box = document.getElementById('ai-q') || document.querySelector('.ask input');
    if (!box || !window.IntersectionObserver) return;
    var b = $('uaa-b');
    new IntersectionObserver(function (es) {
      if (!b || w.classList.contains('o')) return;
      b.style.visibility = es[0].isIntersecting ? 'hidden' : '';
    }).observe(box);
  })();
  // «Open in a new tab»: the same page opens in a new tab with #uaa-tab and the chat maximised; the conversation is handed over through localStorage
  var TAB = location.hash === '#uaa-tab';
  if (TAB) {
    try { var hx = JSON.parse(localStorage.getItem('uaa-x') || 'null'); localStorage.removeItem('uaa-x');
      if (hx && Date.now() - hx.t < 120000) { sessionStorage.setItem('uaa-h', JSON.stringify(hx.h || [])); if (hx.s) sessionStorage.setItem('uaa-s', hx.s); } } catch (e) {}
    try { history.replaceState(null, '', location.pathname + location.search); } catch (e) {}
  }
  $('uaa-e').addEventListener('click', function () {
    var lq = '';
    for (var i = H.length - 1; i >= 0; i--) if (H[i] && H[i].role === 'user') { lq = String(H[i].content || '').slice(0, 200); break; }
    this.href = SUPPORT.replace('CALL', encodeURIComponent('Chat ' + SID + (lq ? ' · ' + lq : ''))).replace('PAGE', encodeURIComponent(location.href));
    ev('experto_chat', lq);
  });
  var b = $('uaa-b'), p = $('uaa-p'), m = $('uaa-m'), f = $('uaa-f'), inp = $('uaa-i'), busy = 0, H = [];
  try { H = JSON.parse(sessionStorage.getItem('uaa-h') || '[]'); } catch (e) { H = []; }
  // random code of this conversation (no personal data): groups the questions of one chat in the anonymous log
  var SID = '';
  function newSid() { SID = Math.random().toString(36).slice(2, 10) + Date.now().toString(36).slice(-4); try { sessionStorage.setItem('uaa-s', SID); } catch (e) {} }
  try { SID = sessionStorage.getItem('uaa-s') || ''; } catch (e) {}
  if (!SID) newSid();
  // Audit Dec 2026, items 38 and 66: «Talk to an expert» opens the support request form with this chat's code and the last
  // question (the anonymous questions log in D1 keeps the conversation under the same code) and the click is counted in /evento.
  var SUPPORT = 'https://docs.google.com/forms/d/e/1FAIpQLScK2yCvR62EAVc1pRxGHuv54TqkjV2zV7310pBoPqE0klQ94w/viewform?usp=pp_url&entry.841001766=CALL&entry.2085908736=PAGE';
  function ev(type, ref) {
    try {
      var d = JSON.stringify({ type: type, sid: SID, page: location.href.slice(0, 300), lang: lang, site: site, ref: String(ref || '').slice(0, 200) });
      if (navigator.sendBeacon) navigator.sendBeacon(API + '/evento', new Blob([d], { type: 'text/plain' }));
      else fetch(API + '/evento', { method: 'POST', body: d, keepalive: true });
    } catch (e) {}
  }
  window.UAA_EVENT = ev;
  // Audit item 31: count clicks on any «Book a meeting» link (Outlook booking page) and on «Apply with our support», with the page they came from
  document.addEventListener('click', function (e) {
    var a = e.target && e.target.closest ? e.target.closest('a[href]') : null;
    if (!a || a.id === 'uaa-e') return;
    var h = a.getAttribute('href') || '';
    if (h.indexOf('/bookwithme/') > -1) ev('reunion', (a.textContent || '').trim().slice(0, 60));
    else if (a.classList.contains('help') || a.hasAttribute('data-presentate')) ev('presentate', (a.textContent || '').trim().slice(0, 60));
  }, true);
  function save() { try { sessionStorage.setItem('uaa-h', JSON.stringify(H.slice(-12))); } catch (e) {} }
  var wide = 0, big = 0, topicQ = '';
  // big: the panel grows 30% once the assistant starts answering (easier reading); back to normal size when closed
  var RM = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  // window controls: the visitor can drag the panel by its title bar, resize it from any edge or corner, minimise it to the title bar,
  // maximise it to the whole screen or open it in a new tab. Size and position are kept for the visit (sessionStorage, per tab).
  // On phones (600 px or less) the open chat fills the screen; minimise leaves a bar at the bottom.
  var G = null, mx = 0, mini = 0;   // G: {x, y, w, h} once the visitor moves or resizes the panel; mx: maximised; mini: minimised
  try { var gs = JSON.parse(sessionStorage.getItem('uaa-g') || 'null'); if (gs) { G = gs.g && gs.g.w ? gs.g : null; mx = gs.max ? 1 : 0; } } catch (e) {}
  if (TAB) mx = 1;
  function keep() { try { sessionStorage.setItem('uaa-g', JSON.stringify({ g: G, max: mx })); } catch (e) {} }
  function phone() { return window.matchMedia ? window.matchMedia('(max-width:600px)').matches : window.innerWidth <= 600; }
  function clamp() {
    if (!G) return; var vw = window.innerWidth, vh = window.innerHeight, mw = Math.min(300, vw), mh = Math.min(260, vh);
    G.w = Math.round(Math.max(mw, Math.min(G.w, vw))); G.h = Math.round(Math.max(mh, Math.min(G.h, vh)));
    G.x = Math.round(Math.min(Math.max(G.x, 80 - G.w), vw - 80)); G.y = Math.round(Math.min(Math.max(G.y, 0), vh - 44));
  }
  function place() {
    var s = p.style;
    if (G && !phone()) { clamp(); s.position = 'fixed'; s.left = G.x + 'px'; s.top = G.y + 'px'; s.width = G.w + 'px'; s.height = G.h + 'px'; }
    else { s.position = s.left = s.top = s.width = s.height = ''; }
  }
  function btn(id, ico, t) { var x = $(id); x.innerHTML = ico; x.title = t; x.setAttribute('aria-label', t); }
  function cls() {
    var open = p.style.display === 'flex';
    w.className = (open ? 'o' : '') + (open && wide ? ' wide' : '') + (open && big ? ' big' : '') + (G ? ' free' : '') + (open && mx && !mini ? ' max' : '') + (open && mini ? ' mini' : '');
    place(); btn('uaa-mn', mini ? ICO.up : ICO.mn, mini ? T.unmn : T.mn); btn('uaa-mx', mx && !mini ? ICO.un : ICO.mx, mx && !mini ? T.unmx : T.mx);
  }
  function toggle(open) { if (!open) { big = 0; mini = 0; } p.style.display = open ? 'flex' : 'none'; b.style.display = open ? 'none' : ''; cls(); b.setAttribute('aria-expanded', open ? 'true' : 'false'); if (open) inp.focus(); else b.focus(); }
  function setMini(v) { mini = v ? 1 : 0; if (!mini && G && G.y + G.h > window.innerHeight) G.y = Math.max(0, window.innerHeight - G.h); cls(); if (!mini) { keep(); inp.focus(); } }
  function setMax(v) { mx = v ? 1 : 0; mini = 0; cls(); keep(); }
  b.onclick = function () { toggle(true); }; $('uaa-x').onclick = function () { wide = 0; toggle(false); };
  $('uaa-mn').onclick = function () { setMini(!mini); };
  $('uaa-mx').onclick = function () { setMax(!mx); };
  $('uaa-nt').onclick = function () {
    try { localStorage.setItem('uaa-x', JSON.stringify({ t: Date.now(), h: H.slice(-12), s: SID })); } catch (e) {}
    var nw = window.open(location.pathname + location.search + '#uaa-tab', '_blank');
    if (nw) { wide = 0; toggle(false); }
  };
  // freeze the panel where it is now, so that moving or resizing starts from what the visitor sees
  function own() { if (!G) { var r = p.getBoundingClientRect(); G = { x: r.left, y: r.top, w: r.width, h: r.height }; big = 0; wide = 0; } }
  var hd = $('uaa-h'), drag = null;
  function down(e, d) {
    if (phone() || (e.button !== undefined && e.button !== 0)) return;
    if (!d && e.target.closest && e.target.closest('button,a,input')) return;
    var r = p.getBoundingClientRect();
    drag = { d: d, sx: e.clientX, sy: e.clientY, r: { x: r.left, y: r.top, w: r.width, h: r.height }, moved: 0, id: e.pointerId };
    try { e.target.setPointerCapture(e.pointerId); } catch (_) {}
    if (d) e.preventDefault();
  }
  function move(e) {
    if (!drag || e.pointerId !== drag.id) return;
    var dx = e.clientX - drag.sx, dy = e.clientY - drag.sy, r = drag.r, d = drag.d;
    if (!drag.moved) {
      if (Math.abs(dx) + Math.abs(dy) < 5) return; drag.moved = 1;
      if (!d && (mx || mini)) {   // dragging a maximised or minimised window: it comes back to a normal window under the pointer
        var gw = G ? G.w : Math.min(410, window.innerWidth), gh = G ? G.h : Math.min(620, Math.round(window.innerHeight * 0.8));
        G = { x: mx ? e.clientX - gw / 2 : r.x, y: mx ? e.clientY - 20 : r.y, w: gw, h: gh }; mx = 0; big = 0; wide = 0;
      } else own();
      r = drag.r = { x: G.x, y: G.y, w: G.w, h: G.h }; dx = e.clientX - drag.sx; dy = e.clientY - drag.sy;
      if (!d && mini) { drag.sx = e.clientX; drag.sy = e.clientY; dx = dy = 0; }
    }
    var vw = window.innerWidth, vh = window.innerHeight, mw = Math.min(300, vw), mh = Math.min(260, vh), n = { x: r.x, y: r.y, w: r.w, h: r.h };
    if (!d) { n.x = r.x + dx; n.y = r.y + dy; }
    else {
      if (d.indexOf('e') >= 0) n.w = Math.max(mw, Math.min(r.w + dx, vw - r.x));
      if (d.indexOf('s') >= 0) n.h = Math.max(mh, Math.min(r.h + dy, vh - r.y));
      if (d.indexOf('w') >= 0) { n.w = Math.max(mw, Math.min(r.w - dx, r.x + r.w)); n.x = r.x + r.w - n.w; }
      if (d.indexOf('n') >= 0) { n.h = Math.max(mh, Math.min(r.h - dy, r.y + r.h)); n.y = r.y + r.h - n.h; }
    }
    G = n; cls(); w.className += ' drag';
  }
  function up(e) {
    if (!drag || e.pointerId !== drag.id) return;
    var was = drag; drag = null; cls();
    if (was.moved) keep(); else if (!was.d && mini) setMini(0);   // a click on the minimised bar opens it again
  }
  hd.addEventListener('pointerdown', function (e) { down(e, ''); });
  hd.addEventListener('pointermove', move); hd.addEventListener('pointerup', up); hd.addEventListener('pointercancel', up);
  hd.addEventListener('dblclick', function (e) { if (phone() || (e.target.closest && e.target.closest('button,a'))) return; if (mini) setMini(0); else setMax(!mx); });
  Array.prototype.forEach.call(p.querySelectorAll('.uaa-rz'), function (z) {
    z.addEventListener('pointerdown', function (e) { down(e, z.getAttribute('data-d')); });
    z.addEventListener('pointermove', move); z.addEventListener('pointerup', up); z.addEventListener('pointercancel', up);
  });
  // keyboard: with the title bar focused, arrows move the window and Shift + arrows resize it
  hd.addEventListener('keydown', function (e) {
    var k = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key];
    if (e.target !== hd) return;
    if (e.key === 'Enter' && mini) { e.preventDefault(); setMini(0); return; }
    if (!k || phone() || mx || mini) return; e.preventDefault(); own();
    if (e.shiftKey) { G.w += k[0] * 30; G.h += k[1] * 30; } else { G.x += k[0] * 30; G.y += k[1] * 30; }
    cls(); keep();
  });
  window.addEventListener('resize', function () { if (p.style.display === 'flex') cls(); });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape' && p.style.display === 'flex') toggle(false); });
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }
  function ext(u) { return !/^https?:\/\/([a-z0-9-]+\.)*ullswaterinvestments\.com(\/|$)/i.test(u); }
  function link(u, t) { return '<a href="' + u + '"' + (ext(u) ? ' target="_blank" rel="noopener noreferrer"' : '') + '>' + t + (ext(u) ? ' ↗' : '') + '</a>'; }
  function fmt(s) {
    var L = [];
    return esc(s).replace(/\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\)/g, function (_, t, u) { L.push(link(u, t)); return '\u0000' + (L.length - 1) + '\u0000'; })
      .replace(/^#{1,6}\s*(.+)$/gm, '<strong>$1</strong>').replace(/\*\*([^*\n]+)\*\*/g, '<strong>$1</strong>')
      .replace(/(https?:\/\/[^\s)<\u0000]+[^\s)<.,;:\u0000])/g, function (u) { L.push(link(u, u)); return '\u0000' + (L.length - 1) + '\u0000'; })
      .replace(/\u0000(\d+)\u0000/g, function (_, n) { return L[n]; }).replace(/^[-*] /gm, '• ').replace(/\n{3,}/g, '\n\n').replace(/\n/g, '<br>');
  }
  function add(h, mine) { var d = document.createElement('div'); d.className = 'msg' + (mine ? ' me' : ''); d.innerHTML = h; m.appendChild(d); m.scrollTop = m.scrollHeight; return d; }
  // audit Dec 2026, item 63: chips show the source title (shortened) instead of the bare code; the code stays in the tooltip
  function short(t) { t = String(t || ''); return t.length > 46 ? t.slice(0, 44).replace(/\s+\S*$/, '') + '…' : t; }
  function src(a) { if (!a || !a.length) return ''; return '<div class="uaa-src"><small>' + esc(T.srcs || '') + '</small>' + a.map(function (x) { return '<a href="' + esc(x.url) + '" title="' + esc((x.id ? x.id + ' · ' : '') + (x.title || '')) + '"' + (ext(x.url) ? ' target="_blank" rel="noopener"' : '') + '>' + esc(short(x.title || x.id)) + '</a>'; }).join('') + '</div>'; }
  // follow-up suggestions under the last answer: buttons that ask the question
  function sugg(box, a) {
    if (!a || !a.length) return;
    var s = document.createElement('div'); s.className = 'uaa-sg'; s.innerHTML = '<small>' + esc(T.rel) + '</small>';
    a.slice(0, 3).forEach(function (q) { var x = document.createElement('button'); x.type = 'button'; x.textContent = q; x.onclick = function () { if (busy) return; inp.value = q; ask(); }; s.appendChild(x); });
    box.appendChild(s);
  }
  function intro() {
    add(esc(T.hi));
    var s = document.createElement('div'); s.id = 'uaa-s';
    var path = location.pathname.replace(/^\/es\//, '/'), kind = site === 'calls' && /^\/call\//.test(path) ? 'call' : site === 'tenders' && /^\/(tender|licitacion)\//.test(path) ? 'tender' : site === 'news' && /^\/\d{4}\/\d{2}\/[^/]+/.test(path) ? 'article' : site === 'events' && /^\/events\/[^/]+/.test(path) ? 'event' : site;
    var own = onpage().questions;
    var qs = own && own.length ? own.slice(0, 5) : CTX && CTX.sugeridas && CTX.sugeridas.length ? CTX.sugeridas.slice(0, 4) : (T.q[kind] || T.q[site] || T.q.www);
    qs.forEach(function (q) { var x = document.createElement('button'); x.type = 'button'; x.textContent = q; x.onclick = function () { inp.value = q; s.remove(); ask(); }; s.appendChild(x); });
    m.appendChild(s);
  }
  if (H.length) {
    H.forEach(function (x) { var d = add(x.role === 'user' ? esc(x.content) : fmt(x.content), x.role === 'user'); if (x.role !== 'user') answered(d, x.content); });
    var c = document.createElement('button'); c.type = 'button'; c.textContent = T.fresh;
    c.style.cssText = 'margin-top:8px;background:none;border:0;color:#6b7280;font-size:12px;text-decoration:underline;cursor:pointer';
    c.onclick = function () { H = []; save(); newSid(); m.innerHTML = ''; intro(); }; m.appendChild(c);
  } else intro();
  f.onsubmit = function (e) { e.preventDefault(); ask(); };
  // API for buttons on the page (e.g. «Pregunta a la IA sobre esta ayuda»): UAA.ask(question) opens the chat and asks it
  // UAA.ask(question, {wide: 1, topic: 1}): wide = larger panel (home hero); topic = one of the 20 key topics of the home page (answer may come from the Worker cache)
  window.UAA = { open: function () { toggle(true); }, refresh: function () { if (!H.length && !busy) { m.innerHTML = ''; intro(); } }, ask: function (q, o) { o = o || {}; if (o.wide) wide = 1; toggle(true); inp.value = String(q || '').slice(0, 1000); topicQ = o.topic ? inp.value.trim() : ''; if (!busy) ask(); } };
  var pending = window.UAA_Q || []; window.UAA_Q = { push: function (x) { if (x && x.push) window.UAA.ask(x[0], x[1]); else window.UAA.ask(x); } };
  if (pending.length) setTimeout(function () { window.UAA_Q.push(pending[pending.length - 1]); }, 0);
  else if (TAB) toggle(true);
  function ask() {
    var q = inp.value.trim(); if (!q || busy) return; busy = 1; inp.value = '';
    var sg = $('uaa-s'); if (sg) sg.remove();
    var old = m.querySelectorAll('.uaa-sg'); for (var i = 0; i < old.length; i++) old[i].remove();
    add(esc(q), 1);
    big = 1; cls();
    var box = add(''), body = document.createElement('div'), stx = document.createElement('div'), txt = '', raf = 0, shown = 0, done = null, last = 0;
    // waiting bar: fills quickly at first and then more slowly (never reaches the end on its own), with the seconds elapsed; completes when the answer starts
    stx.className = 'uaa-wait'; stx.setAttribute('role', 'progressbar'); stx.setAttribute('aria-label', T.think);
    stx.innerHTML = '<div class="uaa-tr"><div class="uaa-fi"></div></div><div class="uaa-row"><span class="uaa-lb"></span><span class="uaa-sec">0 s</span></div>';
    box.appendChild(body); box.appendChild(stx);
    var fi = stx.querySelector('.uaa-fi'), lb = stx.querySelector('.uaa-lb'), sec = stx.querySelector('.uaa-sec'), t0 = Date.now(), wt = 0, ht = 0, gone = 0;
    lb.textContent = T.prep;
    function wtick() { var e = (Date.now() - t0) / 1000; fi.style.width = (92 * (1 - Math.exp(-e / 6))).toFixed(1) + '%'; sec.textContent = Math.floor(e) + ' s'; }
    wtick(); wt = setInterval(wtick, 200);
    // typewriter: the received text (txt) is revealed progressively (shown chars), never cutting a link or bold mid-way
    var TOK = /\[[^\]\n]+\]\(https?:\/\/[^\s)]+\)|\*\*[^*\n]+\*\*|https?:\/\/[^\s)<]+/g;
    function cut(n) {
      var t, re = new RegExp(TOK.source, 'g');
      while ((t = re.exec(txt))) { var a = t.index, e = a + t[0].length; if (a >= n) break; if (n < e) return (e < txt.length || done) ? e : a; }
      var sl = txt.slice(0, n), ob = sl.lastIndexOf('['), cb = sl.lastIndexOf(')');
      if (!done && ob > cb && /\[[^\]\n]*(\]\(?[^\s)]*)?$/.test(sl.slice(ob))) return ob;
      if (!done && (sl.split('**').length % 2 === 0)) return sl.lastIndexOf('**');
      return n;
    }
    function paint() {
      raf = 0; var c = shown >= txt.length && done !== null;
      body.innerHTML = fmt(txt.slice(0, shown)) + (c ? '' : '<span class="uaa-cur" aria-hidden="true"></span>'); m.scrollTop = m.scrollHeight;
    }
    function tick(ts) {
      raf = 0; var dt = last ? Math.min(ts - last, 100) : 16; last = ts;
      var back = txt.length - shown, speed = Math.max(0.09, back / 1500);   // ~90 chars/s, faster when far behind
      if (RM) shown = txt.length; else if (back > 0) shown = Math.max(shown, cut(Math.min(txt.length, shown + Math.max(1, Math.round(speed * dt)))));
      paint();
      if (shown < txt.length) raf = requestAnimationFrame(tick); else { last = 0; if (done) end(); }
    }
    function kick() { if (!raf) raf = requestAnimationFrame(tick); }
    function status(s) {
      if (s) { lb.textContent = s; if (gone) { gone = 0; clearTimeout(ht); stx.style.display = ''; wtick(); wt = setInterval(wtick, 200); } }
      else if (!gone) { gone = 1; clearInterval(wt); fi.style.width = '100%'; ht = setTimeout(function () { stx.style.display = 'none'; }, 450); }
      m.scrollTop = m.scrollHeight;
    }
    function end() { var d = done; done = 0; if (!d) return; busy = 0; shown = txt.length; paint(); if (d.sources) box.insertAdjacentHTML('beforeend', src(d.sources)); sugg(box, d.suggest); H.push({ role: 'assistant', content: txt }); save(); answered(box, txt, d.stop); m.scrollTop = m.scrollHeight; }
    function fin(d) { status(''); done = d || {}; if (shown >= txt.length) { if (raf) cancelAnimationFrame(raf); raf = 0; end(); } else kick(); }
    function fail(msg) { busy = 0; H.pop(); status(''); done = {}; if (raf) cancelAnimationFrame(raf); raf = 0; shown = txt.length; if (txt) { paint(); box.insertAdjacentHTML('beforeend', '<div style="color:#b91c1c;font-size:12px;margin-top:6px">' + esc(msg) + '</div>'); } else box.textContent = msg; }
    var hist = H.slice(-10); H.push({ role: 'user', content: q });
    var isTopic = q === topicQ; topicQ = '';
    fetch(API + '/ask', { method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ q: q, history: hist, sid: SID, stream: true, topic: (isTopic && !hist.length) ? 1 : undefined, page: { host: location.host, path: location.pathname, title: document.title.slice(0, 160), lang: lang, site: site, ficha: onpage().ficha, profile: onpage().profile } }) })
      .then(function (r) {
        var ct = r.headers.get('Content-Type') || '';
        if (ct.indexOf('event-stream') < 0 || !r.body || !window.TextDecoder) return r.json().then(function (d) { if (d.error) return fail(d.error); txt = d.answer || ''; fin(d); });
        var rd = r.body.getReader(), dec = new TextDecoder(), buf = '', ended = 0;
        function pump() {
          return rd.read().then(function (x) {
            if (x.done) { if (!ended) { if (txt) fin(null); else fail(T.busy); } return; }
            buf += dec.decode(x.value, { stream: true }).replace(/\r/g, ''); var k;
            while ((k = buf.indexOf('\n\n')) >= 0) {
              var line = buf.slice(0, k); buf = buf.slice(k + 2); if (line.indexOf('data:') !== 0) continue; var ev;
              try { ev = JSON.parse(line.slice(5)); } catch (_) { continue; }
              if (ev.type === 'delta') { txt += ev.text; status(''); kick(); }
              else if (ev.type === 'status') status(lang === 'en' ? ev.text : T.prep);
              else if (ev.type === 'done') { ended = 1; fin(ev); }
              else if (ev.type === 'error') { ended = 1; fail(lang === 'en' ? ev.text : (txt ? T.cut : T.busy)); }
            }
            return pump();
          });
        }
        return pump();
      }).catch(function () { fail(T.busy); });
  }
})();
