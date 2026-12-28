// Taller de aviones RC — simulador en el teléfono: a pantalla completa y horizontal.
// Android deja pedir las dos cosas (al tocar un botón, nunca solo). El iPhone no deja: ahí se pide girar el teléfono.
const D = document, H = D.documentElement;
let mia = false, fuera = false;                 // mia: la pantalla completa la pusimos nosotros; fuera: la persona la quitó, no se vuelve a poner sola
const lado = () => Math.min(screen.width, screen.height);
export const telefono = () => matchMedia('(pointer:coarse)').matches && lado() < 600;
export const dePie = () => matchMedia('(orientation:portrait)').matches;
export const llena = () => !!(D.fullscreenElement || D.webkitFullscreenElement);
export const puede = () => !!((D.fullscreenEnabled || D.webkitFullscreenEnabled) && (H.requestFullscreen || H.webkitRequestFullscreen));
async function gira() { try { if (telefono() && screen.orientation && screen.orientation.lock) await screen.orientation.lock('landscape'); } catch { /* este navegador no deja: se pide girar el teléfono */ } }
/* hay que llamarla dentro del toque: el navegador no la acepta después */
export async function entra() {
  fuera = false; if (llena()) return gira(); if (!puede()) return; mia = true;
  try { await (H.requestFullscreen ? H.requestFullscreen({ navigationUI: 'hide' }) : H.webkitRequestFullscreen()); await gira(); } catch { mia = false; }
}
export const entraSola = () => { if (telefono() && !fuera && !llena()) entra(); };
export function sale() {
  try { if (screen.orientation && screen.orientation.unlock) screen.orientation.unlock(); } catch { /* no estaba fija */ }
  if (mia && llena()) { const r = (D.exitFullscreen || D.webkitExitFullscreen).call(D); if (r && r.catch) r.catch(() => {}); } mia = false;
}
export const cambia = () => { if (llena()) { mia = true; sale(); fuera = true; } else entra(); };
/* avisa al entrar o salir de pantalla completa y al girar; devuelve cómo dejar de avisar */
export function mira(f) {
  const q = matchMedia('(orientation:portrait)'), n = ['fullscreenchange', 'webkitfullscreenchange'], g = () => { if (!llena()) { if (mia) fuera = true; mia = false; } f(); };
  for (const k of n) D.addEventListener(k, g); q.addEventListener('change', f);
  return () => { for (const k of n) D.removeEventListener(k, g); q.removeEventListener('change', f); fuera = false; };
}
