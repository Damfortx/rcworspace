// silueta de cada avión con la misma pintura que en 3D (de S.json)
let uid = 0;
function deco(d, s) {
  let x = 0, y = 0, X = 0, a = 1e9, b = -1e9; for (const p of d.slice(1).split(/(?=M)/)) { const n = p.match(/-?\d+/g).map(Number); for (let i = 0; i < n.length; i += 2) { if (i) { x += n[i]; y += n[i + 1]; } else { x = n[0]; y = n[1]; } X = Math.max(X, Math.abs(x)); a = Math.min(a, y); b = Math.max(b, y); } }
  const h = b - a, R = (u, v, k) => [1, -1].map((g) => `<rect class="${k}" x="${g > 0 ? u * X : -v * X}" y="${a - 9}" width="${(v - u) * X}" height="${h + 18}"/>`).join(''); let o = '';
  if (s === 1) o = R(.62, .8, 'b') + R(.83, .87, 'c'); else if (s === 3) o = R(.4, .52, 'b') + R(.6, .72, 'b') + R(.86, 1.1, 'c');
  else if (s === 2) { let q = `M${-X} ${a - 9}`; for (let i = 0; i <= 72; i++) { const u = i / 36 - 1, f = Math.abs((Math.abs(u) * 4.5 % 1) * 2 - 1); q += `L${(u * X).toFixed()} ${(a + h * (.13 + .46 * f * f)).toFixed()}`; } o = `<path class="b" d="${q}L${X} ${a - 9}z"/>`; }
  else if (s === 4) for (const g of [1, -1]) for (let k = 0; k < 5; k++) { const p = (q) => { const r = Math.max(0, q) * Math.PI / 18; return `${(g * Math.cos(r) * X * 1.6).toFixed()} ${(b + .12 * h - Math.sin(r) * h * 5).toFixed()}`; }; o += `<path class="b" d="M0 ${b + .12 * h}L${p(2 * k - .5)}L${p(2 * k + .5)}z"/>`; }
  else if (s === 5) { const q = X * .09; o = `<pattern id="k${++uid}" width="${q}" height="${q}" patternUnits="userSpaceOnUse"><path class="b" d="M0 0h${q / 2}v${q}h${q / 2}v${-q / 2}H0z"/></pattern>` + R(.62, 1.1, 'z').replace(/class="z"/g, `fill="url(#k${uid})"`); }
  else if (s === 6) o = [[-.72, .3], [-.25, .7], [.2, .2], [.55, .75], [.9, .3]].map(([u, v]) => `<ellipse class="b" cx="${u * X}" cy="${a + v * h}" rx="${X * .13}" ry="${h * .3}"/>`).join('');
  return o && `<clipPath id="w${++uid}"><path d="${d}"/></clipPath><g clip-path="url(#w${uid})" stroke="none">${o}</g><path d="${d}" fill="none"/>`;
}
const svg = (id, c, s = by[id].s) => { const [v, L] = S[id], k = c || by[id].c; return `<svg class="sv" viewBox="${v.join(' ')}" style="--w:${v[2]};--a:${k[0]};--b:${k[1]};--c:${k[2]}" aria-hidden="true">${L.map((d) => `<path class="${d[0].toLowerCase()}" d="${d.slice(1)}"/>${d[0] === 'A' ? deco(d.slice(1), s) : ''}`).join('')}</svg>`; };
