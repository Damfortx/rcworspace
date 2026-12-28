// El cálculo de «Ver la fuerza del ala» fuera del hilo de la página: entra {id, model}, sale {id, r} o {id, error}. Todo está en fuerza_calc.js.
import { analyse } from './fuerza_calc.js?v=1';
self.onmessage = (e) => { const { id, model } = e.data; try { self.postMessage({ id, r: analyse(model) }); } catch (err) { self.postMessage({ id, error: String(err && err.message || err) }); } };
