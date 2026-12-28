// Taller de aviones RC — simulador: lo que se ve encima en primera persona (FPV), como el OSD de unas gafas: el horizonte, la mira y hacia dónde quedan la pista y el rival más cercano.
// La cámara es la 'avion' de sim_escena.js; velocidad, altura y batería siguen arriba, donde siempre. Aquí sólo se mueven cinco cosas ya puestas en la página, sin medir nada en cada cuadro.
import { T, num } from './sim_txt.js?v=1';
const D = document, R2D = 180 / Math.PI, ELE = [0, 15, -15], FLECHA = '<svg viewBox="-8 -8 16 16"><path d="M0-7L5.500 6 0 3-5.500 6z"/></svg>';
/* cuadro(se ve, u.E, now, rival {n, pos} | null) después de pintar la escena */
export function visor(u) {
  const el = D.createElement('div'); el.className = 'fp'; el.hidden = true; el.setAttribute('aria-hidden', 'true');
  el.innerHTML = `<div class="fp-h">${ELE.map((e) => `<i class="${e ? '' : 'c'}"${e ? ` data-g="${e}"` : ''}></i>`).join('')}</div><svg class="fp-mira" viewBox="-24 -24 48 48"><path d="M-20 0h11M9 0h11M0-20v8M0 12v4"/><circle r="1.600"/></svg><div class="fp-ir"><span>${FLECHA}<b></b></span><span hidden>${FLECHA}<b></b></span></div>`;
  u.el.querySelector('.sm-3d').after(el); const L = [...el.querySelectorAll('.fp-h i')], [pista, rival] = [...el.querySelectorAll('.fp-ir span')]; let alto = 0, tM = -1e9, tT = -1e9;
  const dice = (e, t) => { if (e.textContent !== t) e.textContent = t; };
  /* p = [norte, este]; el rumbo, el de la cámara */
  function rumbo(s, t, E, n, e) { const m = u.esc.cam.matrixWorld.elements, a = Math.atan2(e - E.pos[1], n - E.pos[0]) - Math.atan2(-m[8], -m[9]); s.firstChild.style.transform = `rotate(${Math.round(a * R2D)}deg)`; dice(s.lastChild, `${t} ${num(Math.hypot(e - E.pos[1], n - E.pos[0]))} m`); }
  return {
    cuadro(on, E, now, otro) {
      if (el.hidden === on) el.hidden = !on; if (!on || !E) return; if (now - tM > 500) { tM = now; alto = el.clientHeight; }
      const c = u.esc.cam, m = c.matrixWorldInverse.elements, x = m[8], y = m[9], h = Math.hypot(x, y), th = Math.asin(Math.max(-1, Math.min(1, -m[10]))), f = alto / 2 / Math.tan(c.fov / 2 / R2D), a = Math.atan2(x, y) * R2D;      // (x, y, z) = arriba visto por la cámara: así la línea cae justo sobre el horizonte dibujado
      for (let k = 0; k < 3; k++) { const d = ELE[k] / R2D - th, ve = h > 0.05 && Math.abs(d) < 1, s = L[k].style; if (!ve) { s.opacity = 0; continue; } const o = f * Math.tan(d); s.opacity = 1; s.transform = `translate(${(x / h * o).toFixed(1)}px,${(-y / h * o).toFixed(1)}px) rotate(${a.toFixed(1)}deg)`; }
      if (now - tT < 120) return; tT = now; rumbo(pista, T('fp_pista'), E, 0, 0); if (rival.hidden === !!otro) rival.hidden = !otro; if (otro) rumbo(rival, otro.n, E, otro.pos[0], otro.pos[1]);
    },
    fin() { el.remove(); },
  };
}
