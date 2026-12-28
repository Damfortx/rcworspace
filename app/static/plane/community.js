// Taller de aviones RC — «Suggestions» y «Donate» de la versión pública (pedido del usuario, 23 dic). Sus textos ya van en los dos idiomas.
// Sólo aparece si el servidor lo ofrece (la página pública pone window.M3D_COMMUNITY = {feedback, donate, wallets}).
import { ic } from './icons.js?v=1';
import { tip } from './tips.js?v=1';
const T = {
  en: { fb: 'Feedback', fbT: 'Tell us what to improve', don: 'Donate', donT: 'Help buy a 3D printer to test these airplanes', repo: 'GitHub', repoT: 'Open-source repository on GitHub', repoM: 'Source code (GitHub)', h: 'Feedback',
    idea: 'Idea', problem: 'Problem', praise: 'I like it', ph: { idea: 'I wish I could…', problem: 'I was trying to… and then…', praise: 'What I like most is…' }, c: 'Email, if you want a reply (optional)', d: 'Include my airplane',
    note: 'With your message we keep the airplane name, the step you were on, window size and language. Visits are counted without cookies: approximate country, device, language, the site you came from and what you use.', send: 'Send', sending: 'Sending…', ok: 'Message received. Thank you.', again: 'Send another', close: 'Close', off: 'No connection. Your text is still here. Try again.',
    dh: 'Help buy a 3D printer', dp: 'The workshop is free. Donations go toward a 3D printer, to print and test these airplanes for real and make the workshop better.', dc: 'Donate with crypto', copy: 'Copy address', copied: 'Copied', sel: 'Selected: copy it now',
    evm: 'Polygon, Base, Ethereum or BNB Chain', evmN: 'Same address on these four networks. Polygon and Base usually have the lowest fees.', sol: 'Solana network', solN: 'Send only on the Solana network.', btc: 'Bitcoin network', btcN: 'Send only bitcoin (BTC), on the Bitcoin network.',
    warn: 'Transfers cannot be undone: check the first and last characters before you send.', free: 'Donating is optional: it does not unlock anything.', card: 'Donate on Ko-fi', cardN: 'The easiest way. Opens in a new tab.', nocr: 'Feedback',
    get: 'Enjoy your airplane!', share: 'Thanks for sharing!', print: 'Happy building!', time: 'Having fun with your airplane?', ask: 'This workshop is free. If it helps you, help us buy a 3D printer to print and test these airplanes for real.', no: 'Not now', more: 'Other ways', step: 'Help us buy a 3D printer',
    pc: 'Open on a computer', pcH: 'Open on a computer', pcP: 'Send yourself a link to this airplane.', pcA: 'Advanced is easier on a computer', pcS: 'Send link', pcC: 'Copy link', pcM: 'Email link', pcOk: 'Copied', pcN: 'Stay on my phone', pcSub: 'My RC airplane', pcE: 'The link could not be made. Try again.' },
  es: { fb: 'Sugerencias', fbT: 'Cuéntanos qué mejorar', don: 'Donar', donT: 'Ayuda a comprar una impresora 3D para probar estos aviones', repo: 'GitHub', repoT: 'Repositorio de código abierto en GitHub', repoM: 'Código en GitHub', h: 'Sugerencias',
    idea: 'Idea', problem: 'Problema', praise: 'Me gusta', ph: { idea: 'Me gustaría poder…', problem: 'Estaba intentando… y entonces…', praise: 'Lo que más me gusta es…' }, c: 'Correo, si quieres respuesta (opcional)', d: 'Incluir mi avión',
    note: 'Con tu mensaje guardamos el nombre del avión, el paso en el que estabas, el tamaño de la ventana y el idioma. Las visitas se cuentan sin cookies: país aproximado, aparato, idioma, la página de la que vienes y lo que usas.', send: 'Enviar', sending: 'Enviando…', ok: 'Mensaje recibido. Gracias.', again: 'Enviar otro', close: 'Cerrar', off: 'Sin conexión. Tu texto sigue aquí. Prueba otra vez.',
    dh: 'Ayuda a comprar una impresora 3D', dp: 'El taller es gratis. Las donaciones son para una impresora 3D: imprimir y probar estos aviones de verdad y mejorar el taller.', dc: 'Donar con cripto', copy: 'Copiar dirección', copied: 'Copiada', sel: 'Seleccionada: cópiala ahora',
    evm: 'Polygon, Base, Ethereum o BNB Chain', evmN: 'La misma dirección sirve en estas cuatro redes. Polygon y Base suelen cobrar menos comisión.', sol: 'Red Solana', solN: 'Envía sólo por la red Solana.', btc: 'Red Bitcoin', btcN: 'Envía sólo bitcoin (BTC), por la red Bitcoin.',
    warn: 'Un envío no se puede deshacer: comprueba los primeros y los últimos caracteres antes de enviar.', free: 'Donar es opcional: no desbloquea nada.', card: 'Donar en Ko-fi', cardN: 'Lo más fácil. Se abre en otra pestaña.', nocr: 'Sugerencias',
    get: '¡Que disfrutes tu avión!', share: '¡Gracias por compartir!', print: '¡A construir!', time: '¿Te está gustando tu avión?', ask: 'El taller es gratis. Si te sirve, ayúdanos a comprar una impresora 3D para imprimir y probar estos aviones de verdad.', no: 'Ahora no', more: 'Otras formas', step: 'Ayúdanos a comprar una impresora 3D',
    pc: 'Abrir en el computador', pcH: 'Abrir en el computador', pcP: 'Envíate un enlace a este avión.', pcA: 'Avanzado es más cómodo en un computador', pcS: 'Enviar enlace', pcC: 'Copiar enlace', pcM: 'Enviar por correo', pcOk: 'Copiado', pcN: 'Seguir en el teléfono', pcSub: 'Mi avión RC', pcE: 'No se pudo crear el enlace. Prueba otra vez.' },
};
// Direcciones públicas para recibir donaciones. Si cambias una: python3 docs/avion/tests/donate_qr.py (rehace y comprueba los QR).
const W = {
  evm: { a: '0xa3213309cb5e9ebd624bb60285ad3a2274a3ff54', n: 'Polygon · Base · ETH · BNB' },
  sol: { a: '5sisJvCYEgtD1png8q5EbHHVMxgvtboroiS4oxWWrG9R', n: 'Solana' },
  btc: { a: 'bc1qpyfa2g7hl8mnfcgn4um258ttz7jxjg9c72gx5e', n: 'Bitcoin' },
};
// <QR> filas en hexadecimal; las escribe donate_qr.py
const QR = {
  evm: '1fc1177f.104a2c41.1751765d.1751bc5d.1750435d.105eb841.1fd5557f.115500.17cefd7c.3be0251.f2e40e.1e870610.1d74fd0e.17ae02f3.94aec24.6030712.943bd8f.179d4a71.114174f8.16a66502.15d2adfe.155111.1fc8735e.10540313.175139ff.17588523.175ca4de.1043f112.1fdb6a1c',
  sol: '1fc19d67f.104ce8441.1755be15d.175471d5d.175f2c95d.105db5941.1fd55557f.1324b00.17cff047c.180117b85.5cf2599a.148751cef.d4a24883.f18f9483.5538646e.1411579be.7e3527ae.118ad9001.185fb95be.51cdd0cd.184ab1c98.141da4bc7.17d039498.16a3e4e94.17cea11fb.1256f17.1fc4a5b5a.1050e0f1f.175c449f7.175af969d.1757c2b44.104f9393c.1fd11b772',
  btc: '1fde4f7f.105d9c41.174af75d.175aad5d.174c3e5d.104d0a41.1fd5557f.174800.16ec6b4b.a602f1.12d29dee.62be553.10f8ee8e.18aeb6c7.15569339.142907b9.d5ce598.319e50c.10696168.2b40b8d.e4b6ffd.1f111b.1fde0f52.1056f110.174d09f7.1757f4b5.17528821.10449542.1fd0136a',
};
// </QR>
const lang = () => ((window.i18n && window.i18n.lang && window.i18n.lang()) === 'es' ? 'es' : 'en'), C = window.M3D_COMMUNITY || null, LS = 'mech3d.plane.fb.draft';
const css = `.cm-b{min-height:var(--b);padding:2px 12px;border-radius:var(--r0);border:1px solid var(--edge2);background:var(--mat2);color:var(--say);font:500 14px system-ui,"Noto Sans",sans-serif;text-decoration:none;cursor:pointer;white-space:nowrap}.cm-b:hover{background:var(--mat3)}.cm-d,.cm-d:hover{background:none;border-color:transparent;color:var(--give)}
#cm-bar{display:inline-flex;gap:7px;margin:0 8px}#cm{box-sizing:border-box;width:min(460px,calc(100vw - 24px));max-height:calc(100dvh - 16px);overflow:auto;padding:0;border:1px solid var(--linea);border-radius:16px;background:var(--mat);color:var(--say);font:15px/1.45 system-ui,"Noto Sans",sans-serif;scrollbar-width:thin;scrollbar-color:var(--linea) transparent}#cm:focus{outline:none}#cm::backdrop{background:#050a11b8}#cm form{display:flex;flex-direction:column;gap:12px;padding:14px 20px 20px}
#cm .hd{display:flex;align-items:center;gap:8px;margin-right:-10px}#cm h3{flex:1;margin:0;font:900 24px/1.15 var(--d)}#cm p{margin:0;color:var(--soft)}#cm .k{display:flex;gap:3px;padding:3px;border-radius:10px;background:var(--mat2)}#cm .k label{position:relative;flex:1 1 auto;display:flex;align-items:center;justify-content:center;gap:7px;min-height:42px;padding:0 8px;border-radius:7px;color:var(--soft);cursor:pointer;font-weight:500;text-align:center}#cm .k label:hover{color:var(--say)}#cm .k input{position:absolute;opacity:0}#cm .k label:has(:checked){background:var(--foam);color:var(--ink)}#cm .k label:has(:focus-visible){outline:3px solid var(--claro)}
#cm :is(textarea,input[type=email],input[type=text]){box-sizing:border-box;width:100%;padding:11px;border-radius:var(--r0);border:1px solid var(--edge2);background:#0b1521;color:#fff;font:inherit;font-size:16px}#cm textarea{min-height:120px;resize:vertical}#cm .cb{display:flex;gap:9px;align-items:center;min-height:44px;cursor:pointer}#cm .cb input{width:20px;height:20px;accent-color:var(--foam)}#cm .site{position:absolute;left:-9999px}
#cm :is(button:not(.u-ib),.ml){box-sizing:border-box;min-height:46px;padding:0 16px;border-radius:var(--r0);border:1px solid var(--edge2);background:none;color:var(--say);font:500 16px system-ui,"Noto Sans",sans-serif;cursor:pointer}#cm :is(button:not(.u-ib),.ml):hover{background:var(--mat2)}#cm .ml{display:flex;align-items:center;justify-content:center;gap:8px;text-decoration:none}#cm [hidden]{display:none!important}
#cm button.go:not(.u-ib),#cm #cm-card{min-height:52px;justify-content:center;border:0;border-radius:var(--r1);background:var(--cta);color:var(--ctaink);font:900 20px/1.1 var(--d);text-decoration:none}#cm button.go:not(.u-ib):hover,#cm #cm-card:hover{background:var(--cta2)}#cm button:disabled{opacity:.6}#cm button.give{border-color:var(--give);color:var(--give)}#cm .e{color:var(--bad);font-weight:600}#cm .e:empty{display:none}#cm small{color:var(--soft);font-size:13px}
#cm.don .q{display:flex;gap:14px;align-items:center}#cm.don .q svg[role=img]{flex:none;width:160px;height:160px;border-radius:10px;background:#fff}#cm.don .q>div{min-width:0;display:flex;flex-direction:column;gap:8px}#cm.don code{font:600 14px/1.5 ui-monospace,monospace;overflow-wrap:anywhere;user-select:all;background:#0b1521;border:1px solid var(--linea);border-radius:8px;padding:8px 10px}#cm.don .w{display:flex;gap:8px;color:#ffd9bf}#cm.don .w .ic{color:var(--warn)}#cm.don .lk:not(.u-ib){align-self:flex-start;min-height:44px;border:0;background:none;color:var(--say);text-align:left;padding:0;font-size:15px}#cm.don .lk:hover span{text-decoration:underline;text-underline-offset:4px}#cm.don .k label{font-size:14px;padding:0 6px}
@media(max-width:350px){#cm .k .ic{display:none}#cm .k label{font-size:14.5px}}@media(max-width:480px){#cm form{padding:10px 16px 18px}#cm .k label{padding:0 4px;gap:5px}#cm.don .q{flex-direction:column;align-items:stretch}#cm.don .q svg[role=img]{align-self:center}}
#cm-ask{position:fixed;right:16px;bottom:72px;z-index:840;box-sizing:border-box;width:min(380px,calc(100vw - 20px));padding:16px 18px 14px;border:1px solid var(--linea);border-radius:16px;background:var(--mat2);color:var(--say);font:15px/1.4 system-ui,"Noto Sans",sans-serif;box-shadow:0 14px 50px #000c;animation:cmask .3s ease-out}@keyframes cmask{from{opacity:0;transform:translateY(24px)}}
#cm-ask b{display:block;font:900 20px/1.2 var(--d);padding-right:44px}#cm-ask p{margin:6px 0 13px;color:var(--soft)}#cm-ask .x{position:absolute;right:6px;top:6px;width:44px;height:44px}
#cm-ask .go{display:flex;gap:9px;width:100%;min-height:50px;align-items:center;justify-content:center;box-sizing:border-box;border:1px solid var(--give);border-radius:var(--r1);background:none;color:var(--give);font:600 17px system-ui,sans-serif;text-decoration:none;cursor:pointer}#cm-ask.pc .go{border:0;background:var(--cta);color:var(--ctaink);font:900 20px/1.1 var(--d)}#cm-ask .go:hover{filter:brightness(1.08)}
#cm-ask .say{display:block;margin:0}#cm-ask div:not(.say){display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}#cm-ask div button{flex:1 1 auto;min-height:44px;padding:4px 10px;border-radius:var(--r0);border:0;background:none;color:var(--say);font:500 15px system-ui,sans-serif;cursor:pointer}#cm-ask div button:hover{background:var(--mat3)}
body:is(.radio-on,.fold-on,.trace-on) #cm-ask,html:has(.menu.open) #cm-ask{display:none}
@media(max-width:700px){#cm-ask{left:0;right:0;bottom:0;width:auto;border-width:1px 0 0;border-radius:18px 18px 0 0;padding-bottom:calc(14px + env(safe-area-inset-bottom));box-shadow:0 0 0 100vmax #0006,0 -10px 40px #000a}}@media(max-height:500px) and (max-width:1000px){#cm-ask{bottom:8px;max-height:calc(100dvh - 16px);overflow:auto}}@media(prefers-reduced-motion:reduce){#cm-ask{animation:none}}
#step-nav #cm-step{border-color:transparent;background:none;color:var(--give);margin:0;flex:0 1 auto;white-space:normal;font-size:13.5px;min-height:44px;line-height:1.2}#cm-step[hidden],#shop-open[hidden]{display:none}#shop-open{flex:none;margin:4px 10px;min-height:42px;font-size:14px;background:none}body.radio-on #shop-open{display:none}
@media(max-width:700px){#cm-fb .t{display:none}}`;
let dlg = null, busy = false;
const shut = (t) => `<button type="button" class="u-ib x" data-c="x"${tip('', { n: t.close, k: 'Esc' })}>${ic('cerrar')}</button>`, KI = { idea: 'idea', problem: 'problema', praise: 'gusta' };
const el = (h) => { const t = document.createElement('template'); t.innerHTML = h.trim(); return t.content.firstElementChild; };
const mine = () => { const d = window.plane && window.plane.design; return typeof d === 'function' ? d() : d; };
function about() { try { const d = mine(); return d ? `${d.name || ''} · ${window.plane.method ? window.plane.method() : ''} · ${window.plane.stepId ? window.plane.stepId() : ''} · ${innerWidth}×${innerHeight}` : ''; } catch { return ''; } }
export function openFeedback(kind = 'idea') {
  const t = T[lang()]; if (dlg) dlg.remove(); let draft = ''; try { draft = sessionStorage.getItem(LS) || ''; } catch { /* sin memoria */ }
  dlg = el(`<dialog id="cm" data-no-i18n translate="no" aria-labelledby="cm-h"><form method="dialog"><div class="hd"><h3 id="cm-h">${t.h}</h3>${shut(t)}</div>
    <div class="k" role="radiogroup">${['idea', 'problem', 'praise'].map((k) => `<label><input type="radio" name="kind" value="${k}" ${k === kind ? 'checked' : ''}>${ic(KI[k], 's')}<span>${t[k]}</span></label>`).join('')}</div>
    <textarea name="text" maxlength="3000" required aria-label="${t.h}"></textarea><input type="email" name="contact" maxlength="160" autocomplete="email" placeholder="${t.c}" aria-label="${t.c}">
    <input class="site" name="site" tabindex="-1" autocomplete="off" aria-hidden="true">${window.plane && window.plane.design ? `<label class="cb"><input type="checkbox" name="design">${t.d}</label>` : ''}
    <div class="e" role="alert"></div><button type="submit" class="go">${ic('enviar', 's')}<span>${t.send}</span></button><small>${t.note}</small></form></dialog>`);
  document.body.append(dlg); const f = dlg.querySelector('form'), ta = f.elements.text, err = dlg.querySelector('.e'), go = dlg.querySelector('.go'); ta.value = draft; ta.placeholder = t.ph[kind];
  dlg.addEventListener('click', (e) => { if (e.target === dlg || e.target.closest('[data-c=x]')) dlg.close(); else if (e.target.closest('[data-c=don]')) openDonate(); });
  dlg.addEventListener('keydown', (e) => e.stopPropagation());                                           // las teclas del taller no se enteran
  f.addEventListener('change', (e) => { if (e.target.name === 'kind') ta.placeholder = t.ph[e.target.value]; }); ta.addEventListener('input', () => { try { sessionStorage.setItem(LS, ta.value); } catch { /* */ } });
  f.addEventListener('submit', async (e) => {
    e.preventDefault(); if (busy) return; busy = true; err.textContent = ''; go.disabled = true; go.lastElementChild.textContent = t.sending;
    try {
      const r = await fetch('/api/plane/feedback', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ kind: f.elements.kind.value, text: ta.value, contact: f.elements.contact.value, site: f.elements.site.value, lang: lang(), about: about(), design: f.elements.design && f.elements.design.checked ? mine() : undefined }) });
      const j = await r.json().catch(() => ({})); if (!r.ok) throw Object.assign(new Error(typeof j.detail === 'string' ? j.detail : t.off), { shown: true });
      try { sessionStorage.removeItem(LS); } catch { /* */ }
      seen('idea');
      f.innerHTML = `<div class="hd"><h3>${t.ok}</h3>${shut(t)}</div>${canDonate() ? `<button type="button" class="give" data-c="don">${ic('donar', 's')}<span>${t.don}</span></button>` : ''}`;
    } catch (x) { err.textContent = x.shown ? x.message : t.off; go.disabled = false; go.lastElementChild.textContent = t.send; } finally { busy = false; }
  });
  dlg.showModal(); ta.focus();
}
const link = () => (C && C.donate && /^https:\/\//.test(C.donate) ? C.donate : ''), canDonate = () => !!(C && (C.wallets || link()));
function qr(k) { const R = QR[k].split('.'), n = R.length; let d = ''; R.forEach((h, y) => { const b = parseInt(h, 16); for (let x = 0; x < n; x++) if (Math.floor(b / 2 ** (n - 1 - x)) % 2) d += `M${x + 4} ${y + 4}h1v1h-1z`; }); return `<svg viewBox="0 0 ${n + 8} ${n + 8}" role="img" aria-label="QR ${W[k].n}" shape-rendering="crispEdges"><path fill="#fff" d="M0 0h${n + 8}v${n + 8}H0z"/><path d="${d}"/></svg>`; }
export function openDonate(k = 'evm') {
  seen('donate'); rest(30, 60); hush();
  const t = T[lang()]; if (dlg) dlg.remove();
  dlg = el(`<dialog id="cm" class="don" tabindex="-1" data-no-i18n translate="no" aria-labelledby="cm-h"><form method="dialog"><div class="hd"><h3 id="cm-h">${t.dh}</h3>${shut(t)}</div><p>${t.dp}</p>${link() ? '<a class="cm-b cm-d" id="cm-card" target="_blank" rel="noopener noreferrer"></a>' : ''}
    ${C && C.wallets ? `<b>${t.dc}</b><div class="k" role="radiogroup" aria-label="${t.dc}">${Object.keys(W).map((i) => `<label><input type="radio" name="net" value="${i}" ${i === k ? 'checked' : ''}>${W[i].n}</label>`).join('')}</div><div class="q"></div><small class="w">${ic('aviso', 's')}<span>${t.warn}</span></small>` : ''}
    <small>${t.free}</small><button type="button" class="lk" data-c="fb">${ic('comentar', 's')}<span>${t.nocr}</span></button></form></dialog>`);
  document.body.append(dlg); const f = dlg.querySelector('form'), q = dlg.querySelector('.q'), card = dlg.querySelector('#cm-card'); if (card) { card.href = link(); card.innerHTML = `${ic('cafe')}<span>${t.card}</span>${ic('externo', 's')}`; card.dataset.tip = t.cardN; card.addEventListener('click', () => seen('kofi')); }
  const draw = () => { if (!q) return; const i = f.elements.net.value; q.innerHTML = `${qr(i)}<div><b>${t[i]}</b><code>${W[i].a}</code><button type="button" class="${link() ? '' : 'go'}" data-c="cp">${ic('copiar', 's')}<span>${t.copy}</span></button><small>${t[i + 'N']}</small></div>`; };
  draw(); f.addEventListener('change', draw); f.addEventListener('submit', (e) => e.preventDefault()); dlg.addEventListener('keydown', (e) => e.stopPropagation());
  dlg.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-c]'), c = b && b.dataset.c; if (e.target === dlg || c === 'x') dlg.close(); else if (c === 'fb') openFeedback();
    else if (c === 'cp') { seen('copy', f.elements.net.value); const a = q.querySelector('code'); try { await navigator.clipboard.writeText(a.textContent); b.lastElementChild.textContent = t.copied; } catch { getSelection().selectAllChildren(a); b.lastElementChild.textContent = t.sel; } setTimeout(() => { if (b.isConnected) b.lastElementChild.textContent = t.copy; }, 2500); }
  });
  dlg.showModal(); dlg.focus();
}
// Tarjeta de donar: al descargar (sólo en Avanzado: en Simple hay un estado fijo, simple.js), al compartir, al imprimir y, si llevas un rato, en un momento cualquiera. En Simple, sólo en el paso 3. Grande (en el teléfono, abajo a todo lo ancho), pero no bloquea nada, espera a que
// termines lo que haces y se va sola. Topes: una por página abierta; por descargar, compartir o imprimir, como mucho una al día (cada 7 días desde la cuarta); por el rato, cada 3 días (14 desde la cuarta).
// La del rato no gasta la de descargar.
// Con «Ahora no» o ✕ descansa 3 días (14 la del rato); si abriste donar, 30. La misma tarjeta, en azul, invita una sola vez a seguir en el computador a quien usa Avanzado en el teléfono.
const DAY = 864e5, ASK = 'mech3d.plane.ask'; let asked = false, note = null, back = null, born = 0, gone = 0;
const phone = () => matchMedia('(pointer: coarse)').matches && Math.min(screen.width, screen.height) < 600;
const mem = () => { try { const m = JSON.parse(localStorage.getItem(ASK)); return m && typeof m === 'object' ? m : {}; } catch { return {}; } };
const save = (o) => { try { localStorage.setItem(ASK, JSON.stringify({ ...mem(), ...o })); } catch { /* sin memoria: uno por página */ } };
const rest = (d, r, n) => { asked = true; const m = mem(), t = Date.now(); save({ until: Math.max(+m.until || 0, t + d * DAY), rnd: Math.max(+m.rnd || 0, t + r * DAY), ...(n ? { n } : {}) }); };
const hush = () => { if (!note) return; gone = Date.now(); const f = note.contains(document.activeElement) || document.activeElement === document.body; note.remove(); note = null; if (f && back && back.isConnected) back.focus({ preventScroll: true }); };
const early = () => document.documentElement.matches('.simple:not([data-stage="3"])');       // Simple, pasos 1 y 2: ahí no se pide nada
const free = () => !early() && document.visibilityState === 'visible' && Date.now() - gone > 6e4 && !document.querySelector('dialog[open],.menu.open,#toasts .toast,#busy:not([hidden]),body.stage,html:not(.simple) #trace-how:not([hidden])') && !/(radio|fold|trace)-on/.test(document.body.className) && !(document.activeElement && document.activeElement.matches('textarea,input:not([type=range],[type=checkbox],[type=radio],[type=file])'));
const soon = (go, wait) => setTimeout(function f() { if (go.off && go.off()) return; if (free() && !note) go(); else setTimeout(f, 2000); }, wait);       // espera a que cierres lo que estés haciendo
function sheet(cls, h, p, body, on) {
  back = document.activeElement; born = Date.now();
  note = el(`<section id="cm-ask" class="${cls}" role="region" aria-labelledby="cm-ask-h" data-no-i18n translate="no"><div class="say" role="status"><b id="cm-ask-h"></b><p></p></div><button type="button" class="x u-ib" data-c="no" aria-label="${T[lang()].close}">${ic('cerrar')}</button>${body}</section>`);
  const me = note, bye = () => { if (note !== me) return; const over = me.matches(matchMedia('(hover:hover)').matches ? ':hover,:focus-within' : ':focus-within'); if (over || document.visibilityState !== 'visible' || !me.getClientRects().length) setTimeout(bye, 5000); else hush(); };
  me.addEventListener('click', (e) => { const b = e.target.closest('[data-c]'); if (b) on(b.dataset.c, b); });
  document.body.append(me); setTimeout(() => { const s = me.firstElementChild; s.firstElementChild.textContent = h; s.lastElementChild.textContent = p; }, 60); setTimeout(bye, 30000); return me;
}
function ask(why, wait = 1500) {
  const rnd = why === 'time', off = () => asked || !rnd && early() || why === 'get' && document.documentElement.classList.contains('simple') || (+(rnd ? mem().rnd ?? mem().until : mem().until) || 0) > Date.now(); if (!canDonate() || off() || (note && !note.classList.contains('pc'))) return;
  const go = () => {
    const n = (+mem().n || 0) + 1, t = T[lang()]; rest(rnd ? 0 : n > 3 ? 7 : 1, n > 3 ? 14 : 3, n); if (rnd) asked = false; seen('ask', why);
    sheet('', t[why], t.ask, `${link() ? `<a class="go" data-c="kofi" href="${link()}" target="_blank" rel="noopener noreferrer">${ic('cafe')}<span>${t.card}</span></a>` : `<button type="button" class="go" data-c="yes">${ic('donar')}<span>${t.don}</span></button>`}
      <div>${link() && C.wallets ? `<button type="button" data-c="yes">${t.more}</button>` : ''}${why === 'get' && phone() ? `<button type="button" data-c="pc">${ic('computador', 's')}<span>${t.pc}</span></button>` : ''}<button type="button" data-c="no">${t.no}</button></div>`,
    (c) => { if (c === 'kofi') { seen('kofi'); rest(30, 60); setTimeout(hush, 400); } else if (c === 'yes') openDonate(); else if (c === 'pc') { hush(); openPc(); } else { rest(3, 14); hush(); } });
  };
  go.off = off; soon(go, wait);
}
// Seguir en el computador: el enlace lleva el avión entero (share.js); no pasa por el servidor
export async function openPc() {
  const t = T[lang()]; let u = ''; try { u = `${location.origin}${location.pathname}?lang=${lang()}&ui=${document.documentElement.classList.contains('simple') ? 'simple' : 'full'}${window.plane.simple.state().stage > 1 ? '&s=2' : ''}${await window.plane.simple.link()}`; } catch { /* se dice abajo */ }
  hush(); if (dlg) dlg.remove(); const can = !!navigator.share;
  dlg = el(`<dialog id="cm" class="pc" tabindex="-1" data-no-i18n translate="no" aria-labelledby="cm-h"><form method="dialog"><div class="hd"><h3 id="cm-h">${t.pcH}</h3>${shut(t)}</div><p>${u ? t.pcP + (window.tengo ? window.tengo.nota() : '') : t.pcE}</p>${u ? `${can ? `<button type="button" class="go" data-c="s">${ic('compartir', 's')}<span>${t.pcS}</span></button>` : ''}<button type="button" class="${can ? '' : 'go'}" data-c="cp">${ic('enlace', 's')}<span>${t.pcC}</span></button><a class="ml" data-c="m">${ic('correo', 's')}<span>${t.pcM}</span></a><input type="text" readonly aria-label="${t.pcC}" hidden>` : ''}</form></dialog>`);
  document.body.append(dlg); const m = dlg.querySelector('.ml'); if (m) m.href = `mailto:?subject=${encodeURIComponent(t.pcSub)}&body=${encodeURIComponent(u)}`;
  dlg.addEventListener('keydown', (e) => e.stopPropagation()); dlg.addEventListener('submit', (e) => e.preventDefault());
  dlg.addEventListener('click', async (e) => {
    const b = e.target.closest('[data-c]'), c = b && b.dataset.c; if (e.target === dlg || c === 'x') dlg.close();
    else if (c === 'm') seen('pc');
    else if (c === 's') { try { await navigator.share({ title: t.pcSub, url: u }); seen('pc'); dlg.close(); } catch { /* cerró el menú */ } }
    else if (c === 'cp') { seen('pc'); try { await navigator.clipboard.writeText(u); b.lastElementChild.textContent = t.pcOk; } catch { const i = dlg.querySelector('input'); i.hidden = false; i.value = u; i.select(); } }
  });
  dlg.showModal(); dlg.focus();
}
function invite() {                                             // Avanzado en el teléfono: una vez, y nunca más
  let on = false, was = false; const H = document.documentElement, go = () => { on = false; was = true; save({ pc: 1 }); const t = T[lang()]; sheet('pc', t.pcA, t.pcP, `<button type="button" class="go" data-c="pc">${ic('computador')}<span>${t.pcS}</span></button><div><button type="button" data-c="no">${t.pcN}</button></div>`, (c) => { hush(); if (c === 'pc') openPc(); }); };
  go.off = () => { const no = was || asked || !!mem().pc || H.classList.contains('simple'); if (no) on = false; return no; };
  const look = () => { if (note && note.classList.contains('pc') && H.classList.contains('simple')) hush(); if (!on && phone() && H.classList.contains('s-ready') && !go.off()) { on = true; soon(go, 5000); } };
  new MutationObserver(look).observe(H, { attributes: true, attributeFilter: ['class'] }); look();
}
function strolling() {                                          // un rato de uso de verdad (página a la vista y tocando cosas), a la suerte: 3 a 6 minutos en el teléfono, 6 a 12 en el computador
  let last = 0, used = 0; const k = phone() ? 1 : 2, goal = (3 + Math.random() * 3) * 60 * k; for (const e of ['pointerdown', 'keydown', 'wheel']) document.addEventListener(e, () => { last = Date.now(); }, { passive: true, capture: true });
  const T1 = setInterval(() => { if (document.visibilityState === 'visible' && Date.now() - last < 6e4) used += 15; if (asked) clearInterval(T1); else if (used >= goal) { clearInterval(T1); ask('time', 0); } }, 15000);
}
const REPO = 'https://github.com/Damfortx/rcworspace';
// Donar, en Avanzado, junto a «Anterior» en el último paso. En Simple lo pone simple.js: después de descargar y en el paso 3 (nunca en los pasos 1 y 2 ni en la espera).
function fixed() {
  const t = T[lang()]; for (const id of ['cm-step', 'cm-pc', 'cm-shop', 'cm-m', 'shop-open']) { const o = document.getElementById(id); if (o) o.remove(); }
  const nav = document.getElementById('step-nav'), menu = document.getElementById('m-mas');
  const mk = (id, h, fn) => { const b = el(`<button type="button" class="cm-b" id="${id}" data-no-i18n translate="no">${h}</button>`); b.onclick = fn; return b; };
  if (canDonate()) {
    if (nav) { const b = mk('cm-step', `${ic('donar', 's')}<span>${t.step}</span>`, () => openDonate()); nav.insertBefore(b, nav.lastElementChild); steps(); }
  }
  if (window.shop) {
    if (menu) { const b = mk('cm-shop', `${ic('comprar')}<span>${window.shop.title()}</span>`, () => { document.querySelectorAll('.menu.open').forEach((m) => m.classList.remove('open')); window.shop.open(); }); b.className = 'u-mi'; const m = document.getElementById('sh-menu') || document.getElementById('sh-tabs'); if (m && m.parentElement === menu) m.after(b); else menu.prepend(b); }
    const r = document.getElementById('step-body'); if (r) { const b = mk('shop-open', `${ic('comprar', 's')}<span>${window.shop.label()}</span>`, () => window.shop.open()); r.before(b); steps(); }
  }
  const arch = document.getElementById('m-arch'), site = document.getElementById('m-sitio');
  if (arch && phone()) { const b = mk('cm-pc', `${ic('computador')}<span>${t.pc}</span>`, () => openPc()); b.className = 'u-mi'; arch.append(b); }
  if (site && C.feedback) { const b = mk('cm-m', `${ic('comentar')}<span>${t.fb}</span>`, () => openFeedback()); b.className = 'u-mi m-tel'; site.append(b); }      // (sólo se ve en el teléfono, en Avanzado: en lo demás está sobre el avión o al pie)
}
const steps = () => { const b = document.getElementById('cm-step'); let id = ''; try { id = window.plane.stepId(); } catch { /* aún no */ } const no = !(id === 'print' || id === 'foam-plans' || id === 'balsa-files'), s = document.getElementById('shop-open'); if (b) b.hidden = no; if (s) s.hidden = no; };
function bar() {
  const old = document.getElementById('cm-bar'); if (old) old.remove(); if (!C) return; const t = T[lang()], b = el('<span id="cm-bar" data-no-i18n translate="no"></span>');
  b.append(el(`<a class="cm-b" id="cm-gh" href="${REPO}" target="_blank" rel="noopener noreferrer" data-tip="${t.repoT}" data-tn="${t.repo}" aria-label="${t.repo}">${ic('codigo')}<span class="t">${t.repo}</span></a>`));
  if (C.feedback) { const x = el(`<button type="button" class="cm-b" id="cm-fb" data-tip="${t.fbT}" data-tn="${t.fb}" aria-label="${t.fb}">${ic('comentar')}<span class="t">${t.fb}</span></button>`); x.onclick = () => openFeedback(); b.append(x); }
  if (canDonate()) { const x = el(`<button type="button" class="cm-b cm-d" id="cm-don" data-tip="${t.donT}" data-tn="${t.don}" aria-label="${t.don}">${ic('donar', 's')}<span class="t">${t.don}</span></button>`); x.onclick = () => openDonate(); b.append(x); }
  const foot = document.getElementById('foot'); if (foot) { const st = foot.querySelector('.grow'); st ? st.after(b) : foot.append(b); } else document.body.append(b); fixed();
}
// Contador de visitas anónimo (app/stats.py): sin cookies ni identificador; cada suceso se manda una vez por página abierta y día (las descargas, todas). No cuenta robots ni el navegador del autor (/stats).
const sent = new Set(), today = () => new Date(Date.now() - 5 * 36e5).toISOString().slice(0, 10); let day = '', first = null;      // (el día cambia a la misma hora que en app/stats.py)
function seen(e, v, more) {
  try {
    if (!C || !C.count || navigator.webdriver || localStorage.getItem('mech3d.nostats') === '1' || (e !== 'get' && day === today() && sent.has(e + v))) return;
    if (day !== today()) { day = today(); sent.clear(); if (e !== 'open' && first) first(); }                       // una página abierta desde ayer: hoy también es una visita
    sent.add(e + v);
    navigator.sendBeacon('/api/plane/seen', new Blob([JSON.stringify({ e, v, ...more })], { type: 'application/json' }));
  } catch { /* contar nunca estorba */ }
}
function count() {
  const P = () => window.plane, H = document.documentElement, small = Math.min(screen.width, screen.height), touch = matchMedia('(pointer: coarse)').matches;
  let from = ''; try { from = document.referrer ? new URL(document.referrer).hostname : ''; if (from === location.hostname) from = ''; } catch { /* */ }
  const open = () => seen('open', undefined, { lang: /^es/i.test(navigator.language || '') ? 'es' : 'en', tz: Intl.DateTimeFormat().resolvedOptions().timeZone, dev: !touch ? 'pc' : small < 600 ? 'phone' : 'tablet', from });
  const DAYK = 'mech3d.open', counted = () => { try { const o = sessionStorage.getItem(DAYK) || ''; sessionStorage.setItem(DAYK, today()); return o.includes(today()); } catch { return false; } };
  first = open; if (counted()) { day = today(); sent.add('openundefined'); } else if (document.visibilityState === 'visible') open(); else document.addEventListener('visibilitychange', open, { once: true });          // (una pestaña que nadie llegó a mirar no es una visita)
  const plane = () => { const d = P() && P().live && P().live(), m = P() && P().method && P().method(); if (d && d.assist && d.assist.type) seen('type', d.assist.type); if (m) seen('method', m); };
  const look = () => {
    try {
      const b = document.body.classList, tab = H.classList.contains('simple') ? document.querySelector('.s-tabs [aria-selected=true]') : null, n = tab ? +tab.dataset.v : 0, id = tab ? '' : P().stepId();
      if (n >= 2 || id === 'print' || id === 'foam-plans' || id === 'balsa-files') { plane(); seen('make'); }
      if (n === 3 || b.contains('fold-on')) { plane(); seen('build'); }
    } catch { /* aún no está lista */ }
  };
  document.addEventListener('keyup', () => setTimeout(look, 900)); document.addEventListener('m3d:stage', () => setTimeout(look, 900));      // (desde el inicio se entra directo al paso 2, sin tocar nada)
  document.addEventListener('click', (e) => {
    const t = e.target.closest && e.target.closest('a[download],#s-start [data-m],#b-share'); setTimeout(look, 900); if (!t) return;
    if (t.matches('a[download]')) { const n = t.download.toLowerCase(), x = n.split('.').pop(); if (x === 'json' || !/^blob:/.test(t.href)) return; plane(); seen('make'); seen('get', x === 'pdf' ? (/guia_de_armado|assembly_guide/.test(n) ? 'guide' : /_(plantillas|templates)_/.test(n) ? 'knife' : 'plans') : x === 'zip' ? (/_(prueba|test)_svg\.zip$/.test(n) ? 'test' : /_laser_(svg|dxf)\.zip$/.test(n) ? 'laser' : /_dxf\./.test(n) ? 'dxf' : /_svg\./.test(n) ? 'svg' : 'zip') : 'other'); ask('get'); }
    else if (t.matches('[data-m]')) setTimeout(plane, 300); else seen('share');
  }, true);
}
if (C) { document.addEventListener('pointerdown', (e) => { if (note && Date.now() - born > 1200 && phone() && !note.contains(e.target)) hush(); }, true); document.addEventListener('click', (e) => { if (e.target.closest && e.target.closest('.cm-end')) openDonate(); else if (e.target.closest && e.target.closest('[data-cm=fb]')) openFeedback('idea'); });
  count(); if (canDonate()) strolling(); invite(); document.addEventListener('m3d:shared', () => ask('share')); addEventListener('afterprint', () => ask('print')); document.addEventListener('keydown', (e) => { if (e.key === 'Escape' && note && note.getClientRects().length && !document.querySelector('dialog[open]')) { if (!note.classList.contains('pc')) rest(3, 14); hush(); } }); { const n = document.getElementById('steps'); if (n) new MutationObserver(steps).observe(n, { childList: true, subtree: true, attributes: true, attributeFilter: ['class'] }); } document.head.append(Object.assign(document.createElement('style'), { textContent: css })); bar(); document.addEventListener('i18n:change', bar); new MutationObserver(bar).observe(document.documentElement, { attributes: true, attributeFilter: ['lang'] }); }
document.addEventListener('m3d:shop', () => { if (C && !document.getElementById('cm-shop')) fixed(); });
window.community = { seen, open: openFeedback, donate: openDonate, pc: openPc, bar };
