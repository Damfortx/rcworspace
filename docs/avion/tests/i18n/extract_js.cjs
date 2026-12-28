// Saca los textos en español de los módulos JS del taller de aviones. Uso: node --expose-internals extract_js.cjs archivo.js… > salida.json
// Cada texto sale como «patrón»: lo fijo tal cual y {} donde va un valor. Las plantillas con HTML se parten por etiquetas (un trozo por nodo de texto o atributo).
const fs = require('fs'), path = require('path');
const acorn = require('internal/deps/acorn/acorn/dist/acorn');
const ATTR = new Set(['title', 'placeholder', 'aria-label', 'alt', 'label', 'data-tip', 'aria-valuetext', 'aria-description']);
const ENT = { amp: '&', lt: '<', gt: '>', quot: '"', nbsp: ' ', '#39': "'" };
const dec = (s) => s.replace(/&(amp|lt|gt|quot|nbsp|#39);/g, (_, k) => ENT[k]);
const H = '\u0001';                                             // hueco

// ¿es una suma de textos? (i + 1 es una cuenta, no un texto)
const hasStr = (n) => (n.type === 'Literal' ? typeof n.value === 'string' : n.type === 'TemplateLiteral' ? true : n.type === 'BinaryExpression' ? n.operator === '+' && (hasStr(n.left) || hasStr(n.right)) : n.type === 'ConditionalExpression' ? hasStr(n.consequent) || hasStr(n.alternate) : n.type === 'LogicalExpression' ? hasStr(n.left) || hasStr(n.right) : false);
// expresión → secuencia: texto | H | {alt:[secuencias]}
function seq(n) {
  if (!n) return null;
  switch (n.type) {
    case 'Literal': return typeof n.value === 'string' ? [n.value] : typeof n.value === 'number' ? [String(n.value)] : null;
    case 'TemplateLiteral': { const o = []; n.quasis.forEach((q, i) => { o.push(q.value.cooked); if (i < n.expressions.length) o.push(...(seq(n.expressions[i]) || [H])); }); return o; }
    case 'BinaryExpression': if (n.operator !== '+' || !hasStr(n)) return null; { const a = seq(n.left), b = seq(n.right); if (!a && !b) return null; return [...(a || [H]), ...(b || [H])]; }
    case 'ConditionalExpression': { const a = seq(n.consequent), b = seq(n.alternate); if (!a && !b) return null; return [{ alt: [a || [H], b || [H]] }]; }
    case 'LogicalExpression': { if (n.operator === '&&') { const b = seq(n.right); return b && [{ alt: [b, ['']] }]; } const a = seq(n.left), b = seq(n.right); if (!a && !b) return null; return [{ alt: [a || [H], b || [H]] }]; }
    case 'ParenthesizedExpression': return seq(n.expression);
    default: return null;
  }
}
const isStr = (n) => ['Literal', 'TemplateLiteral', 'BinaryExpression', 'ConditionalExpression', 'LogicalExpression'].includes(n.type) && seq(n);

function run(s, emit) {
  // estados: {m:'t'|'g'|'q', b: texto acumulado, a: atributo, c: comilla}
  const key = (x) => x.m + '|' + (x.a || '') + '|' + (x.c || '') + '|' + (x.g || '') + '|' + x.b;
  const uniq = (L) => { const m = new Map(L.map((x) => [key(x), x])); return [...m.values()].slice(0, 160); };
  const flush = (x, kind) => { if (x.b.trim()) emit(dec(x.b), kind); };
  const lit = (x, t) => {
    let { m, b, a, c, g } = x;
    for (let i = 0; i < t.length; i++) {
      const ch = t[i];
      if (m === 't') { if (ch === '<' && /[a-zA-Z/!]/.test(t[i + 1] || '')) { flush({ b }, 'text'); b = ''; m = 'g'; g = ''; } else b += ch; }
      else if (m === 'g') { if (ch === '>') { m = 't'; b = ''; g = ''; } else if (ch === '"' || ch === "'") { const q = /([\w-]+)\s*=\s*$/.exec(g); a = q ? q[1] : ''; c = ch; m = 'q'; b = ''; } else g = (g + ch).slice(-40); }
      else if (m === 'q') { if (ch === c) { if (ATTR.has(a)) flush({ b }, 'attr'); m = 'g'; b = ''; a = c = ''; g = ''; } else b += ch; }
    }
    return { m, b, a, c, g };
  };
  const go = (S, L) => { for (const p of L) { if (p.alt) S = uniq(p.alt.flatMap((q) => go(S, q))); else if (p === H) S = S.map((x) => (x.m === 'g' ? x : { ...x, b: x.b + H })); else S = uniq(S.map((x) => lit(x, p))); } return S; };
  for (const x of go([{ m: 't', b: '' }], s)) if (x.m === 't') flush(x, 'text'); else if (x.m === 'q' && ATTR.has(x.a)) flush(x, 'attr');
}

const out = [];
for (const file of process.argv.slice(2)) {
  const src = fs.readFileSync(file, 'utf8'), base = path.basename(file);
  let ast; try { ast = acorn.parse(src, { ecmaVersion: 'latest', sourceType: 'module', locations: true }); } catch (e) { console.error(base, e.message); continue; }
  const visit = (n, par, k) => {
    if (!n || typeof n.type !== 'string') return;
    if (isStr(n)) {
      const skip = par && (par.type === 'ImportDeclaration' || par.type === 'ExportNamedDeclaration' || par.type === 'ExportAllDeclaration' || (par.type === 'Property' && k === 'key' && !par.computed) || (par.type === 'MemberExpression' && k === 'property')
        || (par.type === 'BinaryExpression' && /^[=!]==?$/.test(par.operator)) || par.type === 'SwitchCase' || par.type === 'AssignmentExpression' && k === 'left');
      const cal = par && par.type === 'CallExpression' && k === 'arguments' ? src.slice(par.callee.start, par.callee.end) : '';
      const bad = /(querySelector(All)?|addEventListener|removeEventListener|classList\.\w+|getElementById|matches|closest|createElement(NS)?|createSVG|setProperty|getPropertyValue|startsWith|endsWith|includes|indexOf|split|isOn|hasAttribute|removeAttribute|\$\$?|has|lsGet|lsSet|localStorage\.\w+)$/.test(cal);
      if (!skip) run(seq(n), (t, kind) => out.push({ f: base, l: n.loc.start.line, k: bad ? 'arg' : kind, prop: par && par.type === 'Property' ? (par.key.name || par.key.value) : cal ? cal.split('.').pop() : '', t }));
      inner(n); return;
    }
    kids(n);
  };
  const kids = (n) => { for (const k in n) { const v = n[k]; if (k === 'loc') continue; if (Array.isArray(v)) v.forEach((x) => x && visit(x, n, k)); else if (v && typeof v.type === 'string') visit(v, n, k); } };
  // dentro de una expresión ya tratada: sólo lo que no era texto
  const inner = (n) => {
    if (n.type === 'TemplateLiteral') n.expressions.forEach((e) => (seq(e) ? inner(e) : visit(e, n, 'expr')));
    else if (n.type === 'BinaryExpression') [n.left, n.right].forEach((e) => (seq(e) ? inner(e) : visit(e, n, 'expr')));
    else if (n.type === 'ConditionalExpression') { visit(n.test, n, 'test'); [n.consequent, n.alternate].forEach((e) => (seq(e) ? inner(e) : visit(e, n, 'expr'))); }
    else if (n.type === 'LogicalExpression') { [n.left, n.right].forEach((e, i) => (seq(e) && !(i === 0 && n.operator === '&&') ? inner(e) : visit(e, n, i ? 'expr' : 'test'))); }
  };
  visit(ast, null, '');
}
console.log(JSON.stringify(out));
