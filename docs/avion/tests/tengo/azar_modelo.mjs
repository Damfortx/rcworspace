// La cuenta independiente de azar.mjs y fuera.mjs
/* hélice: P = Kp·D⁴·paso·rpm³ (pies y miles de vueltas; 1,2 entre APC E y las normales). Empuje: la fórmula de G. Staples. Motor: KV, y una resistencia por peso y KV sacada de fichas corrientes (2212 1000: 0,09 Ω; 2212 2200: 0,03; 3542 1000: 0,03; 1806 2300: 0,09) */
const KP = 0.8, KT = 0.76;      // el 1,11 de APC y el 1 de Staples dan de más en los ensayos: bajados hasta que la mediana es 1; la forma (diámetro, paso, vueltas) no se ajusta
export function otra(kv, g, V, D, P) {
  const R = 0.09 * (1000 / kv) ** 1.5 * (50 / g) ** 1.2 + 0.01, I0 = 0.6 * (g / 50) * (kv / 1000); let a = 0, b = kv * V / 1000;
  for (let i = 0; i < 60; i++) { const n = (a + b) / 2, I = (V - n * 1000 / kv) / R, Pm = (I - I0) * n * 1000 / kv; if (Pm > KP * (D / 12) ** 4 * (P / 12) * n ** 3) a = n; else b = n; }
  const n = (a + b) / 2, A = (V - n * 1000 / kv) / R; return { A, W: A * V, rpm: n * 1000, T: KT * 4.392e-8 * n * 1000 * D ** 3.5 / Math.sqrt(P) * 4.233e-4 * n * 1000 * P * 101.97 };
}
