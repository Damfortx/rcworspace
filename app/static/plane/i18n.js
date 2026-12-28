/* Taller de aviones RC — idiomas. El programa está escrito en español y así sigue por dentro (ids, títulos, datos): esta capa traduce lo que se VE.
   Va como <script> normal, el primero de <head>. Inglés por defecto; ?lang=es|en y el selector 🌐 lo cambian; se recuerda.
   - createEngine(dic): motor puro, sin página (el mismo en mech3d/i18n.py). dic = {"texto con {} huecos": "text with {} or {1} {0|one|many}"}.
   - La página: un MutationObserver traduce textos y atributos nuevos antes de pintarlos. Quien lea textContent recibe el español original.
   Consola: i18n.lang(), i18n.set('es'), i18n.misses() (lo que sigue en español), i18n.t('texto'), i18n.stats(). Diccionario: data/i18n/en*.json. */
(function (root) {
  'use strict';
  const NUM = /\d+(?:[.,]\d+)*/g, LET = /\p{L}/u, P0 = 0xE000, PUA = /[\uE000-\uE0FF]/g;
  const EDGE = /^((?:ℹ|[^\p{L}\d\uE000-\uE1FF])*)([\s\S]*?)([^\p{L}\d\uE000-\uE1FF]*)$/u;                  // (ℹ cuenta como letra en Unicode)
  const SMALL = /^\s?(mm|cm|m|dm²|g|kg|°|%|″|s|A|V|W|N)(?![\p{L}\d])/u;
  const QTY = /^[\d\uE000-\uE0FF]+(?:[.,]\d+)*\s(?=\p{L})/u;                                     // «3 cortes»
  const ORN = /^(?:[\d\uE000-\uE0FF]+\s×\s(?=\p{L})|ℹ|[^\p{L}\d\uE000-\uE1FF«“"(¿¡+−±≈~<>=-]|[-−]\s)*/u;                             // adornos de delante: emojis, viñetas, flechas
  const squeeze = (s) => s.replace(/\s+/g, ' ').trim();
  const fold = (s) => s.normalize('NFD').replace(/[\u0300-\u036f]/g, '').toLowerCase();
  const words = (s) => fold(s).match(/[a-z]+/g) || [];
  // un número escrito a la española → a la inglesa: 1,5 → 1.5 · 12.500 → 12,500 (el español no agrupa los de cuatro cifras)
  function one(m, after) {
    if (/^\d{1,3}(\.\d{3})+,\d+$/.test(m)) return m.replace(/[.,]/g, (c) => (c === '.' ? ',' : '.'));
    if (/^[1-9]\d{1,2}(\.\d{3})+$/.test(m) && !SMALL.test(after)) return m.replace(/\./g, ',');
    if (/^\d+,\d+$/.test(m) && !/^[1-9]\d{0,2},\d{3}$/.test(m)) return m.replace(',', '.');
    return m;
  }
  const num = (s) => s.replace(NUM, (m, i) => one(m, s.slice(i + m.length, i + m.length + 6))).replace(/«/g, '“').replace(/»/g, '”');
  const LOW = /^([^\p{L}]*)(\p{Lu}(?=\p{Ll})|A(?=\s))/u;                                // «Spar» → «spar», pero «U spar» y «CG» se quedan
  const upFirst = (s) => s.replace(/^([^\p{L}\d]*)(\p{L})/u, (_, a, b) => a + b.toUpperCase());

  function createEngine(dic) {
    const EX = new Map(), LO = new Map(), PATS = [], BYW = new Map(), VES = new Set(), memo = new Map(), shapes = new Map(), cache = new Map(), missed = new Map();
    const inVal = new Set();
    for (const k in dic) for (const w of words(dic[k])) inVal.add(w);
    const freq = new Map();
    for (const k in dic) {
      const v = dic[k];
      for (const w of new Set(words(k))) { if (w.length > 1 && !inVal.has(w)) VES.add(w); }
      if (!/\{#?\}/.test(k)) {
        EX.set(k, v);
        const a = EDGE.exec(k), b = EDGE.exec(v), f = fold(a[2]);
        if (f.length > 1 && !LO.has(f)) LO.set(f, { v: b[2], up: /^\p{Lu}/u.test(a[2]), a: a[1], z: a[3], A: b[1], Z: b[3] });
      } else {
        const lit = k.split(/\{#?\}/), hole = k.match(/\{#?\}/g).map((h) => (h === '{#}' ? '([\\d.,\\uE000-\\uE0FF]+)' : '([\\s\\S]*?)')), W = [...new Set(lit.flatMap(words))];
        const p = { lit, hole, v, W, big: lit.reduce((a, b) => (b.length > a.length ? b : a), '').toLowerCase(), n: lit.reduce((s, x) => s + (x.match(/\p{L}/gu) || []).length, 0) + (k.includes('{#}') ? 0.5 : 0) + lit.join('').length / 1000, swap: !lit[0].trim() && /^\p{L}/u.test(v), d: /\d/.test(lit.join('')), up: /^[^\p{L}]*\p{Lu}/u.test(lit[0]), re: null };
        PATS.push(p); for (const w of W) freq.set(w, (freq.get(w) || 0) + 1);
      }
    }
    for (const p of PATS) {                                    // cada patrón se busca por su palabra más rara
      let best = null; for (const w of p.W) if (best === null || freq.get(w) < freq.get(best)) best = w;
      const key = best === null ? '' : best; if (!BYW.has(key)) BYW.set(key, []); BYW.get(key).push(p);
    }
    const compile = (p) => (p.re ||= new RegExp('^' + p.lit.map((x, i) => x.replace(/[.*+?^${}()|[\]\\]/g, '\\$&').replace(/\s+/g, '\\s+') + (p.hole[i] || '')).join('') + '$', 'iu'));
    const fill = (v, H) => {
      let i = 0;
      return v.replace(/\{(\d*)(?:\|([^|{}]*)\|([^|{}]*))?\}/g, (_, n, a, b) => {
        const h = H[n === '' ? i++ : +n] ?? '';
        return a === undefined ? h : (/^1$/.test(h.trim()) ? a : b);
      });
    };
    const lead = (s) => s.replace(/[¿¡]/g, '').replace(/«/g, '“').replace(/»/g, '”');
    // frases: sin «lookbehind», que los iPad viejos no lo entienden
    const SENT = /([\p{L}\d)»”"%°²][.!?…]+[)»”]?)\s+(?=[^\p{Ll}\d])/gu, CUT = '\uF8FF';
    const SPLIT = [null, /(\s[·•|]\s)/, /(\s[—–]\s)/, /(;\s)/, /(\s→\s)/, /(:\s)/, /(\s[+/=≈≤≥<>]\s)/, /(\s?[()«»]\s?)/, /(,\s)/, /(\s?[/·]\s?)/];
    let fuel = 0, last = 0;                                              // palabras sin traducir de la última llamada a tr()
    let dig = false;                                           // ¿se usó una entrada con números literales? (entonces no vale para otros números)

    // trozos separados por `re` (sin re: frases), cada uno traducido por su cuenta
    function parts(re, c, d) {
      const P = re ? c.split(re) : c.replace(SENT, '$1' + CUT + ' ' + CUT).split(CUT); if (P.length < 3) return null;
      let t = '', miss = 0;
      for (let i = 0; i < P.length; i++) { const x = P[i] || ''; if (i % 2 || !x) { t += lead(x); continue; } const r = T(squeeze(x), d + 1); t += (x[0] === ' ' ? ' ' : '') + r[0] + (/\s$/.test(x) ? ' ' : ''); miss += r[1]; }
      return [t, miss];
    }
    function T(c, d) {
      if (!LET.test(c)) return [num(c), 0];
      const e = EX.get(c); if (e !== undefined) { if (/\d/.test(c)) dig = true; return [e, 0]; }
      const M = memo.get(c); if (M && (!M[1] || M[3] <= d)) { if (M[2]) dig = true; return M; }
      const keep = dig; dig = false;
      const r = T1(c, d), out = [r[0], r[1], dig, d];
      dig = keep || dig;
      if (memo.size > 6000) memo.clear(); memo.set(c, out);
      return out;
    }
    function T1(c, d) {
      const a1 = ORN.exec(c)[0], c1 = c.slice(a1.length);
      if (a1 && c1 && d < 7) { const r = T(c1, d); if (!r[1]) return [lead(a1) + r[0], 0]; }                                     // «✂ Cortar», «- 4 × Servo de 9 g»
      const m = EDGE.exec(c), body = m[2], L = LO.get(fold(body));
      if (L) {
        let v = L.v; const up = /^\p{Lu}/u.test(body);
        if (body.length > 3 && body === body.toUpperCase() && body !== body.toLowerCase()) v = v.toUpperCase();
        else if (up) v = upFirst(v); else if (L.up && LOW.test(v)) v = v[0].toLowerCase() + v.slice(1);
        if (/\d/.test(body)) dig = true;
        // los paréntesis y demás adornos que ya estaban en el diccionario se cambian por los suyos; el resto se respeta
        const a = m[1].endsWith(L.a) ? m[1].slice(0, m[1].length - L.a.length) : null, z = m[3].startsWith(L.z) ? m[3].slice(L.z.length) : null;
        return [(a === null ? lead(m[1]) : lead(a) + L.A) + v + (z === null ? lead(m[3]) : L.Z + lead(z)), 0];
      }
      let best = null;
      const take = (t, miss) => { if (!best || miss < best[1]) best = [t, miss]; return miss === 0; };
      if (/^\p{Lu}{1,3}$/u.test(body) || /^(https?:)?\/\/\S+$/.test(c)) return [num(c), 0];                       // letras de puntos y siglas: AL, B, CG
      const W = new Set(words(c)), low = c.toLowerCase(), C = (BYW.get('') || []).slice();
      for (const w of W) { const l = BYW.get(w); if (l) for (const p of l) if (p.W.every((x) => W.has(x)) && low.includes(p.big)) C.push(p); }
      if (d < 7 && --fuel > 0) {                                // (tope de intentos: un texto rarísimo no puede parar la página)
        let dot = null; for (const re of [SPLIT[1], SPLIT[2], null, SPLIT[3]]) { const r = parts(re, c, d); if (r && !r[1]) return r; if (r && (!dot || r[1] < dot[1])) dot = r; }                                                  // «A · B»: cada trozo va por su cuenta
        // el texto sin sus adornos de delante (- • ✂), y además sin su puntuación final
        const end = /[\s.:;,…!?*]+$/.exec(c), z1 = end ? end[0] : '', V = [[c1, a1, '']];
        if (z1 && c1.length > z1.length) V.unshift([c1.slice(0, -z1.length), a1, z1]);
        if (a1) V.push([z1 ? c.slice(0, -z1.length) : c, '', z1]);                                                           // («{} × tornillo M3»: la cantidad es parte del texto)
        if (body !== c) V.push([body, m[1], m[3]]);
        C.sort((a, b) => b.n - a.n);
        let tries = 0;
        const run = (L) => { for (const p of L) {
          let g = null, a0, z0; for (const [x, a, z] of V) if ((g = compile(p).exec(x))) { a0 = a; z0 = z; break; }
          if (!g || (p.swap && /[:;.]\s|\s[—·]\s/.test(g[1] || ''))) continue;   // «Canal 1: Alerón derecho» no es «derecho» de todo lo anterior
          let miss = 0;
          const H = []; for (let i = 1; i < g.length; i++) { const h = g[i] || '', x = squeeze(h); if (!x) { H.push(h); continue; } const r = T(x, d + 1); miss += r[1]; H.push(h.replace(/^(\s*)[\s\S]*?(\s*)$/, (_, a, b) => a + '\u0002' + b).replace('\u0002', () => r[0])); }
          if (p.d) dig = true;
          let t = fill(p.v, H); if (p.up && /^[^\p{L}]*\p{Ll}/u.test(g[0])) t = t.replace(LOW, (_, a, b) => a + b.toLowerCase());
          if (p.swap && /^\p{Lu}/u.test(g[0])) t = upFirst(fill(p.v, H.map((h, i) => (i ? h : h.replace(LOW, (_, a, b) => a + b.toLowerCase())))));      // «Elevador derecho» → «Right elevator»
          t = lead(a0) + t + lead(z0);
          if (take(t, miss) || ++tries > 12) break;
        } return best && !best[1]; };
        const weak = C.filter((p) => p.n < 6);                 // «{} de {}», «el {}»: sólo si nada mejor vale
        if (run(C.filter((p) => p.n >= 6))) return best;
        const q = QTY.exec(c); if (q) { const r = T(c.slice(q[0].length), d); if (!r[1]) return [num(q[0]) + r[0], 0]; }
        if (dot) take(dot[0], dot[1]);
        for (const re of SPLIT) { if (SPLIT.indexOf(re) < 4) continue; const r = parts(re, c, d); if (r && take(r[0], r[1])) return best; }
        tries = 0; if (run(weak)) return best;
      }
      let bad = 0; for (const x of c.match(/\p{L}+/gu) || []) { const w = fold(x); if (VES.has(w) || (w.length > 3 && !inVal.has(w) && x !== x.toUpperCase())) bad++; }   // (palabras que no están en ningún texto inglés: nuevas en español, o nombres)
      if (!bad && /[áéíóúñ¿¡]/i.test(c)) bad = 1;
      if (!bad || !best || bad < best[1]) best = [num(c), bad];
      return best;
    }
    // texto completo, con sus espacios de los lados
    function tr(s) {
      let r = cache.get(s); if (r !== undefined) { last = r[1]; return r[0]; }
      last = 0;
      const c = squeeze(s); if (!c) return s;
      const a = /^\s*/.exec(s)[0], b = /\s*$/.exec(s)[0];
      let t = EX.get(c);
      if (t === undefined) {
        let sh = c, N = null;
        if (/\d/.test(c)) { N = []; sh = c.replace(NUM, (m) => { N.push(m); return N.length < 255 ? String.fromCharCode(P0 + N.length - 1) : m; }); }
        const put = (z) => z.replace(PUA, (ch, i) => one(N[ch.charCodeAt(0) - P0], z.slice(i + 1, i + 7)));
        const S = N && shapes.get(sh);
        if (S) t = put(S);
        else {
          dig = false; fuel = 400; const x = T(c, 0); t = x[0];
          last = x[1];
          if (x[1]) { if (missed.size < 5000 && !missed.has(sh)) missed.set(sh, [c, t]); }
          else if (N && S === undefined) { const y = dig ? null : (fuel = 400, T(sh, 0)); if (shapes.size > 4000) shapes.clear(); shapes.set(sh, y && !y[1] && put(y[0]) === t ? y[0] : false); }
        }
      }
      r = a + t + b;
      if (cache.size > 8000) cache.clear();
      cache.set(s, [r, last]);
      return r;
    }
    const check = (s) => { const c = squeeze(s); fuel = 400; return c && LET.test(c) ? T(c, 0)[1] : 0; };
    return { tr, check, words, left: () => last, VES, size: Object.keys(dic).length, misses: () => [...missed.values()], clearMisses: () => { missed.clear(); cache.clear(); }, known: (w) => inVal.has(fold(w)), looksSpanish: (s) => words(s).filter((w) => VES.has(w)) };
  }
  root.MechI18n = { createEngine };
  if (typeof document === 'undefined') return;

  // ------------------------------------------------------------------ la página
  const D = document, H = D.documentElement, KEY = 'mech3d.plane.lang', HERE = D.currentScript ? D.currentScript.src : location.origin + '/static/plane/i18n.js', t0 = performance.now();
  const ATTR = ['title', 'placeholder', 'aria-label', 'alt', 'label', 'aria-valuetext', 'data-tip', 'data-tn', 'aria-description'], ANY = ATTR.map((a) => `[${a}]`).join(',');
  const okL = (l) => (/^es/i.test(l || '') ? 'es' : /^en/i.test(l || '') ? 'en' : null);
  let mem = null; try { mem = localStorage.getItem(KEY); } catch { /* ventana privada */ }
  const ask = okL(new URLSearchParams(location.search).get('lang'));
  let lang = ask || okL(mem) || 'en', E = null, loading = null, used = false;
  const rec = new WeakMap(), arec = new WeakMap(), st = { nodes: 0, ms: 0, runs: 0, loadMs: 0, firstMs: 0 };
  const remember = () => { try { localStorage.setItem(KEY, lang); } catch { /* igual */ } };
  if (ask) remember();
  H.lang = lang;

  const css = D.createElement('style');
  css.textContent = `html.i18n-wait body>*{visibility:hidden!important}`;
  H.append(css);

  const own = (p) => !!p && p.nodeType === 1 && !!p.closest('[translate="no"]');            // textos que ya vienen en su idioma
  const SKIP = { SCRIPT: 1, STYLE: 1, TEXTAREA: 1, NOSCRIPT: 1 };
  // «pega el alma (<b>3</b>), y los tacos (<b>5</b>) por dentro»: se traduce la frase entera, con los números como huecos, y se reparte otra vez
  function mixed(p) {
    const K = [...p.childNodes], T = [], c = [];
    for (const k of K) {
      if (k.nodeType === 3) { const r = rec.get(k), v = r && r[1] === k.data ? r[0] : k.data; if (T.length && typeof T[T.length - 1] !== 'string') { c[c.length - 1] += v; T[T.length - 1].push([k, v]); } else { T.push([[k, v]]); c.push(v); } }
      else if (k.nodeType === 1 && (!LET.test(k.textContent) || !k.childElementCount && k.textContent.length < 40)) { T.push('#'); c.push(String.fromCharCode(0xE100 + T.length)); } else if (k.nodeType !== 8) return false;
    }
    if (T.length < 2 || T.length > 200) return false;
    const t = E.tr(c.join('')); if (E.left()) return false;
    const out = t.split(/([\uE100-\uE1FF])/), marks = c.filter((x, i) => T[i] === '#');
    if (out.filter((x, i) => i % 2).join('') !== marks.join('')) return false;                   // los números cambiaron de orden
    let j = 0, txt = '';
    const put = (G) => G.forEach(([k, v], i) => { const z = i ? '' : txt; rec.set(k, [v, z]); if (k.data !== z) k.data = z; });
    const seg = out.filter((x, i) => !(i % 2)), G = []; for (let i = 0, open = true; i < T.length; i++) { if (T[i] === '#') { if (open) G.push(null); open = true; } else { G.push(T[i]); open = false; } if (i === T.length - 1 && open) G.push(null); }
    if (G.some((g, i) => !g && (seg[i] || '').trim()) || G.length !== seg.length) return false;
    for (const g of G) { txt = seg[j++]; if (g) put(g); }
    return true;
  }
  function text(n) {
    const v = n.data, r = rec.get(n);
    if (lang === 'en') {
      if (r && r[1] === v) return;
      if (!v || !LET.test(v) && !/\d,\d|\d\.\d{3}/.test(v)) { if (r) rec.delete(n); return; }
      if (n.parentNode && SKIP[n.parentNode.nodeName]) return;
      const p = n.parentNode; if (own(p)) return;
      if (p && p.childNodes.length > 1 && /\(\s*$|^\s*\)/.test(v) && mixed(p)) { st.nodes++; return; }
      const t = E.tr(saved && v.includes(saved[0]) ? v.replace(saved[0], () => saved[1]) : v); st.nodes++;
      if (E.left() && p && p.childNodes.length > 1 && p.childNodes.length < 40 && mixed(p)) return;
      if (t !== v) { rec.set(n, [v, t]); n.data = t; } else if (r) rec.delete(n);
    } else if (r) { if (r[1] === v) n.data = r[0]; rec.delete(n); }
  }
  function attr(el, a) {
    const v = el.getAttribute(a); if (!v) return;
    let r = arec.get(el);
    if (lang === 'en') {
      if (r && r[a] && r[a][1] === v) return;
      if (!LET.test(v)) return;
      if (own(el)) return;
      const t = E.tr(v); st.nodes++;
      if (t !== v) { if (!r) arec.set(el, r = {}); r[a] = [v, t]; el.setAttribute(a, t); } else if (r) delete r[a];
    } else if (r && r[a]) { if (r[a][1] === v) el.setAttribute(a, r[a][0]); delete r[a]; }
  }
  const attrs = (el) => { for (const a of ATTR) if (el.hasAttribute(a)) attr(el, a); };
  function walk(n) {
    if (n.nodeType === 3) return text(n);
    if (n.nodeType !== 1 && n.nodeType !== 9 && n.nodeType !== 11) return;
    if (n.nodeType === 1) { if (n.matches(ANY)) attrs(n); if (!n.firstChild) return; }
    n.querySelectorAll(ANY).forEach(attrs);
    const w = D.createTreeWalker(n, 4); let x; while ((x = w.nextNode())) text(x);
  }
  const mo = new MutationObserver((L) => {
    if (!E) return;
    const a = performance.now();
    for (const m of L) {
      if (m.type === 'childList') m.addedNodes.forEach(walk);
      else if (m.type === 'characterData') { if (m.target.nodeType === 3) text(m.target); } else attr(m.target, m.attributeName);
    }
    st.ms += performance.now() - a; st.runs++;
  });
  const watch = () => { if (!used) { used = true; mo.observe(D, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ATTR }); } };

  // lo que el programa lee de la página sigue en español: textContent devuelve el original
  const tc = Object.getOwnPropertyDescriptor(Node.prototype, 'textContent');
  Object.defineProperty(Node.prototype, 'textContent', { configurable: true, enumerable: true, set: tc.set, get() {
    if (lang !== 'en' || !E) return tc.get.call(this);
    if (this.nodeType === 3) { const r = rec.get(this); return r && r[1] === this.data ? r[0] : this.data; }
    if (this.nodeType !== 1 && this.nodeType !== 11) return tc.get.call(this);
    let s = ''; const w = D.createTreeWalker(this, 4); let x;
    while ((x = w.nextNode())) { const r = rec.get(x); s += r && r[1] === x.data ? r[0] : x.data; }
    return s;
  } });

  // archivos que se bajan: el servidor los escribe en el idioma elegido, y el nombre también
  const DOCS = /\/api\/plane\/(export|(foam|balsa)\/(guide|pdf|svg|dxf)|picasim\/(zip|install))(\?|$)/;
  const f0 = root.fetch;
  root.fetch = function (u, o) { if (lang === 'en' && typeof u === 'string' && DOCS.test(u)) u += (u.includes('?') ? '&' : '?') + 'lang=en'; return f0.call(this, u, o); };
  const FILE = [[/^planos_/, 'plans_'], [/^guia_de_armado_/, 'assembly_guide_'], [/^guia_/, 'guide_'], [/^avion_/, 'airplane_'], [/^avion(?=\.|$)/, 'airplane'], [/^trazado_/, 'layout_'], [/^plancha/, 'sheet'], [/^leeme(?=\.)/i, 'README']];
  // Entrenador_1_m_planos_A4.pdf → Trainer_1_m_plans_A4.pdf
  const MID = { planos: 'plans', guia_de_armado: 'assembly_guide', medidas: 'measurements', picasim: 'picasim', laser: 'laser', prueba: 'test', plano: 'plan', plantillas: 'templates' };
  const fileName = (s) => {
    for (const [a, b] of FILE) if (a.test(s)) return s.replace(a, b);
    const m = /^(.*?)(?:_(planos|guia_de_armado|medidas|picasim|laser|prueba|plano|plantillas)(_[^.]*)?)?(\.\w+)$/.exec(s); if (!m || !E) return s;
    const n = m[1].replace(/_/g, ' ').replace(/(\d) (\d)/g, '$1,$2'), t = E.check(n) ? m[1] : E.tr(n).normalize('NFD').replace(/[\u0300-\u036f]/g, '').replace(/[^a-zA-Z0-9]+/g, '_').replace(/^_|_$/g, '');
    return (t || m[1]) + (m[2] ? '_' + MID[m[2]] : '') + (m[3] || '').replace(/^_Carta$/, '_Letter') + m[4];
  };
  // (el último, para que «Descargado …» diga el nombre con el que de verdad se guardó)
  let saved = null;
  const dl = Object.getOwnPropertyDescriptor(HTMLAnchorElement.prototype, 'download');
  Object.defineProperty(HTMLAnchorElement.prototype, 'download', { ...dl, set(v) { v = String(v); const n = lang === 'en' ? fileName(v) : v; saved = n !== v ? [v, n] : null; dl.set.call(this, n); } });

  // nombre del avión: se ve traducido si es uno de los nuestros; por dentro sigue igual hasta que lo escribas tú
  function nameBox() {
    const e = D.getElementById('d-name'); if (!e) return;
    const p = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value'); let es = null, en = null;
    const show = (v) => { es = en = null; let t = v; if (lang === 'en' && E && v && E.looksSpanish(v).length && !E.check(v)) { t = E.tr(v); es = v; en = t; } p.set.call(e, t); };
    Object.defineProperty(e, 'value', { configurable: true, get() { const v = p.get.call(e); return es !== null && v === en ? es : v; }, set(v) { show(String(v ?? '')); } });
    nameBox.again = () => show(e.value); nameBox.again();
  }

  function load() {
    return loading ||= (async () => {
      const a = performance.now(), v = new URL(HERE).search;
      const L = await Promise.all(['en'].map((n) => f0(new URL(`data/i18n/${n}.json${v}`, HERE)).then((r) => { if (!r.ok) throw new Error(n + ' ' + r.status); return r.json(); })));
      st.loadMs = performance.now() - a; const b = performance.now();
      E = createEngine(Object.assign({}, ...L)); st.buildMs = performance.now() - b;
    })().catch((e) => { loading = null; console.warn('i18n:', e.message); });
  }
  function apply() { const a = performance.now(); if (E) walk(D); if (E && nameBox.again) nameBox.again(); st.firstMs = performance.now() - a; H.lang = E ? lang : 'es'; paint(); }
  function paint() { D.querySelectorAll('.langsw button').forEach((b) => { const es = lang === 'es'; b.dataset.l = es ? 'en' : 'es'; b.querySelector('.n').textContent = es ? 'ES' : 'EN'; b.setAttribute('aria-label', es ? 'Idioma: español. Switch to English' : 'Language: English. Cambiar a español'); b.dataset.tip = es ? 'Switch to English' : 'Cambiar a español'; }); }
  async function set(l) {
    l = okL(l); if (!l || l === lang) return;
    if (l === 'en') { await load(); if (!E) return; }
    lang = l; remember(); watch(); apply();
    root.dispatchEvent(new CustomEvent('mech3d-lang', { detail: { lang } }));
  }
  function button() {
    if (D.querySelector('.langsw')) return paint();
    const bar = D.getElementById('bar'); if (!bar) return;
    const b = D.createElement('span'); b.className = 'langsw'; b.setAttribute('translate', 'no'); 
    b.innerHTML = '<button type="button" class="u-ib" data-l="es"><svg class="ic" viewBox="0 0 24 24" aria-hidden="true" focusable="false"><path d="M3 12a9 9 0 1 0 18 0a9 9 0 1 0 -18 0z M3 12h18 M12 3c2.6 2.6 3.8 5.6 3.8 9s-1.2 6.4-3.8 9c-2.6-2.6-3.8-5.6-3.8-9S9.4 5.6 12 3z"/></svg><span class="n">EN</span></button>';
    b.addEventListener('click', (e) => { const x = e.target.closest('button'); if (x) set(x.dataset.l); });
    bar.insertBefore(b, D.getElementById('p-ui')); paint();
  }
  const show = () => H.classList.remove('i18n-wait');
  const ready = new Promise((ok) => {
    const dom = () => { nameBox(); button(); };
    if (D.readyState === 'loading') D.addEventListener('DOMContentLoaded', dom); else dom();
    if (lang === 'es') { ok(); return; }
    H.classList.add('i18n-wait'); const late = setTimeout(show, 4000);   // si el diccionario no llega, la página se ve en español
    watch();
    load().then(() => { apply(); clearTimeout(late); show(); st.readyMs = performance.now() - t0; ok(); });
  });
  root.i18n = { ready, lang: () => lang, set, t: (s) => (lang === 'en' && E ? E.tr(String(s)) : s), engine: () => E, misses: () => (E ? E.misses() : []), stats: () => ({ ...st }),
    // un documento HTML hecho por el programa (hoja de medidas) → en el idioma puesto
    html(h) {
      if (lang !== 'en' || !E) return h;
      const d = new DOMParser().parseFromString(h, 'text/html'), w = d.createTreeWalker(d, 4); let x;
      d.querySelectorAll(ANY).forEach((el) => { for (const a of ATTR) if (el.hasAttribute(a)) el.setAttribute(a, E.tr(el.getAttribute(a))); });
      while ((x = w.nextNode())) if (!SKIP[x.parentNode.nodeName]) x.data = E.tr(x.data);
      d.documentElement.lang = 'en';
      return '<!doctype html>' + d.documentElement.outerHTML;
    },
    // para buscadores: el texto en los dos idiomas
    both: (s) => (lang === 'en' && E ? s + ' ' + E.tr(String(s)) : s),
    // lo mismo para un trozo de la página
    textOf(el) { const w = D.createTreeWalker(el, 4), a = []; let x; while ((x = w.nextNode())) { const r = rec.get(x); if (r) a.push(r[0]); a.push(x.data); } return a.join(' '); } };
})(globalThis);
