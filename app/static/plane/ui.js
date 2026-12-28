// Taller de aviones RC — utilidades de interfaz: atajos DOM, formato de números en español, controles con deslizador, avisos.
import { ic } from './icons.js?v=1';
import { tip, plain } from './tips.js?v=1';
export const $ = (q, r = document) => r.querySelector(q);
export const $$ = (q, r = document) => [...r.querySelectorAll(q)];
export const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);

export function fmt(v, dec = 0) {
  if (v == null || !Number.isFinite(+v)) return '—';
  return (+v).toLocaleString('es-ES', { minimumFractionDigits: 0, maximumFractionDigits: dec });
}
export const decOf = (step) => { const s = String(step); return s.includes('.') ? s.split('.')[1].length : 0; };
export const roundTo = (v, dec) => { const k = 10 ** dec; return Math.round(v * k) / k; };

// almacenamiento local (puede fallar en ventanas privadas o vistas previas: nunca rompe la página)
export function lsGet(key, fallback = null) {
  try { const s = localStorage.getItem(key); return s == null ? fallback : JSON.parse(s); } catch { return fallback; }
}
export function lsSet(key, val) {
  try { localStorage.setItem(key, JSON.stringify(val)); return true; } catch { return false; }
}

// ------------------------------------------------------------------ avisos
let statusTimer = 0;
export function status(msg, kind = '') {
  const e = $('#status');
  if (!e) return;
  e.textContent = msg; e.className = kind;
  clearTimeout(statusTimer);
  if (kind !== 'busy') statusTimer = setTimeout(() => { if (e.textContent === msg) { e.textContent = 'Listo'; e.className = ''; } }, 9000);
}
export function toast(msg, kind = '', ms = 6000) {
  const box = $('#toasts');
  if (!box) return;
  const t = document.createElement('div');
  t.className = 'toast ' + kind;
  t.innerHTML = `<span>${esc(msg)}</span><button type="button" aria-label="Cerrar">${ic('cerrar', 's')}</button>`;
  t.querySelector('button').onclick = () => t.remove();
  box.append(t);
  setTimeout(() => t.classList.add('out'), ms);
  setTimeout(() => t.remove(), ms + 400);
}

// ------------------------------------------------------------------ controles (HTML como texto; los eventos se escuchan por delegación)
/* La explicación de un campo (f.h) va en la ayuda de su nombre, no a la vista: raya de puntos debajo; ratón encima, Tab o un toque. hv:true la deja escrita (avisos de seguridad). */
let uid = 0;
const why = (f) => (f.h && !f.hv ? plain(f.h) : '');
/* el nombre del campo. id: el control al que pertenece ('' si es un grupo) */
export function fieldLabel(f, id = '') {
  const h = why(f); return `<label${id ? ` for="${id}"` : ''}${h ? ` class="u-lab"${tip(h)}` : ''}>${esc(f.l)}</label>`;
}
/* lo mismo para quien no ve la raya de puntos: el control lleva la explicación */
const desc = (f) => { const h = why(f); return h ? ` aria-description="${esc(h)}"` : ''; };
export const fieldHelp = (f) => (f.h && f.hv ? `<div class="help">${f.h}</div>` : '');
export function numField(f, value) {
  const k = f.pct ? 100 : 1, dec = f.dec ?? decOf(f.step);
  const dv = roundTo((+value || 0) * k, dec);
  const pct = Math.max(0, Math.min(1, (dv - f.min) / (f.max - f.min))) * 100;
  const id = 'fi' + (++uid);
  return `<div class="fld" data-p="${esc(f.p)}">
    <div class="fl">${fieldLabel(f, id)}<span class="nv"><input id="${id}" class="num" type="number" min="${f.lo ?? f.min}" max="${f.hi ?? f.max}" step="${f.step}" value="${dv}" data-k="${k}"${desc(f)}><i>${esc(f.u || '')}</i></span></div>
    <input class="rng" type="range" min="${f.min}" max="${f.max}" step="${f.step}" value="${dv}" style="--pct:${pct.toFixed(1)}%" data-k="${k}" aria-label="${esc(f.l)}" tabindex="-1">
    ${fieldHelp(f)}
  </div>`;
}
export function chkField(f, value) {
  const h = why(f);
  return `<div class="fld chkf"><label class="sw"><input type="checkbox" data-p="${esc(f.p)}" ${value ? 'checked' : ''}${desc(f)}><span class="knob"></span><span${h ? ` class="u-lab"${tip(h)}` : ''}>${esc(f.l)}</span></label>
    ${fieldHelp(f)}</div>`;
}
export function segField(f, value) {
  return `<div class="fld"><div class="fl">${fieldLabel(f)}</div>
    <div class="seg" role="group" aria-label="${esc(f.l)}"${desc(f)} data-p="${esc(f.p)}">${f.opts.map(([v, l]) => `<button type="button" data-v="${esc(v)}" class="${String(v) === String(value) ? 'on' : ''}" aria-pressed="${String(v) === String(value)}">${l}</button>`).join('')}</div>
    ${fieldHelp(f)}</div>`;
}
export function selField(f, value) {
  const id = 'fi' + (++uid);
  return `<div class="fld"><div class="fl">${fieldLabel(f, id)}</div>
    <select id="${id}" data-p="${esc(f.p)}"${desc(f)}>${f.opts.map(([v, l]) => `<option value="${esc(v)}" ${String(v) === String(value) ? 'selected' : ''}>${esc(l)}</option>`).join('')}</select>
    ${fieldHelp(f)}</div>`;
}

// relleno del deslizador (la parte azul) según el valor
export function paintRange(r) {
  const v = +r.value, a = +r.min, b = +r.max;
  r.style.setProperty('--pct', `${(Math.max(0, Math.min(1, (v - a) / (b - a))) * 100).toFixed(1)}%`);
}

export function download(blob, name) {
  const a = document.createElement('a');
  a.href = URL.createObjectURL(blob); a.download = name;
  document.body.append(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 8000);
}
export const slug = (s) => (String(s || 'avion').normalize('NFD').replace(/[̀-ͯ]/g, '').replace(/[^a-zA-Z0-9]+/g, '_').replace(/^_|_$/g, '') || 'avion').slice(0, 50);

// mensaje de error legible (FastAPI devuelve {"detail": ...})
export async function errText(r) {
  let detail = '';
  try {
    const t = await r.text();
    try { const j = JSON.parse(t); detail = j.detail ?? j.error ?? t; } catch { detail = t; }
  } catch { /* sin cuerpo */ }
  if (Array.isArray(detail)) detail = detail.map((x) => x.msg || JSON.stringify(x)).join('; ');
  if (r.status === 404 && (!detail || detail === 'Not Found')) return 'el servidor todavía no tiene el taller de aviones (reinicia Mech3D)';
  if (typeof detail !== 'string') detail = JSON.stringify(detail);
  return detail ? detail.slice(0, 300) : `error ${r.status}`;
}
