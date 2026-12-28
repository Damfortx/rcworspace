// Motor de la página en node, para comparar con mech3d/i18n.py. Entrada: JSON de textos; salida: JSON [[texto, traducción, faltan]…]
const fs = require('fs'), path = require('path'), vm = require('vm');
const dir = path.join(__dirname, '../../../../app/static/plane');
vm.runInThisContext(fs.readFileSync(path.join(dir, 'i18n.js'), 'utf8'), 'i18n.js');
const t0 = performance.now(), E = MechI18n.createEngine(JSON.parse(fs.readFileSync(path.join(dir, 'data/i18n/en.json'), 'utf8'))), t1 = performance.now();
const L = JSON.parse(fs.readFileSync(0, 'utf8')), out = L.map((s) => [E.tr(s), E.check(s)]), t2 = performance.now();
console.log(JSON.stringify({ build: t1 - t0, ms: t2 - t1, out }));
