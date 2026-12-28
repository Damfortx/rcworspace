// El Python del taller dentro del navegador (lo maneja engine.js; el código es el mismo del servidor, en engine.zip: ver app/browser.py).
// Pyodide sale de su CDN público, con versión fija y cada archivo comprobado con su huella; nada más puede pedirse a otra web.
// Entra: { id, path, query, headers, body } · Sale: { id, status, headers, body } | { id, error } | { progress, of } | { ready, ms } | { dead }
// Piezas 3D (engine_cad.js, app/browser_cad.py): con ?libs= este mismo worker carga además build123d y OpenCascade y hace «trabajos» { job: [clave, K, k], fmts };
// sin eso sabe planearlos { plan: true } y juntarlos { parts: [[huella, bytes], …] }.
const VERSION = '314.0.8', CDN = `https://cdn.jsdelivr.net/pyodide/v${VERSION}/full/`;
const EZDXF = 'https://files.pythonhosted.org/packages/fb/d7/9f420747a1edf562cabff228f8d1f7a16530ad021ea6f84c775ca15dec9b/ezdxf-1.4.5-py3-none-any.whl';
// [huella, KB que se descargan (comprimidos), KB en memoria]
const FILES = {
  'pyodide.mjs': ['sha256-G7jMFPlAWqp81OAMEu3QqFOd6cwCZhjW7lqWY/Nn3HA=', 7, 18],
  'pyodide.asm.mjs': ['sha256-IlFLi+aYDiigLIsdY4fOjf5mb8Tt+NVHz/Xc4p/02XI=', 262, 1250],
  'pyodide.asm.wasm': ['sha256-4U1JzsqbSg4nTqkY86iY3i04gLblVzps/hoiZ+zHAyk=', 3440, 9598],
  'python_stdlib.zip': ['sha256-K9M5ShRb+75bvJ2darkTaru5hsb+9sFCs6KWIieqXCg=', 2505, 2546],
};
const pkg = (name, version, file_name, sha256, imports) => ({ name, version, file_name, sha256, imports, depends: [], install_dir: 'site', package_type: 'package', unvendored_tests: false });
const PACKAGES = {
  numpy: pkg('numpy', '2.4.6', 'numpy-2.4.6-cp314-cp314-pyemscripten_2026_0_wasm32.whl', 'a292c1f5d7d8a2208cd5e94fc467604c131cabcd2fc14fed6eefde121e7fabdf', ['numpy']),
  // sólo para los DXF (la primera vez que alguien pide uno: 2,6 MB)
  ezdxf: pkg('ezdxf', '1.4.5', EZDXF, '70a79ec7d40990f60453e3c87ffe9f668907ee061cf6f4c0a3794d032ec2b40e', ['ezdxf']),
  fonttools: pkg('fonttools', '4.62.1', 'fonttools-4.62.1-py3-none-any.whl', '0d1516e073fd0a8d8e6d9af46417b6a26209a42518024a18f7085e72d2599605', ['fontTools']),
  pyparsing: pkg('pyparsing', '3.3.2', 'pyparsing-3.3.2-py3-none-any.whl', 'f0dd8225b5f8e945980b400bd465b4b90cb0498a2eede0d9dbea98372f6110c5', ['pyparsing']),
  'typing-extensions': pkg('typing-extensions', '4.15.0', 'typing_extensions-4.15.0-py3-none-any.whl', '4fec68770a05408e668a4fa53d6bf4f0f684b9dacf820c7c5d6e97d3ad225e29', ['typing_extensions']),
};
const LOCK = { info: { abi_version: '2026_0', arch: 'wasm32', platform: 'emscripten_5_0_3', python: '3.14.2' }, packages: PACKAGES };
// OpenCascade para WebAssembly (github.com/yeicor/OCP.wasm, publicado en PyPI): la misma versión que usa el servidor. La dirección está también en ENGINE_CSP (app/public.py).
const OCP = {
  url: 'https://files.pythonhosted.org/packages/07/06/51b08d2894d03c1033d420455e88fcfe469ca2822e7471cc00feb9eb4855/cadquery_ocp_novtk_ocp_wasm-8.0.1.1.post202612122255-cp314-cp314-pyemscripten_2026_0_wasm32.whl',
  sha: 'apNPRA50w6n+E1gDAtIz4lReQI4T6pbmpJRT6JRblcs=', kb: 22748,
};
const NUMPY_KB = 2961, SRC_KB = 650, SRC_OPEN_KB = 2464, LIBS_KB = 480, LIBS_OPEN_KB = 2321, ROOT = '/taller', LIBS = '/libs';

const t0 = performance.now(), real = self.fetch.bind(self), here = new URL(self.location.href), param = here.searchParams, heavy = param.get('libs');
const TOTAL = Object.values(FILES).reduce((s, f) => s + f[1], NUMPY_KB + SRC_KB + (heavy ? OCP.kb + LIBS_KB : 0));
let got = 0, told = 0, py = null, call = null, lost;
const cut = new Promise((_, no) => { lost = no; });                  // una descarga cortada o con otra huella: Pyodide se quedaría esperando para siempre
cut.catch(() => {});
const step = (kb) => {
  got += kb;
  if (got - told > 100 || got >= TOTAL - 1) { told = got; self.postMessage({ progress: Math.min(got, TOTAL), of: TOTAL }); }
};

/* Respuesta que va contando lo que llega (kb = lo que de verdad se descarga; size = lo que ocupa ya abierto). */
function counted(r, kb, size, type) {
  if (!r.ok) throw new Error(`${r.status} ${r.url}`);
  let left = kb;
  const pass = new TransformStream({
    transform(chunk, c) { const n = Math.min(left, chunk.byteLength / 1000 * kb / size); left -= n; step(n); c.enqueue(chunk); },
    flush() { step(left); },
  });
  r.body.pipeTo(pass.writable).catch(lost);
  return new Response(pass.readable, { headers: { 'Content-Type': type || r.headers.get('Content-Type') || 'application/octet-stream' } });
}
const grab = async (name, type) => counted(await real(CDN + name, { integrity: FILES[name][0], mode: 'cors', credentials: 'omit' }), FILES[name][1], FILES[name][2], type);

/* Lo que pide Pyodide por su cuenta: sólo estos archivos, con su huella. */
self.fetch = async (u, o = {}) => {
  const url = String(u && u.url || u);
  if (url === EZDXF) return real(url, { integrity: o.integrity, credentials: 'omit' });
  if (!url.startsWith(CDN)) throw new Error('not allowed: ' + url);
  const name = url.slice(CDN.length);
  if (FILES[name]) return grab(name, name.endsWith('.wasm') ? 'application/wasm' : '').catch((e) => { lost(e); throw e; });
  const p = Object.values(PACKAGES).find((q) => q.file_name === name);
  if (!p || !o.integrity) throw new Error('not allowed: ' + url);
  const r = await real(url, { integrity: o.integrity, credentials: 'omit' });
  return p.name === 'numpy' ? counted(r, NUMPY_KB, NUMPY_KB, 'application/wasm') : r;
};
/* Un módulo con su huella comprobada (import() no sabe comprobarla). */
async function module(name) {
  const u = URL.createObjectURL(new Blob([await (await grab(name)).arrayBuffer()], { type: 'text/javascript' }));
  try { return await import(u); } finally { URL.revokeObjectURL(u); }
}

/* OpenCascade: se comprueba su huella aquí (con «integrity» el navegador no dejaría ver cómo va la descarga) y se saca el único archivo que hace falta. */
async function wheel() {
  const b = await counted(await real(OCP.url, { credentials: 'omit' }), OCP.kb, OCP.kb).arrayBuffer();
  const sha = btoa(String.fromCharCode(...new Uint8Array(await crypto.subtle.digest('SHA-256', b))));
  if (sha !== OCP.sha) throw new Error('OCP: ' + sha);
  self.postMessage({ got: true });                                    // (ya está en la caché: puede arrancar el siguiente worker sin bajarlo otra vez)
  const d = new DataView(b);
  let e = b.byteLength - 22;
  while (d.getUint32(e, true) !== 0x06054b50) e--;
  let p = d.getUint32(e + 16, true);
  for (let n = d.getUint16(e + 10, true); n--;) {
    const packed = d.getUint32(p + 20, true), size = d.getUint32(p + 24, true), nl = d.getUint16(p + 28, true), at = d.getUint32(p + 42, true), name = new TextDecoder().decode(new Uint8Array(b, p + 46, nl));
    if (name.endsWith('.so')) {
      const from = at + 30 + d.getUint16(at + 26, true) + d.getUint16(at + 28, true), out = new Uint8Array(size);
      const rd = new Blob([new Uint8Array(b, from, packed)]).stream().pipeThrough(new DecompressionStream('deflate-raw')).getReader();
      for (let c, i = 0; !(c = await rd.read()).done; i += c.value.length) out.set(c.value, i);
      return [name, out];
    }
    p += 46 + nl + d.getUint16(p + 30, true) + d.getUint16(p + 32, true);
  }
  throw new Error('OCP: vacío');
}

async function start() {
  const libs = heavy && real(new URL(heavy, here)).then((r) => counted(r, LIBS_KB, LIBS_OPEN_KB)).then((r) => r.arrayBuffer()), ocp = heavy && wheel();
  if (heavy) { libs.catch(() => {}); ocp.catch(() => {}); }
  const src = real(new URL(param.get('src'), here)).then((r) => counted(r, SRC_KB, SRC_OPEN_KB)).then((r) => r.arrayBuffer());
  src.catch(() => {});
  const [{ loadPyodide }, asm] = await Promise.all([module('pyodide.mjs'), module('pyodide.asm.mjs')]);
  py = await Promise.race([cut, loadPyodide({ indexURL: CDN, lockFileContents: LOCK, packageBaseUrl: CDN, packages: ['numpy'], createPyodideModule: asm.default, stdout() {}, stderr() {} })]);
  py.unpackArchive(await src, 'zip', { extractDir: ROOT });
  if (heavy) {
    const [name, so] = await ocp;
    py.FS.mkdirTree(LIBS);
    py.FS.writeFile(`${LIBS}/${name}`, so, { canOwn: true });
    py.unpackArchive(await libs, 'zip', { extractDir: LIBS });
    await py.runPythonAsync(`import sys, os; sys.path.insert(0, ${JSON.stringify(LIBS)}); import OCP; os.unlink(${JSON.stringify(`${LIBS}/${name}`)})`);      // (cargado: el archivo, 150 MB, ya sobra)
  }
  call = py.runPython(`
import sys
sys.path.insert(0, ${JSON.stringify(ROOT)})
from app import ${heavy ? 'browser_cad as browser' : 'browser'}
browser.start()
browser`);
  self.postMessage({ ready: true, ms: Math.round(performance.now() - t0), heap: heap() });
}
const heap = () => Math.round(py._module.HEAPU8.length / 1048576);

let english = null;
/* Lo que haga falta antes de calcular: perfiles que no vienen incluidos, el diccionario de inglés y lo de los DXF. */
async function prepare(m) {
  if (m.headers['x-lang'] === 'en') {
    english ||= real(new URL(param.get('en'), here)).then((r) => { if (!r.ok) throw new Error('en.json ' + r.status); return r.arrayBuffer(); }).then((b) => call.keep_english(py.toPy(b)));
    try { await english; } catch (e) { english = null; throw e; }
  }
  if (/\/(foam|balsa)\/dxf$/.test(m.path)) await py.loadPackage(['ezdxf', 'fonttools', 'pyparsing', 'typing-extensions'], { messageCallback() {} });
  const need = call.missing(m.body), ids = need.toJs();
  need.destroy();
  await Promise.all(ids.map(async (id) => {
    const r = await real(`/api/plane/airfoil-file/${encodeURIComponent(id)}`);
    if (r.status === 404) return;                                         // no existe: el propio taller lo dice
    if (!r.ok) throw new Error('perfil ' + id + ' ' + r.status);
    call.keep_airfoil(id, py.toPy(await r.arrayBuffer()));
  }));
}

const ready = start();
ready.catch((e) => self.postMessage({ dead: String(e && e.message || e).slice(-600) }));
let turn = ready;
self.onmessage = ({ data: m }) => {
  turn = turn.then(async () => {
    const t = performance.now();
    try {
      await prepare(m);
      if (m.plan || m.job || m.parts) {
        const cad = heavy ? call : py.pyimport('app.browser_cad');
        if (!m.parts) {
          const r = m.plan ? cad.plan(m.path, m.body) : cad.job(m.path, m.body, ...m.job, py.toPy(m.fmts)), bytes = m.plan ? new TextEncoder().encode(r) : r.toJs().slice();
          if (!m.plan) r.destroy();
          return self.postMessage({ id: m.id, status: 200, headers: {}, body: bytes.buffer, ms: Math.round(performance.now() - t), heap: heap() }, [bytes.buffer]);
        }
        cad.clear();
        for (const [k, b] of m.parts) cad.give(k, py.toPy(b));
      }
      const r = call.call('POST', m.path, py.toPy(m.query), py.toPy(m.headers), m.body), [status, headers, body] = r.toJs({ dict_converter: Object.fromEntries });
      r.destroy();
      const bytes = body.slice();                                         // (fuera de la memoria de Python, para poder entregarla)
      if (m.parts) py.pyimport('app.browser_cad').clear();
      self.postMessage({ id: m.id, status, headers, body: bytes.buffer, ms: Math.round(performance.now() - t), heap: heap() }, [bytes.buffer]);
    } catch (e) {
      const text = String(e && e.message || e).slice(-600);
      // sin memoria, o Pyodide roto: este worker ya no sirve
      self.postMessage({ id: m.id, error: text, fatal: /MemoryError|out of memory|memory access|unreachable|fatally failed|RuntimeError: (null|table)/i.test(text) || !(e instanceof Error && 'type' in e) && e instanceof WebAssembly.RuntimeError, heap: heap() });
    }
  }).catch(() => {});
};
