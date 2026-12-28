// Public version only (served by app/public.py, not part of the local app). Classic script, runs before the page's modules:
//  - gives every calculation an id, so "Cancel" really stops it on the server and the page can say "You are number 2 in line";
//  - quietly retries short "please wait" answers;
//  - tells the visitor when a newer version was published (old and new files are never mixed).
// Other code can check window.MECH3D_PUBLIC (or html[data-public]) to know it is running on the internet.
(() => {
  'use strict';
  const root = document.documentElement, API = '/api/plane/', real = window.fetch.bind(window);
  const mine = (document.querySelector('meta[name="mech3d-version"]') || {}).content || '';
  window.MECH3D_PUBLIC = true;
  root.dataset.public = '1';
  const es = () => (root.lang || 'en').toLowerCase().startsWith('es');
  const T = {
    next: ['You are next in line', 'Eres el siguiente en la cola'],
    line: ['You are number {n} in line', 'Eres el número {n} en la cola'],
    eta: ['about {s} s', 'unos {s} s'],
    old: ['There is a new version of the workshop. Your airplane is saved in this browser.', 'Hay una versión nueva del taller. Tu avión está guardado en este navegador.'],
    reload: ['Reload', 'Recargar'],
  };
  const t = (k, o = {}) => T[k][es() ? 1 : 0].replace(/\{(\w)\}/g, (_, a) => o[a]);
  const sleep = (ms) => new Promise((r) => { setTimeout(r, ms); });

  let pill = null, bar = null;
  // above everything, also above an open dialog (the airplane gallery): a popover lives in the browser's top layer
  const FLOAT = 'position:fixed;inset:auto;margin:0;border:0;left:50%;transform:translateX(-50%);z-index:100000;color:#fff;background:#23314a;box-shadow:0 6px 24px #0009;';
  function lift(e, home) {
    if (!e.isConnected || e.parentNode !== home) home.append(e);
    if (!e.showPopover) return;
    e.popover = 'manual';
    try { if (e.matches(':popover-open')) e.hidePopover(); e.showPopover(); } catch { /* it still shows as a fixed box */ }
  }
  function say(text) {
    if (!text) { if (pill) pill.remove(); pill = null; return; }
    if (!pill) {
      pill = document.createElement('div');
      pill.id = 'pub-line'; pill.setAttribute('role', 'status'); pill.setAttribute('translate', 'no'); pill.dataset.noI18n = '1';
      pill.style.cssText = `${FLOAT}top:64px;padding:10px 18px;border-radius:999px;font:600 15px/1.3 system-ui,sans-serif;pointer-events:none;width:max-content;max-width:calc(100vw - 32px)`;
    }
    if (pill.textContent === text && pill.isConnected) return;
    pill.textContent = text;
    lift(pill, document.body);
  }
  // flying with friends: neither a reload nor a notice until the airplane lands or leaves the room (sim_sala.js and sim_ui.js put these classes)
  const flying = () => root.classList.contains('sala-on') && root.classList.contains('sim-vuela');
  let later = 0;
  const land = (f) => { if (!later) later = setInterval(() => { if (flying()) return; clearInterval(later); later = 0; f(); }, 5000); };
  function outdated() {
    if (flying()) { land(outdated); return; }
    if (bar || !document.body) return;
    bar = document.createElement('div');
    bar.id = 'pub-new'; bar.setAttribute('role', 'status'); bar.setAttribute('translate', 'no'); bar.dataset.noI18n = '1';
    bar.style.cssText = `${FLOAT}bottom:44px;display:flex;gap:14px;align-items:center;padding:10px 12px 10px 18px;border-radius:12px;font:15px/1.35 system-ui,sans-serif;width:max-content;max-width:calc(100vw - 32px)`;
    const s = document.createElement('span'), b = document.createElement('button');
    s.textContent = t('old'); b.type = 'button'; b.textContent = t('reload');
    b.style.cssText = 'min-height:40px;padding:6px 16px;font:600 15px system-ui,sans-serif;border:0;border-radius:8px;background:#5aa9ff;color:#04101f;cursor:pointer';
    b.onclick = () => location.reload();
    bar.append(s, b);
    // (with a dialog open, only what is inside it can be clicked)
    const open = [...document.querySelectorAll('dialog[open]')].pop();
    lift(bar, open || document.body);
    if (open) open.addEventListener('close', () => lift(bar, document.body), { once: true });
  }
  // ---- after publishing, nobody keeps old parts: a tab that was already open learns about the new version by itself, throws away what it had calculated and reloads.
  // The airplane is not lost: the workshop saves every change in this browser (localStorage), and that is never touched here.
  let gone = false, asked = 0, touched = Date.now();
  for (const e of ['pointerdown', 'keydown', 'wheel']) window.addEventListener(e, () => { touched = Date.now(); }, { capture: true, passive: true });
  async function latest(max = 4000) {                              // true = there is a newer version
    if (gone || !mine) return gone;
    asked = Date.now();
    try { const c = new AbortController(), k = setTimeout(() => c.abort(), max), r = await real('/healthz', { cache: 'no-store', signal: c.signal }); clearTimeout(k); const v = (await r.json()).version || r.headers.get('X-App-Version') || ''; gone = r.ok && /^[0-9a-f]{12}$/.test(v) && v !== mine; } catch { /* offline, or being published right now: ask again later */ }
    return gone;
  }
  async function fresh() {
    try { for (const n of await caches.keys()) if (n.startsWith('mech3d ')) await caches.delete(n); } catch { /* no permission: the names carry the version anyway */ }
    location.reload();
  }
  const busy = () => !!pill || !!document.querySelector('dialog[open]') || /^(INPUT|TEXTAREA|SELECT)$/.test((document.activeElement || {}).tagName || '') || /(radio|fold|trace)-on/.test((document.body || {}).className || '');
  async function look(back) { if (document.hidden || (!gone && Date.now() - asked < 60000)) return; if (!await latest()) return; if (flying()) { land(() => look(false)); return; } if (!busy() && (back || Date.now() - touched > 45000)) fresh(); else outdated(); }
  document.addEventListener('visibilitychange', () => { if (!document.hidden) look(true); });
  window.addEventListener('pageshow', (e) => { if (e.persisted) look(true); });
  setInterval(() => look(false), 300000);
  // downloading from a tab left open: first make sure the parts are today's
  const DOWN = '#b-export-top,#s-down,[data-act="export"],[data-s="zip"],[data-s="pdf"],[data-s="guide"]';
  let pass = false;
  document.addEventListener('click', async (e) => {
    const b = e.target.closest && e.target.closest(DOWN); if (!b || pass || !mine || Date.now() - asked < 30000 && !gone) return;
    e.preventDefault(); e.stopImmediatePropagation();
    if (await latest(1500)) { fresh(); return; }
    pass = true; try { b.click(); } finally { pass = false; }
  }, true);

  // a module that is loaded later (folding, tracing…) no longer exists after publishing: say it instead of failing in silence
  window.addEventListener('unhandledrejection', (e) => { if (/dynamically imported module|importing a module script|module script failed/i.test(String(e.reason && e.reason.message))) outdated(); });
  window.addEventListener('error', (e) => { if (e.target && e.target.tagName === 'SCRIPT' && /\/(s\/[^/]+|a)\//.test(e.target.src || '')) outdated(); }, true);      // (only our own: Cloudflare adds a script that our security policy blocks)

  window.addEventListener('mech3d-old', outdated);                // (deploy/carga.js: el servidor contestó que ese archivo ya no existe)

  async function watch(id, alive) {
    await sleep(700);
    while (alive()) {
      let q = null;
      try { q = await (await real(`${API}queue?job=${id}`, { cache: 'no-store' })).json(); } catch { /* offline: the request itself will say so */ }
      if (!alive()) break;
      say(q && q.state === 'waiting' ? (q.position > 1 ? t('line', { n: q.position }) : t('next')) + (q.eta_s ? ` · ${t('eta', { s: q.eta_s })}` : '') : '');
      await sleep(1500);
    }
    say('');
  }

  window.fetch = async (input, init = {}) => {
    const url = typeof input === 'string' ? input : input instanceof URL ? input.href : null;
    const path = url && new URL(url, location.href);
    if (!path || path.origin !== location.origin || !path.pathname.startsWith(API)) return real(input, init);
    const heavy = /\/(build|export|guide|fold|trace|zip|balsa(\/\w+)?)$/.test(path.pathname);
    for (let n = 0; ; n++) {
      const id = (crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(36).slice(2, 12)}`), headers = new Headers(init.headers || {});
      headers.set('X-Job', id); headers.set('X-Lang', es() ? 'es' : 'en');
      let live = true;
      const stop = () => { if (live) navigator.sendBeacon(`${API}cancel?job=${id}`); };
      if (init.signal) init.signal.addEventListener('abort', stop, { once: true });
      if (heavy) watch(id, () => live);
      let r;
      try { r = await real(input, { ...init, headers }); } finally { live = false; if (init.signal) init.signal.removeEventListener('abort', stop); }
      const v = r.headers.get('X-App-Version');
      if (v && mine && v !== mine) outdated();
      const wait = +r.headers.get('Retry-After');
      // (a long line: the server answers every couple of minutes and we go back to the same place)
      const inLine = r.status === 503 && wait === 1 && n < 60;
      if (inLine || ((r.status === 429 || r.status === 503) && wait && wait <= 5 && n < 3)) {
        await sleep(wait * 1000 + Math.random() * 400);
        if (init.signal && init.signal.aborted) throw new DOMException('Aborted', 'AbortError');
        continue;
      }
      return r;
    }
  };
})();
