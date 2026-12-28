"""Engranajes cilindricos segun norma (unidades: mm, grados).

Normas y fuentes usadas (ver tambien los docstrings de cada funcion):
  * ISO 53:1998 / DIN 867  cremallera de referencia: alpha=20 grados, ha*=1.0, hf*=1.25 (c*=0.25), radio de la esquina del cortador rho=0.38 m.
  * ISO 54:1996            serie de modulos (preferente I, secundaria II; empieza en 1 mm).  Por debajo de 1 mm: serie fina usual (DIN 780), solo rotulada como tal.
  * ISO 21771:2007 / DIN 3960  geometria del engranaje cilindrico evolvente (rectos y helicoidales): d=m z, db=d cos(alpha),
                           espesor s=m(pi/2+2 x tan alpha), da=d+2m(ha*+x), df=d-2m(hf*-x), distancia de trabajo, razon de contacto,
                           longitud de tangente base W_k, zmin real = z_g cos^3(beta).
  * Buckingham / Litvin    generacion del flanco y del filete de raiz como ENVOLVENTE de la cremallera cortadora rodando sin deslizar
                           sobre la circunferencia primitiva (el flanco recto da la evolvente; la esquina redondeada, el filete trocoidal;
                           flanco y filete empalman tangentes por construccion).

Convencion de fase (NO cambiar; el cliente la usa): en el plano medio de la pieza hay un DIENTE centrado en el angulo local 0 (eje +X);
los dientes son simetricos.  Para la corona interna tambien: un DIENTE (material) centrado en +X; los huecos quedan en (k+1/2)*360/z.

La geometria se genera en el plano TRANSVERSAL (modulo mt = mn/cos(beta), alpha_t = atan(tan(alpha_n)/cos(beta)), x_t = x_n cos(beta));
los helicoidales son la extrusion con torsion de ese perfil.
"""
import math
from functools import lru_cache

import numpy as np
from build123d import Part, Polygon, extrude, Cylinder, Box, Pos, Rot, Align, Axis, Plane

# ------------------------------------------------------------------ constantes normalizadas
HA_STAR = 1.0          # ISO 53: altura de cabeza de la cremallera de referencia / m
HF_STAR = 1.25         # ISO 53: altura de pie / m  (holgura de cabeza c* = 0.25)
RHO_STAR = 0.38        # ISO 53: radio de la esquina de la cremallera (cortador) / m  -> filete trocoidal en la raiz
TIP_MIN = 0.2          # espesor minimo de cabeza sa >= 0.2 m (si no, se acorta la cabeza)
C_MIN_STAR = 0.1       # holgura radial de fondo minima admitida c >= 0.1 m (DIN 3960: 0.1..0.3 m); por debajo la cabeza de un engranaje penetra la raiz del otro
TIP_SHORT_C_STAR = 0.1 # holgura de fondo c/m a la que se lleva el acortamiento de cabeza k m (DIN 3960) de un par igual cuando c < C_MIN_STAR m
ALPHA_CHOICES = (14.5, 20.0, 25.0)
# ISO 54:1996 (m >= 1) serie preferente I; por debajo de 1 mm la serie fina usual (DIN 780) pedida para el editor
ISO54_I = (0.3, 0.4, 0.5, 0.6, 0.8, 1.0, 1.25, 1.5, 2.0, 2.5, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0, 16.0, 20.0, 25.0, 32.0, 40.0, 50.0)
ISO54_II = (0.35, 0.7, 0.9, 1.125, 1.375, 1.75, 2.25, 2.75, 3.5, 4.5, 5.5, 6.5, 7.0, 9.0, 11.0, 14.0, 18.0, 22.0, 28.0, 36.0, 45.0)
Z_PRACTICAL_FACTOR = 14.0 / (2.0 / math.sin(math.radians(20.0)) ** 2)     # 14 dientes para 20 grados (socavado leve admitido)


# ------------------------------------------------------------------ matematica de la evolvente
def _inv(a: float) -> float:
    return math.tan(a) - a


inv = _inv


def inv_angle(v: float) -> float:
    """Angulo a (rad) con inv(a) = tan(a) - a = v   (Newton)."""
    if v <= 0.0:
        return 0.0
    a = min((3.0 * v) ** (1.0 / 3.0), 1.45)
    for _ in range(80):
        t = math.tan(a)
        f = t - a - v
        d = t * t
        if d < 1e-16:
            break
        na = a - f / d
        if na <= 0.0:
            na = a / 2.0
        if na >= math.pi / 2:
            na = (a + math.pi / 2) / 2.0
        if abs(na - a) < 1e-14:
            a = na
            break
        a = na
    return a


def iso54(m: float):
    """(en_serie: bool, texto). Serie I preferente, serie II secundaria (ISO 54:1996).  Los modulos < 1 mm (0.3 ... 0.8) proceden de la serie fina
    usual DIN 780 (ISO 54 empieza en 1 mm; no se pudo contrastar con el texto de la norma): se aceptan, pero rotulados como DIN 780.  Los de la serie
    fina secundaria DIN 780 (0.35, 0.7, 0.9) se consideran fuera de la serie."""
    for s in ISO54_I:
        if abs(m - s) < 1e-9:
            if s < 1.0:
                return True, "sí, serie fina usual DIN 780 (m < 1: no figura en ISO 54, que empieza en 1 mm)"
            return True, "sí (serie I, preferente)"
    for s in ISO54_II:
        if abs(m - s) < 1e-9:
            if s < 1.0:
                return False, "no: fuera de la serie ISO 54 (m < 1; solo figura en la serie fina secundaria DIN 780)"
            return True, "sí (serie II, no preferente)"
    return False, "no: fuera de la serie ISO 54"


def nearest_iso54(m: float) -> float:
    return min(ISO54_I, key=lambda s: abs(math.log(s / m)))


def z_g(alpha_deg: float = 20.0, ha_star: float = HA_STAR) -> float:
    """Dientes limite teorico sin socavado, rectos: z_g = 2 ha* / sin^2(alpha)  (17.1 para 20 grados)."""
    return 2.0 * ha_star / math.sin(math.radians(alpha_deg)) ** 2


def z_min_real(alpha_deg: float = 20.0, beta_deg: float = 0.0) -> float:
    """zmin real de un helicoidal: z_g cos^3(beta)  (ISO 21771)."""
    return z_g(alpha_deg) * math.cos(math.radians(beta_deg)) ** 3


def z_practical(alpha_deg: float = 20.0, beta_deg: float = 0.0) -> float:
    """Limite practico (se admite socavado leve): 14 dientes a 20 grados (= 0.82 z_g)."""
    return z_min_real(alpha_deg, beta_deg) * Z_PRACTICAL_FACTOR


def auto_shift(z, alpha=20.0, beta=0.0, internal=False):
    """Coeficiente de desplazamiento normal x_n minimo que evita el socavado de un engranaje externo con z dientes:
    x = (z_g - z)/z_g con z_g = z_min real (y el limite exacto del modelo con filete trocoidal rho=0.38 m). 0 si no hace falta."""
    if internal:
        return 0.0
    g = get_gear(1.0, int(z), float(alpha), float(beta), 0.0, True, 0.0, 0.0, False, 0.0)
    return max(0.0, g.x)


def transverse(module_n, alpha_n_deg=20.0, beta_deg=0.0, x_n=0.0):
    """Datos transversales de un helicoidal: (mt, alpha_t [rad], x_t, beta_b [rad])."""
    b = math.radians(beta_deg)
    an = math.radians(alpha_n_deg)
    cb = math.cos(b)
    at = math.atan(math.tan(an) / cb)
    return module_n / cb, at, x_n * cb, math.atan(math.tan(b) * math.cos(at))


# ------------------------------------------------------------------ utilidades de polilineas
def _nseg_arc(R, dang, tol):
    """Segmentos para aproximar un arco de radio R y angulo dang con flecha <= tol."""
    if R <= tol or dang <= 0:
        return 1
    k = max(1e-4, min(1.0, 1.0 - tol / R))
    return max(1, int(math.ceil(abs(dang) / (2.0 * math.acos(k)))))


def _seg_hit(p1, p2, p3, p4):
    d1x, d1y = p2[0] - p1[0], p2[1] - p1[1]
    d2x, d2y = p4[0] - p3[0], p4[1] - p3[1]
    den = d1x * d2y - d1y * d2x
    if abs(den) < 1e-18:
        return None
    ex, ey = p3[0] - p1[0], p3[1] - p1[1]
    t = (ex * d2y - ey * d2x) / den
    s = (ex * d1y - ey * d1x) / den
    if 0.0 <= t <= 1.0 and 0.0 <= s <= 1.0:
        return t, s
    return None


def _remove_loops(P):
    """Quita los lazos (auto-intersecciones) de una polilinea abierta: cada lazo se sustituye por su punto de cruce."""
    P = [tuple(map(float, p)) for p in P]
    for _ in range(50):
        found = None
        n = len(P)
        for i in range(n - 3):
            best = None
            for j in range(i + 2, n - 1):
                h = _seg_hit(P[i], P[i + 1], P[j], P[j + 1])
                if h is not None:
                    best = (j, h)          # el ultimo j: se elimina el lazo mas grande que parte de i
            if best is not None:
                found = (i, best[0], best[1])
                break
        if found is None:
            break
        i, j, (t, s) = found
        X = (P[i][0] + t * (P[i + 1][0] - P[i][0]), P[i][1] + t * (P[i + 1][1] - P[i][1]))
        P = P[:i + 1] + [X] + P[j + 1:]
    return P


def _dp(P, eps, keep=()):
    """Douglas-Peucker: simplifica la polilinea P (N,2) con desviacion maxima eps; los indices de `keep` (y los extremos) se conservan.
    Todos los vertices resultantes son vertices originales (estan sobre la curva)."""
    n = len(P)
    if n <= 2:
        return np.arange(n)
    mand = sorted(set([0, n - 1] + [int(k) for k in keep if 0 <= k < n]))
    out = [mand[0]]
    for a, b in zip(mand[:-1], mand[1:]):
        stack = [(a, b)]
        sel = []
        while stack:
            i, j = stack.pop()
            if j <= i + 1:
                continue
            seg = P[j] - P[i]
            L = math.hypot(seg[0], seg[1])
            d = P[i + 1:j] - P[i]
            if L < 1e-15:
                dist = np.hypot(d[:, 0], d[:, 1])
            else:
                dist = np.abs(d[:, 0] * seg[1] - d[:, 1] * seg[0]) / L
            k = int(np.argmax(dist))
            if dist[k] > eps:
                m = i + 1 + k
                sel.append(m)
                stack.append((i, m))
                stack.append((m, j))
        out.extend(sorted(sel))
        out.append(b)
    return np.array(sorted(set(out)))


# ------------------------------------------------------------------ geometria normalizada de un engranaje
class GearGeom:
    """Engranaje cilindrico (recto o helicoidal, externo o corona interna) con TODOS sus datos normalizados y su contorno.

    module:  modulo normal mn (mm).  pressure_angle: alpha_n (grados).  helix_angle: beta (grados, magnitud).
    shift:   coeficiente de desplazamiento de perfil x_n (positivo = cremallera mas lejos del centro en un engranaje externo; en la
             corona interna positivo = cremallera hacia el centro, dientes de la corona mas gruesos; convencion DIN 3960).
    shift_auto: si z < z_g evita el socavado: x = max(x, (z_g - z)/z_g) (y, ademas, el limite exacto del modelo con filete rho).
    backlash: juego circunferencial jt del PAR (mm) cuando los dos engranajes usan el mismo valor: cada diente se adelgaza jt/2 en la
             circunferencia primitiva (jt/4 por flanco).
    tip_relief: radio del redondeo de la arista de cabeza (mm; 0 = sin).
    internal: corona interna (la cremallera cortadora queda por dentro; da hacia el centro).
    tip_short: acortamiento de cabeza k m (DIN 3960) para un engranaje externo: da = d + 2 m (ha* + x - k).  Se calcula con el compañero de referencia:
             el par IGUAL (mismo z y x; solo si x > 0) o, si mate_teeth >= 4, un compañero de mate_teeth dientes (desplazamiento mate_x, o el automatico
             contra el socavado si shift_auto y mate_x es None, o 0).  Si la holgura de fondo c = a_w - ra - rf_compañero quedaria < 0.1 m (la cabeza
             interfiere con la raiz del compañero), se acorta ra hasta c = 0.1 m.  Con c suficiente no hace nada (da = d + 2 m (ha* + x) como en la formula).
    """

    def __init__(self, module, teeth, pressure_angle=20.0, helix_angle=0.0, shift=0.0, shift_auto=False, backlash=0.0,
                 tip_relief=0.0, internal=False, face=0.0, ha_star=HA_STAR, hf_star=HF_STAR, rho_star=RHO_STAR, tip_min=TIP_MIN, tip_short=True, mate_teeth=0, mate_x=None):
        z = int(round(teeth))
        if z < 3:
            raise ValueError("el engranaje necesita al menos 3 dientes")
        if module <= 0:
            raise ValueError("el módulo debe ser > 0")
        self.z = z
        self.internal = bool(internal)
        self.mn = float(module)
        self.alpha_n_deg = float(pressure_angle)
        self.alpha_n = math.radians(pressure_angle)
        self.beta_deg = abs(float(helix_angle))
        self.beta = math.radians(self.beta_deg)
        cb = math.cos(self.beta)
        self.mt = self.mn / cb
        self.alpha_t = math.atan(math.tan(self.alpha_n) / cb)
        self.beta_b = math.atan(math.tan(self.beta) * math.cos(self.alpha_t))
        self.face = float(face)
        self.ha_star, self.hf_star, self.rho_star = float(ha_star), float(hf_star), float(rho_star)
        self.ha, self.hf, self.rho = self.ha_star * self.mn, self.hf_star * self.mn, self.rho_star * self.mn
        self.rp = self.mt * z / 2.0
        self.rb = self.rp * math.cos(self.alpha_t)
        self.d, self.db = 2.0 * self.rp, 2.0 * self.rb
        self.pt = math.pi * self.mt
        self.pn = math.pi * self.mn
        self.pbt = math.pi * self.mt * math.cos(self.alpha_t)
        self.pbn = math.pi * self.mn * math.cos(self.alpha_n)
        self.sig = -1.0 if self.internal else 1.0
        self.t_red = float(backlash) / 2.0
        self.backlash = float(backlash)
        self.tip_relief = max(0.0, float(tip_relief))
        self.tip_min = float(tip_min) * self.mn
        self.tip_short = bool(tip_short) and not self.internal
        self.mate_teeth = int(mate_teeth or 0) if (not self.internal and int(mate_teeth or 0) >= 4) else 0
        self.mate_x = None if mate_x is None else float(mate_x)
        self._xm = 0.0                                  # desplazamiento (normal) supuesto del compañero para el acortamiento de cabeza
        if self.mate_teeth and self.tip_short:
            if self.mate_x is not None:
                self._xm = self.mate_x
            elif shift_auto:
                self._xm = max(0.0, get_gear(self.mn, self.mate_teeth, self.alpha_n_deg, self.beta_deg, 0.0, True, 0.0, 0.0, False, 0.0, False).x)
        self.tol = 0.006 * max(1.0, math.sqrt(self.mn))        # flecha maxima de las cuerdas (mm): muy por debajo de la resolucion FDM
        if z > 80:                                  # engranajes grandes: tolerancia algo mayor (menos caras)
            self.tol *= math.sqrt(z / 80.0)
        if self.beta_deg > 0:                       # helicoidales: cada arista se convierte en una superficie torcida (mas lentas)
            self.tol *= 1.5
        # --- limites de socavado
        self.zg = z_g(self.alpha_n_deg, self.ha_star)
        self.zg_t = 2.0 * self.ha_star * cb / math.sin(self.alpha_t) ** 2          # DIN 3960: z_g = 2 ha* cos(beta) / sin^2(alpha_t) (exacto, plano transversal)
        self.z_min_real = self.zg * cb ** 3
        self.z_prac = self.z_min_real * Z_PRACTICAL_FACTOR
        c0 = self._cutter(0.0, t_red=0.0)                # limite con juego nominal 0: el coeficiente x minimo NO depende del juego jt (mas jt = diente mas fino, no mas socavado)
        sa = math.sin(self.alpha_t)
        self.e_lim = self.hf - c0["rho_e"] * (1.0 - sa) - self.rp * sa * sa       # e = x m a partir de la cual no hay socavado
        self.x_lim = self.e_lim / self.mn
        x_spec = (self.z_min_real - z) / self.z_min_real if z < self.z_min_real else -1e9
        self.x_min = max(self.x_lim, x_spec) if not self.internal else -1e9
        self.x_user = float(shift)
        if shift_auto and not self.internal and self.x_min > self.x_user:
            x0 = self.x_min + 1e-9
        else:
            x0 = self.x_user
        self.shift_auto = bool(shift_auto) and not self.internal
        self.auto_applied = x0 > self.x_user + 1e-12
        self.x_clamped = False
        if not self._apply_shift(x0):
            # perfil no valido (socavado que corta el diente, interferencia de raiz de la corona...): se acerca x al valor valido mas proximo
            x_ref = max(self.x_min, 0.0) + 1e-9 if not self.internal else 0.0
            lo, hi = x0, x_ref
            if not self._apply_shift(hi):
                raise ValueError("no se pudo generar un perfil válido con estos parámetros (z demasiado pequeño)")
            for _ in range(45):
                mid = 0.5 * (lo + hi)
                if self._apply_shift(mid):
                    hi = mid
                else:
                    lo = mid
            self._apply_shift(hi)
            self.x_clamped = True
        if self.beta_deg > 0:
            # helicoidales: cada arista del contorno se convierte en una superficie torcida (~3 ms cada una): se limita su numero
            est = self.z * (2 * len(self._W) + 6)
            if est > 2500:
                self.tol *= math.sqrt(est / 2500.0)
                self._apply_shift(self.x)
        self.df, self.da = 2.0 * self.rf, 2.0 * self.ra
        self.h = abs(self.ra - self.rf)
        self.s_t = self.pt / 2.0 - self.t_red + 2.0 * self.e * math.tan(self.alpha_t)     # espesor transversal en el primitivo
        self.s_n = self.s_t * math.cos(self.beta)
        self._pts = None

    def _apply_shift(self, x):
        """Fija el desplazamiento x, genera el flanco y devuelve True si el perfil es valido."""
        cb = math.cos(self.beta)
        self.x = float(x)
        self.e = self.x * self.mn                    # desplazamiento en mm (igual en el plano transversal)
        self.xt = self.x * cb
        self.cut = self._cutter(self.e)
        self.undercut = self._ell_s(self.cut) < -1e-9 and not self.internal
        self.rf = self.rp + self.sig * (self.e - self.hf)
        self.ra_nom = self.rp + self.sig * (self.e + self.ha)
        self.ra_full = self.ra_nom                          # radio de cabeza de la formula da = d + 2 m (ha* + x), sin acortamientos
        if self.rf < 0.05 * self.mn:
            return False
        self.k_short = 0.0                                  # acortamiento de cabeza k m aplicado (mm, DIN 3960)
        self.c_eq = None                                    # holgura de fondo del par igual sin acortar (mm)
        if self.tip_short and not self.internal and (self.mate_teeth or self.x > 0.0):
            zm, xm = (self.mate_teeth, self._xm) if self.mate_teeth else (self.z, self.x)
            a_w = center_distance(self.mn, self.z, zm, self.alpha_n_deg, self.x, xm, self.beta_deg)
            rf_m = self.mt * zm / 2.0 - (self.hf - xm * self.mn)          # radio de raiz del compañero
            self.c_eq = a_w - self.ra_nom - rf_m
            has_aw = working_inv(self.z, zm, self.alpha_n_deg, self.x, xm, self.beta_deg) > 0.0     # sin distancia de trabajo no hay par que acortar
            if has_aw and self.c_eq < C_MIN_STAR * self.mn - 1e-12:
                ra_cap = max(a_w - rf_m - TIP_SHORT_C_STAR * self.mn, self.rp + 0.3 * self.mn)
                if ra_cap < self.ra_nom:
                    self.k_short = self.ra_nom - ra_cap
                    self.ra_nom = ra_cap
        try:
            self._build_wall()
        except Exception:
            return False
        return self._wall_ok()

    def _wall_ok(self):
        """Criterio barato de validez (equivale a 'el contorno no se autointersecta'): el radio crece monotono de la raiz a la cabeza
        (en la corona decrece) y el semiangulo del diente es positivo en todo el flanco."""
        W = self._W
        r = np.hypot(W[:, 0], W[:, 1])
        d = np.diff(r)
        mono = bool(np.all(d >= -1e-9)) if self.sig > 0 else bool(np.all(d <= 1e-9))
        h = -np.arctan2(W[:, 1], W[:, 0])
        return mono and bool(np.all(h > 1e-5)) and self.sa_tip > 0

    # ---------------------------------------------------------------- cortador (cremallera) y envolvente
    def _cutter(self, e, t_red=None):
        """Cremallera cortadora (sistema u tangente, w radial desde la linea de rodadura): semiancho del diente en la linea de referencia
        hw0, radio de la esquina rho_e, centro del arco (u_c, w_c), punta plana a w_tip, tangencia flanco/arco a w_t.
        t_red: adelgazamiento por juego (por defecto el del engranaje)."""
        at = self.alpha_t
        ta, sa, ca = math.tan(at), math.sin(at), math.cos(at)
        hw0 = self.pt / 4.0 + (self.t_red if t_red is None else t_red) / 2.0
        base = hw0 - self.hf * ta
        rho_max = base * ca / (1.0 - sa) if base > 0 else 0.0
        rho_e = max(0.0, min(self.rho, rho_max))
        w_tip = e - self.hf
        w_c = w_tip + rho_e
        u_c = max(0.0, hw0 + (w_c - e) * ta - rho_e / ca)
        w_t = w_c - rho_e * sa
        return dict(hw0=hw0, rho_e=rho_e, w_tip=w_tip, w_c=w_c, u_c=u_c, w_t=w_t, e=e)

    def _ell_s(self, c):
        """Longitud de rodadura (desde la circunferencia base) donde el flanco recto del cortador empalma con el filete.
        ell_s < 0  <=>  socavado."""
        sa = math.sin(self.alpha_t)
        return self.rp * sa + self.sig * c["w_t"] / sa

    def _flank(self, ell, c):
        """Punto del flanco (evolvente) a longitud de rodadura ell. Devuelve (r, theta) respecto al eje del HUECO (sentido antihorario)."""
        at = self.alpha_t
        ta, sa = math.tan(at), math.sin(at)
        ell = np.asarray(ell, dtype=float)
        w = self.sig * sa * (ell - self.rp * sa)
        u = c["hw0"] + (w - c["e"]) * ta
        uP = u + w / ta
        tau = -w / ta
        Rc = self.rp + self.sig * w
        th = uP / self.rp + np.arctan2(tau, Rc)
        r = np.hypot(Rc, tau)
        return r, th

    def _half_angle(self, ell):
        """Semiangulo del diente (desde su eje) a longitud de rodadura ell."""
        r, th = self._flank(ell, self.cut)
        return math.pi / self.z - th

    def _sa_at(self, ell):
        r, th = self._flank(ell, self.cut)
        return float(2.0 * r * (math.pi / self.z - th))

    def _build_wall(self):
        c = self.cut
        z, rp, rb, sig = self.z, self.rp, self.rb, self.sig
        at = self.alpha_t
        sa = math.sin(at)
        tol = self.tol
        ell_s = self._ell_s(c)
        self.ell_s = ell_s
        self.u_c = c["u_c"]
        self.theta_root = c["u_c"] / rp                      # semiancho angular del fondo (circunferencia de raiz)
        self.rho_eff = c["rho_e"]
        # ---- cabeza: radio de cabeza y acortamiento por cabeza afilada (sa < 0.2 m)
        ra = self.ra_nom
        self.tip_shortened = False
        self.tip_clamped = False
        if sig > 0:
            ell_lo = max(ell_s, 0.0)
            ell_a = math.sqrt(max(ra * ra - rb * rb, 0.0))
            if ell_a <= ell_lo + 1e-9:
                ell_a = ell_lo + 1e-6
                self.tip_clamped = True
            if self._sa_at(ell_a) < self.tip_min:
                lo, hi = ell_lo, ell_a
                if self._sa_at(lo) < self.tip_min:
                    ell_a = lo + 1e-6        # ni en la base de la evolvente hay espesor suficiente: no se puede (se avisa)
                    self.tip_clamped = True
                else:
                    for _ in range(60):
                        mid = 0.5 * (lo + hi)
                        if self._sa_at(mid) >= self.tip_min:
                            lo = mid
                        else:
                            hi = mid
                    ell_a = lo
                self.tip_shortened = True
        else:
            if ra <= rb:                                      # la cabeza de la corona no puede bajar de la circunferencia base
                ra = rb * 1.0005
                self.tip_clamped = True
            ell_a = math.sqrt(max(ra * ra - rb * rb, 0.0))
            if self._sa_at(ell_a) < self.tip_min:
                lo, hi = ell_a, max(ell_s, ell_a)
                for _ in range(60):
                    mid = 0.5 * (lo + hi)
                    if self._sa_at(mid) >= self.tip_min:
                        hi = mid
                    else:
                        lo = mid
                ell_a = hi
                self.tip_shortened = True
        self.ell_a = ell_a
        self.ra = math.sqrt(rb * rb + ell_a * ell_a)
        # ---- filete trocoidal (esquina del cortador): muestreo denso
        td = max(tol / 5.0, 2e-6)
        if c["rho_e"] > 1e-9:
            sweep = math.pi / 2 - at
            n_t = int(min(4000, max(40, 2 * _nseg_arc(c["rho_e"], sweep, td))))
            eta = np.linspace(-math.pi / 2, -at, n_t + 1)
            ce, se = np.cos(eta), np.sin(eta)
            u = c["u_c"] + c["rho_e"] * ce
            w = c["w_c"] + c["rho_e"] * se
            uP = c["u_c"] - c["w_c"] * ce / se
            tau = u - uP
            Rc = rp + sig * w
            th = uP / rp + np.arctan2(tau, Rc)
            r = np.hypot(Rc, tau)
            P_tro = np.column_stack([r * np.cos(th), r * np.sin(th)])
        else:
            P_tro = np.array([[self.rf * math.cos(self.theta_root), self.rf * math.sin(self.theta_root)]])
        # ---- flanco (evolvente): muestreo denso en sqrt(ell) (flecha ~ uniforme: el radio de curvatura de la evolvente es ell)
        ell_pitch = rp * sa                                   # longitud de rodadura en la circunferencia primitiva (w = 0)
        if self.undercut:
            ell_start = 0.0                                   # rama propia de la evolvente desde la circunferencia base
        elif sig > 0:
            ell_start = ell_s
        else:
            ell_start = ell_s
        lo_, hi_ = (ell_start, ell_a)
        n_i = int(min(4000, max(40, math.ceil(abs(math.sqrt(hi_) - math.sqrt(lo_)) / math.sqrt(2.0 * td)))))
        ell = np.linspace(math.sqrt(lo_), math.sqrt(hi_), n_i + 1) ** 2
        # asegura un vertice EXACTO en la circunferencia primitiva
        if min(lo_, hi_) < ell_pitch < max(lo_, hi_):
            k = int(np.argmin(np.abs(ell - ell_pitch)))
            ell[k] = ell_pitch
        else:
            k = None
        r_f, th_f = self._flank(ell, c)
        P_fl = np.column_stack([r_f * np.cos(th_f), r_f * np.sin(th_f)])
        # ---- empalme filete -> evolvente
        if self.undercut:
            P, key = self._splice_undercut(P_tro, P_fl, k)
        else:
            P = np.vstack([P_tro, P_fl[1:]]) if ell_s >= 0 or sig < 0 else np.vstack([P_tro, P_fl])
            nt = len(P_tro)
            key = [nt - 1] + ([nt - 1 + k] if k not in (None, 0) else [])
        # ---- simplificacion con tolerancia tol (vertices originales; se conservan raiz, empalme, primitivo y cabeza)
        idx = _dp(P, tol, keep=key)
        Ps = P[idx]
        # si el angulo no es monotono hay lazos (caso exotico): se quitan
        th_s = np.unwrap(np.arctan2(Ps[:, 1], Ps[:, 0]))
        if np.any(np.diff(th_s) < -1e-12):
            Ps = np.array(_remove_loops(Ps))
        self._Wd = P                                         # polilinea densa (diagnostico y curvatura)
        a = -math.pi / z                                     # del sistema con el HUECO centrado en 0 al del DIENTE centrado en 0
        ca_, sa_ = math.cos(a), math.sin(a)
        R = np.array([[ca_, -sa_], [sa_, ca_]])
        self._P_space = Ps.copy()
        self._W = Ps @ R.T                                   # flanco horario (CW) del diente en 0, de la raiz a la cabeza
        self._Wd_tooth = P @ R.T
        self.h_a = -math.atan2(self._W[-1][1], self._W[-1][0])     # semiangulo del diente en el circulo de cabeza
        self.sa_tip = 2.0 * self.ra * self.h_a               # espesor de cabeza (arco)

    def _splice_undercut(self, P_tro, P_fl, k_pitch):
        """Socavado: el filete trocoidal corta a la rama propia de la evolvente (ell >= 0); se empalman en el cruce."""
        best = None
        for i in range(len(P_tro) - 1):
            for j in range(len(P_fl) - 1):
                h = _seg_hit(P_tro[i], P_tro[i + 1], P_fl[j], P_fl[j + 1])
                if h is not None:
                    best = (i, j, h)
                    break
            if best is not None:
                break
        if best is None:
            # socavado minimo: sin cruce. Se continua desde el empalme por los puntos de la evolvente mas alejados que el empalme
            r_s = math.hypot(*P_tro[-1])
            rr = np.hypot(P_fl[:, 0], P_fl[:, 1])
            j0 = int(np.argmax(rr >= r_s))
            P = np.vstack([P_tro, P_fl[j0:]])
            key = [len(P_tro) - 1] + ([len(P_tro) + (k_pitch - j0)] if (k_pitch is not None and k_pitch >= j0) else [])
            return P, key
        i, j, (t, s) = best
        X = P_tro[i] + t * (P_tro[i + 1] - P_tro[i])
        P = np.vstack([P_tro[:i + 1], X[None, :], P_fl[j + 1:]])
        key = [i + 1] + ([i + 2 + (k_pitch - (j + 1))] if (k_pitch is not None and k_pitch >= j + 1) else [])
        return P, key

    # ---------------------------------------------------------------- contorno completo
    def points(self):
        """Contorno cerrado (lista de (x, y), antihorario) de TODOS los dientes. Diente centrado en el angulo 0."""
        if self._pts is not None:
            return self._pts
        z = self.z
        tol = self.tol
        ra, rf = self.ra, self.rf
        h_a = self.h_a
        W = self._W
        # arco de cabeza entre los dos flancos (angulos -h_a .. +h_a); redondeo opcional de las aristas
        R_tip = self._tip_round_radius()
        if R_tip > 0:
            Wr, tip_part = self._round_tip(W, R_tip)        # tip_part: del 1er punto del redondeo horario al ultimo del antihorario
        else:
            Wr = W
            n_tip = _nseg_arc(ra, 2.0 * h_a, tol)
            ang = np.linspace(-h_a, h_a, n_tip + 1)
            tip_part = np.column_stack([ra * np.cos(ang), ra * np.sin(ang)])[1:-1]
        Wm_ = Wr[::-1] * np.array([1.0, -1.0])
        # arco de raiz entre este diente y el siguiente (centrado en el hueco, angulo pi/z), sin extremos
        a0 = math.atan2(Wm_[-1][1], Wm_[-1][0])
        a1 = 2.0 * math.pi / z + math.atan2(Wr[0][1], Wr[0][0])
        n_root = _nseg_arc(rf, a1 - a0, tol)
        if n_root > 1:
            aa = np.linspace(a0, a1, n_root + 1)[1:-1]
            root = np.column_stack([rf * np.cos(aa), rf * np.sin(aa)])
        else:
            root = np.zeros((0, 2))
        T = np.vstack([Wr, tip_part, Wm_, root])
        self._T, self._n_root = T, len(root)
        # replica z veces
        k = np.arange(z)[:, None] * (2.0 * math.pi / z)
        c, s = np.cos(k), np.sin(k)
        X = T[None, :, 0] * c - T[None, :, 1] * s
        Y = T[None, :, 0] * s + T[None, :, 1] * c
        pts = np.stack([X, Y], axis=2).reshape(-1, 2)
        d = np.hypot(*(pts - np.roll(pts, 1, axis=0)).T)
        pts = pts[d > 1e-9]
        self._pts = [(float(x), float(y)) for x, y in pts]
        return self._pts

    def tooth_range_points(self, k_lo, k_hi):
        """Puntos (x, y) del contorno de los dientes k_lo..k_hi (k=0: el diente centrado en +X), desde el centro del hueco anterior al
        primero hasta el centro del hueco posterior al ultimo (ambos extremos sobre la circunferencia de raiz). Sirve para sectores."""
        self.points()
        T, nroot = self._T, self._n_root
        pitch = 2.0 * math.pi / self.z
        out = []
        a0 = (k_lo - 0.5) * pitch
        out.append((self.rf * math.cos(a0), self.rf * math.sin(a0)))
        for k in range(k_lo, k_hi + 1):
            blk = T[:len(T) - nroot] if (k == k_hi and nroot > 0) else T
            c, s_ = math.cos(k * pitch), math.sin(k * pitch)
            for x, y in blk:
                out.append((float(x * c - y * s_), float(x * s_ + y * c)))
        a1 = (k_hi + 0.5) * pitch
        out.append((self.rf * math.cos(a1), self.rf * math.sin(a1)))
        return out

    def _tip_turn(self):
        """Angulo de giro en la arista de cabeza entre el flanco (ultimo tramo) y el arco de cabeza."""
        W = self._W
        d1 = W[-1] - W[-2]
        d1 = d1 / np.hypot(*d1)
        ang = math.atan2(W[-1][1], W[-1][0])
        d2 = np.array([-math.sin(ang), math.cos(ang)])          # tangente al circulo de cabeza (sentido antihorario)
        return math.acos(float(np.clip(d1 @ d2, -1.0, 1.0)))

    def _tip_round_radius(self):
        """Radio de redondeo efectivo de la arista de cabeza: limitado por el espesor de cabeza y la longitud del flanco."""
        R = self.tip_relief
        if R <= 0:
            return 0.0
        turn = self._tip_turn()
        k = math.tan(0.5 * turn)
        if k < 1e-6:
            return 0.0
        t_max = min(0.42 * self.ra * self.h_a, 0.40 * float(np.sum(np.hypot(*np.diff(self._W, axis=0).T))))
        return max(0.0, min(R, t_max / k))

    def _round_tip(self, W, R):
        """Redondea la arista flanco/cabeza (ambos lados del diente) con un arco de radio R tangente al flanco y a la cabeza.
        Devuelve (flanco horario recortado hasta el inicio del arco, puntos desde el primer punto del arco del lado horario hasta el
        ultimo del antihorario, pasando por la cabeza)."""
        ra = self.ra
        h_a = self.h_a
        turn = self._tip_turn()
        t = R * math.tan(0.5 * turn)
        P = W
        # punto A sobre el flanco, a distancia t (a lo largo de la polilinea) de la arista
        acc = 0.0
        idx = len(P) - 1
        A = P[0]
        while idx > 0:
            seg = float(np.hypot(*(P[idx] - P[idx - 1])))
            if acc + seg >= t:
                f = (t - acc) / seg
                A = P[idx] + f * (P[idx - 1] - P[idx])
                break
            acc += seg
            idx -= 1
        Wr = np.vstack([P[:idx], A[None, :]]) if idx > 0 else P[:1]
        d1 = P[idx] - A if idx < len(P) - 1 else P[-1] - P[-2]
        d1 = d1 / max(1e-12, float(np.hypot(*d1)))
        ang_c = -h_a
        angB = ang_c + t / ra
        B = np.array([ra * math.cos(angB), ra * math.sin(angB)])
        n1 = np.array([-d1[1], d1[0]])
        if n1 @ (B - A) < 0:
            n1 = -n1
        C = A + n1 * R
        a_s = math.atan2(A[1] - C[1], A[0] - C[0])
        a_e = math.atan2(B[1] - C[1], B[0] - C[0])
        da = (a_e - a_s + math.pi) % (2 * math.pi) - math.pi
        n = max(3, _nseg_arc(R, abs(da), self.tol))
        aa = a_s + da * np.arange(1, n + 1) / n
        arc = np.column_stack([C[0] + R * np.cos(aa), C[1] + R * np.sin(aa)])
        arc[-1] = B
        n_tip = max(1, _nseg_arc(ra, abs(angB), self.tol))
        ang_rest = np.linspace(angB, 0.0, n_tip + 1)
        rest = np.column_stack([ra * np.cos(ang_rest), ra * np.sin(ang_rest)])
        left = np.vstack([arc, rest[1:]])                   # de la 1a punta del arco hasta el eje del diente (incluido)
        right = left[:-1][::-1] * np.array([1.0, -1.0])
        top = np.vstack([left, right])
        return Wr, top

    # ---------------------------------------------------------------- datos derivados
    def tooth_thickness(self, r):
        """Espesor transversal (arco) del diente a radio r (zona de evolvente)."""
        if r < self.rb:
            return float("nan")
        ell = math.sqrt(r * r - self.rb * self.rb)
        return float(self._sa_at(ell))

    def base_tangent(self, k=None):
        """Longitud de tangente base sobre k dientes [DIN 3960 / ISO 21771]:
        W_k = mn cos(an) [pi (k-0.5) + z inv(at)] + 2 xn mn sin(an)   (= W_kt cos(beta_b)).
        k se elige para que los palpadores toquen a media altura del flanco. Devuelve (k, W_k nominal, W_k con el juego de fabricacion)."""
        z = self.z
        if k is None:
            r_lo = math.sqrt(self.rb ** 2 + max(self.ell_s, 0.0) ** 2)
            r_t = 0.5 * (max(r_lo, self.rb * 1.0001) + self.ra)
            Wt = 2.0 * math.sqrt(max(r_t * r_t - self.rb * self.rb, 0.0))
            kk = ((Wt / (self.mt * math.cos(self.alpha_t)) - 2.0 * self.xt * math.tan(self.alpha_t) - z * _inv(self.alpha_t)) / math.pi) + 0.5
            k = int(min(max(2, round(kk)), max(2, z - 1)))
        Wkt = self.mt * math.cos(self.alpha_t) * (math.pi * (k - 0.5) + z * _inv(self.alpha_t) + 2.0 * self.xt * math.tan(self.alpha_t))
        Wk = Wkt * math.cos(self.beta_b)
        Wk_j = Wk - self.t_red * math.cos(self.alpha_t) * math.cos(self.beta_b)    # el juego adelgaza el diente (plano transversal) en t_red
        return k, Wk, Wk_j

    def min_fillet_radius(self):
        """Radio de curvatura minimo (mm) del filete de raiz medido sobre la polilinea densa del flanco generado."""
        W = self._Wd
        r = np.hypot(W[:, 0], W[:, 1])
        r_s = math.sqrt(self.rb ** 2 + max(self.ell_s, 0.0) ** 2)
        sel = np.where(r <= r_s + 1e-9)[0] if self.sig > 0 else np.where(r >= r_s - 1e-9)[0]
        if len(sel) < 3:
            return float("inf")
        P = W[sel]
        a, b, c = P[:-2], P[1:-1], P[2:]
        ab, bc, ca = np.hypot(*(b - a).T), np.hypot(*(c - b).T), np.hypot(*(a - c).T)
        area2 = np.abs((b[:, 0] - a[:, 0]) * (c[:, 1] - a[:, 1]) - (b[:, 1] - a[:, 1]) * (c[:, 0] - a[:, 0]))
        ok = area2 > 1e-14
        if not np.any(ok):
            return float("inf")
        return float(np.min(ab[ok] * bc[ok] * ca[ok] / (2.0 * area2[ok])))

    def data(self):
        """Todos los datos normalizados (mm, grados) para info/geom/planificador."""
        k, Wk, Wkj = (None, None, None) if self.internal else self.base_tangent()
        return dict(
            z=self.z, internal=self.internal, mn=self.mn, mt=self.mt, alpha_n=self.alpha_n_deg, alpha_t=math.degrees(self.alpha_t),
            beta=self.beta_deg, beta_b=math.degrees(self.beta_b), x_user=self.x_user, x=self.x, xt=self.xt, auto_shift=self.auto_applied, x_clamped=self.x_clamped,
            d=self.d, db=self.db, da=self.da, df=self.df, ra=self.ra, rf=self.rf, rb=self.rb, rp=self.rp,
            pt=self.pt, pn=self.pn, pbt=self.pbt, pbn=self.pbn, s_t=self.s_t, s_n=self.s_n, h=self.h,
            sa=self.sa_tip, sa_ratio=self.sa_tip / self.mn, tip_shortened=self.tip_shortened, undercut=self.undercut,
            z_g=self.zg, z_g_transversal=self.zg_t, z_min_real=self.z_min_real, z_practical=self.z_prac, x_min=None if self.internal else self.x_min, x_lim=self.x_lim,
            tip_short=self.tip_short, k_short=self.k_short, c_eq=self.c_eq, da_formula=2.0 * self.ra_full, mate_teeth=self.mate_teeth,
            k=k, Wk=Wk, Wk_backlash=Wkj, rho=self.rho, rho_eff=self.rho_eff, backlash=self.backlash, face=self.face,
            ell_s=self.ell_s, theta_root=self.theta_root, root_gap=2.0 * self.rf * math.sin(min(self.theta_root, math.pi / 2)),
        )


@lru_cache(maxsize=256)
def get_gear(module, teeth, pressure_angle=20.0, helix_angle=0.0, shift=0.0, shift_auto=False, backlash=0.0, tip_relief=0.0,
             internal=False, face=0.0, tip_short=True, mate_teeth=0, mate_x=None):
    """GearGeom en cache (las piezas se reconstruyen muchas veces con los mismos parametros)."""
    return GearGeom(module, teeth, pressure_angle, helix_angle, shift, shift_auto, backlash, tip_relief, internal, face,
                    tip_short=tip_short, mate_teeth=mate_teeth, mate_x=mate_x)


def gear_data(module, teeth, pressure_angle=20.0, helix_angle=0.0, shift=0.0, shift_auto=False, backlash=0.0, tip_relief=0.0,
              internal=False, face=0.0, tip_short=True, mate_teeth=0, mate_x=None):
    """Datos normalizados de un engranaje (ver GearGeom.data)."""
    return get_gear(float(module), int(teeth), float(pressure_angle), float(helix_angle), float(shift), bool(shift_auto),
                    float(backlash), float(tip_relief), bool(internal), float(face), bool(tip_short), int(mate_teeth or 0),
                    None if mate_x is None else float(mate_x)).data()


# ------------------------------------------------------------------ pares: distancia de trabajo y razon de contacto
def working_inv(z1, z2, alpha_n_deg=20.0, x1=0.0, x2=0.0, beta_deg=0.0, internal=False):
    """inv(alpha_wt) de la pareja.  Si es <= 0 NO existe distancia de trabajo sin juego (Σx demasiado negativo en externos, demasiado positivo en
    corona-planeta): working_angle devuelve 0 (a_w = distancia entre circunferencias base) y pair_data lo senala con aw_ok=False."""
    an = math.radians(alpha_n_deg)
    cb = math.cos(math.radians(beta_deg))
    at = math.atan(math.tan(an) / cb)
    if internal:
        return _inv(at) - 2.0 * (x1 + x2) / (z2 - z1) * math.tan(an)
    return _inv(at) + 2.0 * (x1 + x2) / (z1 + z2) * math.tan(an)


def working_angle(z1, z2, alpha_n_deg=20.0, x1=0.0, x2=0.0, beta_deg=0.0, internal=False):
    """Angulo de presion de trabajo transversal alpha_wt (rad).
    Externo:  inv(a_w) = inv(a_t) + 2 (x1+x2)/(z1+z2) tan(alpha_n)
    Corona (z2 = dientes de la corona, x2 su desplazamiento):  inv(a_w) = inv(a_t) - 2 (x1+x2)/(z2-z1) tan(alpha_n)   [DIN 3960: z2 < 0]
    Si inv(a_w) <= 0 no hay solucion: se devuelve 0 (ver working_inv / pair_data['aw_ok'])."""
    return inv_angle(working_inv(z1, z2, alpha_n_deg, x1, x2, beta_deg, internal))


def center_distance(module: float, z1: int, z2: int, alpha: float = 20.0, x1: float = 0.0, x2: float = 0.0,
                    beta: float = 0.0, internal: bool = False) -> float:
    """Distancia entre ejes de TRABAJO a_w de dos engranajes que engranan (mm).
    module = modulo NORMAL mn, alpha = alpha_n (grados), x1/x2 = coeficientes de desplazamiento normales, beta = helice (grados).
    inv(a_wt) = inv(a_t) + 2(x1+x2)/(z1+z2) tan(a_n);  a_w = mt (z1+z2)/2 cos(a_t)/cos(a_wt).
    Corona interna (internal=True): z2 = dientes de la corona;  a_w = mt (z2-z1)/2 cos(a_t)/cos(a_wt).
    Con x1=x2=0, beta=0 vale el clasico  m (z1+z2)/2."""
    cb = math.cos(math.radians(beta))
    mt = module / cb
    at = math.atan(math.tan(math.radians(alpha)) / cb)
    aw = working_angle(z1, z2, alpha, x1, x2, beta, internal)
    zsum = (z2 - z1) if internal else (z1 + z2)
    return mt * zsum / 2.0 * math.cos(at) / math.cos(aw)


def planetary_ring_shift(module, zs, zp, zr, alpha=20.0, xs=0.0, xp=0.0, beta=0.0):
    """Coeficiente de desplazamiento x_r (normal) de la corona para que la distancia de trabajo planeta-corona sea IGUAL a la sol-planeta
    (condicion de un planetario con engranajes desplazados): a_sp = center_distance(m, zs, zp, alpha, xs, xp);
    cos(a_w2) = m_t (zr-zp)/2 cos(a_t) / a_sp;  x_r = -(inv(a_w2) - inv(a_t)) (zr-zp) / (2 tan(alpha_n)) - x_p.   None si no existe.
    OJO: el x_r devuelto puede no ser realizable por el generador de la corona (sol y planetas pequeños con desplazamiento automatico piden x_r muy
    negativo: los dientes de la corona se afilan y get_gear(..., internal=True) lo recorta, x_clamped=True); compruebalo con get_gear antes de usarlo."""
    cb = math.cos(math.radians(beta))
    mt = module / cb
    at = math.atan(math.tan(math.radians(alpha)) / cb)
    a_sp = center_distance(module, zs, zp, alpha, xs, xp, beta)
    cw = mt * (zr - zp) / 2.0 * math.cos(at) / a_sp
    if not (0.0 < cw <= 1.0):
        return None
    return -(_inv(math.acos(cw)) - _inv(at)) * (zr - zp) / (2.0 * math.tan(math.radians(alpha))) - xp


def pair_data(g1: "GearGeom", g2: "GearGeom"):
    """Datos del par g1 (externo, piñon) - g2 (externo o corona interna): distancia de trabajo a_w, angulo de trabajo, razon de contacto
    transversal e_a = g_a / p_bt (ISO 21771), razon de salto e_b = b sin(beta)/(pi mn), total e_g, juego circunferencial en las circunferencias
    de trabajo jt y holguras de fondo c (a - ra1 - rf2 y a - ra2 - rf1).  aw_ok=False: no existe distancia de trabajo sin juego (a = distancia entre
    circunferencias base, alpha_wt = 0) y los demas datos del par no son fiables."""
    internal = g2.internal
    aw_ok = working_inv(g1.z, g2.z, g1.alpha_n_deg, g1.x, g2.x, g1.beta_deg, internal) > 0.0
    a_w = working_angle(g1.z, g2.z, g1.alpha_n_deg, g1.x, g2.x, g1.beta_deg, internal)
    a = center_distance(g1.mn, g1.z, g2.z, g1.alpha_n_deg, g1.x, g2.x, g1.beta_deg, internal)
    ga1 = math.sqrt(max(g1.ra ** 2 - g1.rb ** 2, 0.0))
    ga2 = math.sqrt(max(g2.ra ** 2 - g2.rb ** 2, 0.0))
    g_a = (ga1 - ga2 + a * math.sin(a_w)) if internal else (ga1 + ga2 - a * math.sin(a_w))
    e_a = g_a / g1.pbt
    face = min(g1.face, g2.face) if (g1.face and g2.face) else (g1.face or g2.face)
    e_b = face * math.sin(g1.beta) / (math.pi * g1.mn) if face else 0.0
    zs = (g2.z - g1.z) if internal else (g1.z + g2.z)
    rw1 = a * g1.z / zs
    rw2 = a * g2.z / zs
    dinv = _inv(a_w) - _inv(g1.alpha_t)
    s_w1 = rw1 * (g1.s_t / g1.rp - 2.0 * dinv)                     # espesor del diente del piñon en su circunferencia de trabajo
    p_w = 2.0 * math.pi * rw2 / g2.z
    if internal:
        s_w2 = rw2 * (g2.s_t / g2.rp + 2.0 * dinv)                 # espesor del diente de la corona a ese radio
        jt = (p_w - s_w2) - s_w1                                   # hueco de la corona - diente del piñon
        c1 = g2.rf - a - g1.ra
        c2 = g2.ra - a - g1.rf
    else:
        s_w2 = rw2 * (g2.s_t / g2.rp - 2.0 * dinv)
        jt = p_w - s_w1 - s_w2
        c1 = a - g1.ra - g2.rf
        c2 = a - g2.ra - g1.rf
    return dict(a=a, alpha_wt=math.degrees(a_w), e_a=e_a, e_b=e_b, e_g=e_a + e_b, g_a=g_a, jt=jt, c1=c1, c2=c2,
                clearance=min(c1, c2), rw1=rw1, rw2=rw2, ratio=g2.z / g1.z, aw_ok=aw_ok)


# ------------------------------------------------------------------ cremallera ISO 53
def rack_geometry(module, pressure_angle=20.0, backlash=0.0, ha_star=HA_STAR, hf_star=HF_STAR, rho_star=RHO_STAR):
    """Datos de la cremallera de referencia: paso p, espesor del diente en la linea primitiva s = p/2 - jt/2, alturas, radio del filete."""
    a = math.radians(pressure_angle)
    p = math.pi * module
    ha, hf = ha_star * module, hf_star * module
    h0 = p / 4.0 - backlash / 4.0
    g_root = p - 2.0 * (h0 + hf * math.tan(a))              # ancho del hueco en la raiz (sin filete)
    rho = rho_star * module
    k = math.tan(math.pi / 4.0 + a / 2.0)                   # tan((90+alpha)/2): tangente del filete = rho / k
    rho_max = max(0.0, 0.5 * g_root * 0.999 * k)
    rho_e = min(rho, rho_max)
    return dict(p=p, pb=p * math.cos(a), s=p / 2.0 - backlash / 2.0, h=ha + hf, ha=ha, hf=hf, rho=rho, rho_eff=rho_e,
                tip_width=2.0 * (h0 - ha * math.tan(a)), root_gap=g_root, h0=h0)


def rack_profile_points(module, teeth, pressure_angle=20.0, backlash=0.15, base=0.0, ha_star=HA_STAR, hf_star=HF_STAR, rho_star=RHO_STAR):
    """Contorno de la cremallera ISO 53 (dientes hacia +Y, linea primitiva en y=0), centrada en x: los centros de los dientes estan en
    x = (k - (teeth-1)/2) p.  Flancos rectos a alpha, filete de raiz de radio rho=0.38 m, cabeza plana a y=+ha* m, raiz plana a y=-hf* m.
    base: espesor del cuerpo bajo la raiz (mm; 0 = 1.25 m, altura total 2.5 m como antes). Espesor del diente en la linea primitiva = p/2 - jt/2.
    Orden horario (arranca abajo a la izquierda)."""
    m = module
    a = math.radians(pressure_angle)
    ta, sa, ca = math.tan(a), math.sin(a), math.cos(a)
    rg = rack_geometry(m, pressure_angle, backlash, ha_star, hf_star, rho_star)
    p, ha, hf, h0, rho = rg["p"], rg["ha"], rg["hf"], rg["h0"], rg["rho_eff"]
    tol = 0.003 * max(1.0, math.sqrt(m))
    k = math.tan(math.pi / 4.0 + a / 2.0)
    t_f = rho / k                                            # tangente del filete desde la esquina flanco/raiz
    hw_root = h0 + hf * ta
    hw_tip = max(h0 - ha * ta, 1e-6)
    # arco del filete izquierdo (centro (xL - t_f, -hf + rho)): de -90 a -alpha grados
    n_f = max(3, _nseg_arc(rho, math.pi / 2 - a, tol)) if rho > 1e-9 else 0
    angs = [-math.pi / 2 + (math.pi / 2 - a) * i / n_f for i in range(n_f + 1)] if n_f else []
    x0 = -(teeth - 1) * p / 2.0
    y_bot = -hf - (base if base > 0 else hf)
    pts = [(x0 - p / 2.0, y_bot), (x0 - p / 2.0, -hf)]
    for kk in range(teeth):
        xc = x0 + kk * p
        xL, xR = xc - hw_root, xc + hw_root
        if n_f:
            cx, cy = xL - t_f, -hf + rho
            pts += [(cx + rho * math.cos(an), cy + rho * math.sin(an)) for an in angs]
        else:
            pts.append((xL, -hf))
        pts.append((xc - hw_tip, ha))
        pts.append((xc + hw_tip, ha))
        if n_f:
            cx, cy = xR + t_f, -hf + rho
            pts += [(cx - rho * math.cos(an), cy + rho * math.sin(an)) for an in reversed(angs)]
        else:
            pts.append((xR, -hf))
    pts += [(x0 + (teeth - 1) * p + p / 2.0, -hf), (x0 + (teeth - 1) * p + p / 2.0, y_bot)]
    return _dedupe(pts)


def _dedupe(pts, tol=1e-9):
    out = []
    for q in pts:
        if not out or math.hypot(q[0] - out[-1][0], q[1] - out[-1][1]) > tol:
            out.append(q)
    if len(out) > 1 and math.hypot(out[0][0] - out[-1][0], out[0][1] - out[-1][1]) <= tol:
        out.pop()
    return out


def rack_pair_data(g1: "GearGeom", backlash_rack=0.0):
    """Piñon g1 con una cremallera ISO 53: distancia del eje a la linea primitiva de la cremallera (y=0 de la pieza) = rp + x m,
    razon de contacto e_a = (sqrt(ra^2-rb^2) - rp sin(alpha_t) + (ha* - x) m / sin(alpha_t)) / (pi mt cos(alpha_t)), avance por vuelta = pi mt z."""
    at = g1.alpha_t
    ga = math.sqrt(max(g1.ra ** 2 - g1.rb ** 2, 0.0)) - g1.rp * math.sin(at) + (g1.ha - g1.e) / math.sin(at)
    a_rack = g1.rp + g1.e
    return dict(a=a_rack, e_a=ga / g1.pbt, travel=math.pi * g1.mt * g1.z, clearance=a_rack - g1.ha - g1.rf)


# ------------------------------------------------------------------ perfil y solidos (API antigua, compatible)
def gear_profile_points(module, teeth, pressure_angle=20.0, backlash=0.15, flank_pts=8, shift=0.0, shift_auto=False,
                        tip_relief=0.0, internal=False, helix_angle=0.0):
    """Contorno 2D de los dientes (lista de (x, y), antihorario), diente centrado en +X.  module = modulo NORMAL (en un helicoidal el
    contorno es el TRANSVERSAL).  flank_pts se conserva por compatibilidad (la densidad de puntos ahora es adaptativa)."""
    g = get_gear(float(module), int(teeth), float(pressure_angle), float(helix_angle), float(shift), bool(shift_auto), float(backlash),
                 float(tip_relief), bool(internal), 0.0, False)          # API antigua: sin acortamiento de cabeza (da = d + 2 m (ha* + x))
    return g.points()


def _poly_area2(P):
    x = np.array([p[0] for p in P])
    y = np.array([p[1] for p in P])
    return float(np.sum(x * np.roll(y, -1) - np.roll(x, -1) * y))


def make_prism(pts, thickness, holes=(), z0=0.0):
    """Prisma recto (Part) del contorno `pts` (lista de (x, y) o ("circle", cx, cy, r)) con agujeros, de z0 a z0+thickness, SIN operaciones booleanas
    (cara con huecos extruida: mucho mas rapido y robusto que restar solidos).
    holes: lista de agujeros; cada uno es una lista de (x, y) (poligono) o ("circle", cx, cy, r)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.gp import gp_Pnt
    from OCP.TopoDS import TopoDS

    def poly_wire(P, ccw):
        P = list(P)
        if (_poly_area2(P) > 0) != ccw:
            P = P[::-1]
        mk = BRepBuilderAPI_MakePolygon()
        for x, y in P:
            mk.Add(gp_Pnt(float(x), float(y), float(z0)))
        mk.Close()
        return mk.Wire()

    if isinstance(pts, tuple) and len(pts) == 4 and pts[0] == "circle":
        w0 = Wire.make_circle(float(pts[3]), Plane(origin=(float(pts[1]), float(pts[2]), float(z0)), z_dir=(0, 0, 1)))
        mkf = BRepBuilderAPI_MakeFace(w0.wrapped)
    else:
        mkf = BRepBuilderAPI_MakeFace(poly_wire(pts, True))
    for h in holes or ():
        if isinstance(h, tuple) and len(h) == 4 and h[0] == "circle":
            w = Wire.make_circle(float(h[3]), Plane(origin=(float(h[1]), float(h[2]), float(z0)), z_dir=(0, 0, 1)))
            mkf.Add(TopoDS.Wire(w.wrapped.Reversed()))
        else:
            mkf.Add(poly_wire(h, False))
    return Part([Solid.extrude(Face(mkf.Face()), Vector(0, 0, float(thickness)))])


def _poly_prism(pts, thickness, z0=0.0):
    return make_prism(pts, thickness, z0=z0)


def spur_gear(module: float, teeth: int, thickness: float, bore: float = 0.0,
              pressure_angle: float = 20.0, backlash: float = 0.15,
              hub_diameter: float = 0.0, hub_length: float = 0.0,
              d_flat: bool = False, shift: float = 0.0, shift_auto: bool = False, tip_relief: float = 0.0) -> Part:
    """Engranaje recto centrado en el origen, eje Z, cara inferior en z=0 (API antigua).

    bore: diametro del agujero del eje (ya incluye tu holgura de impresion).
    hub_*: cubo opcional (sobresale hacia +Z). d_flat: agujero en D para eje con plano.
    shift/shift_auto/tip_relief: ver GearGeom (por defecto sin desplazamiento, como antes).
    """
    pts = gear_profile_points(module, teeth, pressure_angle, backlash, shift=shift, shift_auto=shift_auto, tip_relief=tip_relief)
    body = _poly_prism(pts, thickness)
    if hub_diameter and hub_length:
        body += Pos(0, 0, thickness) * Cylinder(hub_diameter / 2, hub_length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    if bore:
        total = thickness + hub_length
        hole = Cylinder(bore / 2, total + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
        if d_flat:
            cut = Pos(bore / 2 - bore * 0.18, -bore, 0) * Box(bore, 2 * bore, total + 2, align=(Align.MIN, Align.MIN, Align.MIN))
            hole = hole - cut
        body -= Pos(0, 0, -1) * hole
    return body


def mesh_gear2(gear: Part, teeth2: int, module: float, teeth1: int, angle: float = 0.0,
               alpha: float = 20.0, x1: float = 0.0, x2: float = 0.0) -> Part:
    """Coloca `gear` (segundo engranaje, mismos parametros) engranando con uno en el origen, sobre el eje +X, con la fase correcta
    de dientes (diente del primero sobre la linea de centros <-> hueco del segundo). La distancia es la de TRABAJO a_w (con x1, x2)."""
    a = center_distance(module, teeth1, teeth2, alpha, x1, x2)
    phase = 180.0 - 180.0 / teeth2
    return Pos(a, 0, 0) * Rot(0, 0, phase + angle) * gear


def rack(module: float, teeth: int, thickness: float, height: float = 0.0,
         pressure_angle: float = 20.0, backlash: float = 0.15) -> Part:
    """Cremallera ISO 53 a lo largo de X; la linea primitiva queda en y=0, dientes hacia +Y. Se extruye hacia -Z (API antigua: el primer diente
    en x=0). height: altura total del cuerpo = height (0 = 2.5 m como antes: 1.25 m bajo la raiz)."""
    base = (height - HF_STAR * module) if height else 0.0
    pts = rack_profile_points(module, teeth, pressure_angle, backlash, base=base)
    x0 = (teeth - 1) * math.pi * module / 2.0
    pts = [(x + x0, y) for x, y in pts]                      # convencion historica: primer diente en x = 0
    return extrude(Polygon(*pts, align=None), thickness)


# ------------------------------------------------------------------ helicoidales y sin fin
from build123d import Face, Wire, Solid, Shell, Vector


def _twist_solid(pts, length, twist_deg):
    """Extruye el perfil (puntos 2D) a lo largo de +Z torciendolo `twist_deg` en total.
    Queda centrado en z (z=-length/2..length/2) y con el perfil sin torcer en el plano medio (z=0)."""
    face = Face(Wire.make_polygon([Vector(x, y, 0) for x, y in pts], close=True))
    # convencion: twist_deg > 0 = helice derecha (el angulo del diente crece con z)
    s = Solid.extrude_linear_with_rotation(face, Vector(0, 0, 0), Vector(0, 0, length), twist_deg)
    return Pos(0, 0, -length / 2) * Rot(0, 0, -twist_deg / 2) * s


def twisted_gear(module_t, teeth, thickness, twist_deg, pressure_angle_t=20.0, backlash=0.15,
                 bore=0.0, hub_diameter=0.0, hub_length=0.0) -> Part:
    """Engranaje con dientes torcidos (modulo transversal `module_t`). z centrado."""
    pts = gear_profile_points(module_t, teeth, pressure_angle_t, backlash)
    body = _twist_solid(pts, thickness, twist_deg)
    if hub_diameter and hub_length:
        body += Pos(0, 0, thickness / 2) * Cylinder(hub_diameter / 2, hub_length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    if bore:
        total = thickness + hub_length
        body -= Pos(0, 0, -thickness / 2 - 1) * Cylinder(bore / 2, total + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return body


def helical_ring_solid(pts, thickness, twist_deg, r_outer, bolts=()):
    """Corona helicoidal (cilindro exterior r_outer con la cavidad de dientes `pts` torcida twist_deg en `thickness`), centrada en z y con el perfil
    sin torcer en el plano medio. bolts: agujeros pasantes rectos [(cx, cy, r), ...]. Se COSEN las caras (cavidad torcida + cilindro + dos anillos
    planos + paredes de los agujeros) en vez de extruir con torsion una cara con hueco (que torcia tambien el cilindro exterior: ~6x mas lento)."""
    from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeFace, BRepBuilderAPI_MakePolygon
    from OCP.gp import gp_Pnt
    from OCP.TopoDS import TopoDS
    mk = BRepBuilderAPI_MakePolygon()
    for x, y in pts:
        mk.Add(gp_Pnt(float(x), float(y), 0.0))
    mk.Close()
    cav = Solid.extrude_linear_with_rotation(Face(BRepBuilderAPI_MakeFace(mk.Wire()).Face()), Vector(0, 0, 0), Vector(0, 0, thickness), twist_deg)
    lat, caps = [], []
    for f in cav.faces():
        bb = f.bounding_box()
        if abs(bb.max.Z - bb.min.Z) < 1e-6:
            caps.append((bb.min.Z, f))
        else:
            lat.append(f)
    caps.sort(key=lambda t: t[0])
    lat_r = [Face(f.wrapped.Reversed()) for f in lat]               # la normal de la corona sale hacia la cavidad
    bolts = [(float(a), float(b), float(r)) for a, b, r in (bolts or ())]

    def annulus(cap, z, nz):
        circ = Wire.make_circle(float(r_outer), Plane(origin=(0, 0, z), z_dir=(0, 0, 1)))
        want = math.pi * r_outer ** 2 - cap.area - sum(math.pi * r * r for _, _, r in bolts)
        for rev in (False, True):
            mkf = BRepBuilderAPI_MakeFace(circ.wrapped)
            w = cap.outer_wire().wrapped
            mkf.Add(TopoDS.Wire(w.Reversed()) if rev else TopoDS.Wire(w))
            for cx, cy, r in bolts:
                hw = Wire.make_circle(r, Plane(origin=(cx, cy, z), z_dir=(0, 0, 1)))
                mkf.Add(TopoDS.Wire(hw.wrapped.Reversed()))
            f = Face(mkf.Face())
            if abs(f.area - want) < 1e-3 * max(1.0, want):
                if (f.normal_at().Z > 0) != (nz > 0):
                    f = Face(f.wrapped.Reversed())
                return f
        raise RuntimeError("no se pudo cerrar el anillo de la corona helicoidal")
    bot, top = annulus(caps[0][1], 0.0, -1), annulus(caps[1][1], float(thickness), +1)
    zlat = lambda c: abs(c.bounding_box().max.Z - c.bounding_box().min.Z - thickness) < 1e-6
    cyl = Cylinder(float(r_outer), float(thickness), align=(Align.CENTER, Align.CENTER, Align.MIN))
    faces = lat_r + [f for f in cyl.faces() if zlat(f)] + [bot, top]
    for cx, cy, r in bolts:
        bc = Pos(cx, cy, 0) * Cylinder(r, float(thickness), align=(Align.CENTER, Align.CENTER, Align.MIN))
        faces += [Face(f.wrapped.Reversed()) for f in bc.faces() if zlat(f)]
    sol = Solid(Shell(faces))
    return Part([Pos(0, 0, -thickness / 2) * Rot(0, 0, -twist_deg / 2) * sol])


def helical_twist_deg(module_n, teeth, thickness, helix_angle, left=False):
    """Torsion total (grados) de la extrusion: b tan(beta)/(d/2), con d = z mn / cos(beta). Positivo = helice derecha."""
    beta = math.radians(helix_angle)
    rp = module_n * teeth / math.cos(beta) / 2.0
    return math.degrees(thickness * math.tan(beta) / rp) * (-1 if left else 1)


def helical_gear(module_n, teeth, thickness, helix_angle, left=False, pressure_angle=20.0,
                 backlash=0.15, bore=0.0, hub_diameter=0.0, hub_length=0.0, shift=0.0, shift_auto=False, tip_relief=0.0) -> Part:
    """Helicoidal ISO 21771: modulo NORMAL `module_n`, alpha_n = pressure_angle, angulo de helice `helix_angle` (grados).
    Dos engranajes engranan en ejes paralelos si tienen mismo modulo/angulo y manos OPUESTAS.
    Distancia entre ejes = (module_n / cos(helix)) * (z1+z2) / 2 (con desplazamiento: center_distance(...)).
    da = d + 2 mn (ha*+xn), df = d - 2 mn (hf*-xn) con d = z mn / cos(beta) (la altura del diente va en modulo NORMAL)."""
    g = get_gear(float(module_n), int(teeth), float(pressure_angle), float(helix_angle), float(shift), bool(shift_auto), float(backlash),
                 float(tip_relief), False, float(thickness), False)      # API antigua: sin acortamiento de cabeza
    twist = helical_twist_deg(module_n, teeth, thickness, helix_angle, left)
    body = _twist_solid(g.points(), thickness, twist)
    if hub_diameter and hub_length:
        body += Pos(0, 0, thickness / 2) * Cylinder(hub_diameter / 2, hub_length, align=(Align.CENTER, Align.CENTER, Align.MIN))
    if bore:
        total = thickness + hub_length
        body -= Pos(0, 0, -thickness / 2 - 1) * Cylinder(bore / 2, total + 2, align=(Align.CENTER, Align.CENTER, Align.MIN))
    return body


def lead_angle(module, starts, pitch_diameter):
    return math.degrees(math.atan(starts * module / pitch_diameter))


def worm(module, starts, pitch_diameter, length, left=False, pressure_angle=20.0, backlash=0.15,
         bore=0.0, pts_flank=8) -> Part:
    """Tornillo sin fin a lo largo de Z (centrado). module = modulo axial."""
    N, m = starts, module
    rp = pitch_diameter / 2
    ra, rr = rp + m, rp - 1.25 * m
    L = N * math.pi * m                      # avance por vuelta
    ta = math.tan(math.radians(pressure_angle))
    def half(r):                              # semiancho angular de la rosca a radio r
        t = math.pi * m / 2 - 2 * (r - rp) * ta - backlash / 2
        return math.pi * t / L
    radii = [rr + (ra - rr) * i / pts_flank for i in range(pts_flank + 1)]
    pts = []
    for k in range(N):
        c = 2 * math.pi * k / N
        pts += [(r, c - half(r)) for r in radii]
        pts += [(r, c + half(r)) for r in reversed(radii)]
        pts.append((rr, c + math.pi / N))     # fondo entre filetes
    xy = [(r * math.cos(t), r * math.sin(t)) for r, t in pts]
    twist = 360.0 * length / L * (-1 if left else 1)
    body = _twist_solid(xy, length, twist)
    if bore:
        body -= Cylinder(bore / 2, length + 2)
    return body


def worm_wheel(module, teeth, thickness, starts, worm_pitch_diameter, left=False, pressure_angle=20.0,
               backlash=0.15, bore=0.0, hub_diameter=0.0, hub_length=0.0) -> Part:
    """Rueda del sin fin: dientes inclinados el angulo de avance del tornillo (sin garganta)."""
    gamma = lead_angle(module, starts, worm_pitch_diameter)
    rp = module * teeth / 2
    twist = math.degrees(thickness * math.tan(math.radians(gamma)) / rp) * (-1 if left else 1)
    return twisted_gear(module, teeth, thickness, twist, pressure_angle, backlash, bore, hub_diameter, hub_length)
