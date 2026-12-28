// «Servos y mandos»: cómo va puesto el servo, acostado o de pie. Los dos dibujitos, la frase y lo que cambia al tocarlos.
// Las dos posturas llegan ya medidas del servidor (servos[].poses: radio_links._poses en impreso y foamboard; balsa_servos.marcos en balsa): aquí no se calcula nada.
import { esc } from './ui.js?v=1';
import { tip } from './tips.js?v=1';
const ALA = 'M4 27C10 13 34 9 60 11C92 14 120 21 134 26C104 31 60 33 34 33C16 33 6 31 4 27Z';      // un perfil visto de lado
const FIG = {
  flat: `<path d="${ALA}" class="wg"/><rect x="38" y="16" width="30" height="15" rx="1.5" class="sv"/><path d="M46 24V44" class="ar"/><circle cx="46" cy="24" r="3.4" class="ej"/><path d="M46 42H112" class="va"/>`,
  up: `<path d="${ALA}" class="wg"/><rect x="50" y="14" width="15" height="29" rx="1.5" class="sv"/><rect x="50" y="31" width="15" height="3" class="or"/><path d="M50 47H65" class="ar"/><path d="M57 43V47" class="ar"/><path d="M60 47H112" class="va"/>`,
};
const T = { flat: 'Acostado', up: 'De pie' };
const cap = (s) => s.charAt(0).toUpperCase() + s.slice(1);
/* una sola frase */
export function frasePose(s, p, pose) {
  if (!p) return '';
  if (!p.fits) {
    const m = /faltan? (\d+) mm/.exec(p.why || ''); if (m) return `No cabe: ${m[1] === '1' ? 'falta' : 'faltan'} ${m[1]} mm entre el larguero y la bisagra.`;
    if (p.falta) { const n = Math.max(1, Math.ceil(p.falta)); return `No cabe: ${n === 1 ? 'falta' : 'faltan'} ${n} mm de alto.`; } return p.why ? `${cap(p.why)}.` : 'No cabe.';
  }
  const v = Math.round(p.protrude || 0); return p.protrude > 0.5 ? `Asoma ${Math.max(1, v)} mm por debajo.` : '';      // (si queda dentro no se dice nada: es lo normal)
}
/* mira = la postura que se tocó y no cabe (se enseña por qué, sin cambiar nada) */
export function htmlPose(s, { mira = null, foam = false, wood = false, ayuda = '' } = {}) {
  const P = s.poses, head = `<h5>${ayuda ? `<button type="button" class="u-lab"${tip(ayuda)}>Orientación</button>` : 'Orientación'}</h5>`, solo = (t) => `${head}<p class="rposay">${t}</p>`;
  if (s.mount === 'fuselage') return solo('De pie, en su bandeja');
  if (wood && s.mount === 'tail') return solo(s.pose === 'flat' ? 'Acostado, pegado sobre la madera' : 'De pie, atornillado por las orejas');
  if (!P) return '';
  if (!P.flat) return solo('De pie');
  const ve = mira || s.pose, b = (k) => `<button type="button" data-pose="${k}" class="${k === s.pose ? 'on' : ''} ${P[k].fits ? '' : 'no'}" aria-pressed="${k === s.pose}"><svg viewBox="0 0 138 54" aria-hidden="true">${FIG[k]}</svg><b>${T[k]}</b>${P.best === k ? '<small>recomendado</small>' : ''}</button>`;
  const chico = P.small && ve === 'flat' ? `<button type="button" class="rchico" data-pose="small">Usar uno de ${esc(P.small.short)} acostado</button>` : '';
  return `${head}<div class="rpose" role="group" aria-label="Orientación">${b('flat')}${b('up')}</div>${frasePose(s, P[ve], ve) ? `<p class="rposay ${P[ve].fits ? '' : 'no'}" role="status">${frasePose(s, P[ve], ve)}</p>` : ''}${chico}`;
}

// ------------------------------------------------------------------ balsa: los servos de su plano, con la forma de lo que contesta /radio/check
const largo = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1], a[2] - b[2]);
export const nombre = (c) => { const [k, , l] = c.split('.'), t = k === 'htail' ? 'elevator' : k === 'vtail' ? 'rudder' : 'aileron'; return { type: t, side: l, surface: k, name: t === 'elevator' ? 'Elevador' : t === 'rudder' ? 'Timón de dirección' : (l === 'L' ? 'Alerón izquierdo' : 'Alerón derecho') }; };
export function deBalsa(L, cat, d) {
  const vee = /v/.test((d.tail || {}).type || '') && (d.tail || {}).type !== 'conventional', doble = (id) => L.some((q) => q.id === id.slice(0, -1) + (id.endsWith('R') ? 'L' : 'R')), alas = [...new Set(L.filter((s) => s.mount === 'wing').map((s) => s.surface))];
  const servos = L.map((s) => ({ ...s, ok: true, ch: 0, arm: { len: Math.round(largo(s.A0, s.frame.shaft.o)), side: 1, angle0: 0 }, holes: (cat && cat.types[s.type] || {}).holes || [8, 10, 12], links: ['l_' + s.id] }));
  const links = L.map((s) => { const u = s.A0.map((v, i) => (v - s.frame.shaft.o[i])), n = Math.hypot(...u) || 1; return { id: 'l_' + s.id, servo: s.id, control: s.control, ok: !!s.H0, camino: s.camino, cuerno: s.H0 && s.K, rod: { kind: 'wire', d: 1.5 }, geo: s.H0 && { A0: s.A0, H0: s.H0, len: largo(s.A0, s.H0), arm: { u: u.map((v) => v / n) } }, horn: {} }; });
  const controls = L.map((s) => { const c = nombre(s.control), lado = c.side === 'L' ? ' izquierdo' : ' derecho'; c.id = s.control; if (c.type !== 'aileron') { if (vee) c.name = 'Mando de la cola'; if (doble(s.id)) c.name += lado; } else if (alas.length > 1) c.name += s.surface === alas[0] ? ' · ala de abajo' : ' · ala de arriba'; return c; });
  return { wood: true, servos, links, controls, warnings: [], buy: [], zones: {}, radio: { servos, links, electronics: {} } };
}
/* guarda la postura en el mando (y en ningún otro sitio: en balsa no hay «radio»). Con `on` como estaba: poner sólo la postura no enciende un hueco en otra forma de construir */
export function guardaPose(d, control, pose) {
  const [k, id] = control.split('.'), w = d[k] || {}, c = Array.isArray(w.controls) ? w.controls.find((q) => q.id === id) : w[id]; if (!c) return false;
  const v = c.servo || {}; c.servo = { ...v, on: c.servo ? v.on !== false : false, pose }; if (pose === 'flat') { delete c.servo.pose; if (!c.servo.on) delete c.servo; } return true;
}
