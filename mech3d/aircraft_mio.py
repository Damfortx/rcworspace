"""«Lo que ya tengo»: el equipo de la persona (assist.mio) en las cuentas de peso y equilibrio. La misma sustitución que app/static/plane/tengo_mio.js: si cambias una, cambia la otra.
mio = {m: [g, W, KV, talla], p: [pulgadas, paso], e: [A, g], b: [celdas, mAh, g, ancho, alto, largo], s: [clase, g], edf: [mm, empuje, W, g]}; o 1 = «lleva equipo propio, pero aquí no se dice cuál» (lo que recibe el servidor)."""
import functools
import math

PROPIO = "Con tu propio equipo, el sitio de la batería y el plomo los dice el taller en «Armarlo»."

MEDIDAS, NUEVAS = 2, ("morro", "brazo", "hueco", "pila", "cola", "capsula", "espuma", "boca", "corto")      # las medidas de fábrica de ahora (28-12-2026); un avión sin assist.v = 2 sigue con las de antes

SERVO = ("5g", "9g", "mg90")


def mio_de(raw):
    a = (raw or {}).get("assist")
    return a.get("mio") if isinstance(a, dict) else None


def tipo(T, a):
    """Los números del tipo de avión para ESTE avión: los hechos antes de cambiar las medidas de fábrica (sin assist.v = 2) siguen con los de entonces (= conMio de tengo_mio.js)."""
    if not T or "antes" not in T:
        return T
    v = version(a)
    if v < MEDIDAS:
        return {k: q for k, q in {**T, **T["antes"]}.items() if k not in NUEVAS and k not in ("antes", "v", "v2")}
    if "v2" in T and v < T.get("v", MEDIDAS):                   # retocado después (v: 3 en su fila): los hechos con assist.v = 2 siguen con lo de `v2`
        return {k: q for k, q in {**T, **T["v2"]}.items() if k not in ("v", "v2", "espuma", "boca", "corto")}
    return T


def version(a):
    """Con qué medidas de fábrica se hizo este avión: 0 (antes del 28-12-2026), 2 o 3."""
    v = a.get("v") if isinstance(a, dict) else None
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else 0


def capacidad(T, L, need, cells, M, nb=1, b=0):
    """La batería que se compra (= capacidad de sizing.js): con T["pila"], la de la lista que más se acerca a esa parte del peso; nunca menos que la justa para el vuelo previsto.
    T["boca"] = [k, c]: el ala no deja abrir una tapa de más de k · envergadura − c; si la batería es más larga, la siguiente más corta.
    T["corto"] = [envergadura, k]: por debajo de esa envergadura, la justa es para k veces el vuelo previsto."""
    if T.get("corto") and b and b < T["corto"][0]:
        need *= T["corto"][1]
    justa = next((v for v in L if v >= need * 0.92), L[-1])
    if not T.get("pila"):
        return justa
    pide, v = max(1, (T["pila"] * M / nb - 6) / (0.028 * cells)), L[0]
    for c in L:
        if abs(math.log(c / pide)) < abs(math.log(v / pide)) - 1e-9:
            v = c
    if T.get("boca") and b:
        while v > L[0] and _largo(cells, v) > T["boca"][0] * b - T["boca"][1]:
            v = L[L.index(v) - 1]
    return max(v, justa)


def _largo(cells, mAh):
    R = lambda x: math.floor(x + 0.5)
    return R(min(200, max(40, 3800 * mAh * cells * 3.7 / 1000 / (R(30 + 0.002 * mAh) * R(6.5 * cells + 0.0015 * mAh)))))


def _nums(v, n, a=0):
    return isinstance(v, (list, tuple)) and len(v) >= n and all(isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x) and a <= x < 1e5 for x in v[:n])


def con_mio(fn):
    """Para elec(d, raw): lo de siempre, con los pesos y medidas del equipo de la persona encima."""
    @functools.wraps(fn)
    def g(d, raw=None):
        E, K = fn(d, raw), mio_de(raw)
        if not isinstance(K, dict):
            return E
        E = dict(E)
        n = E.get("nm", 1 if E.get("P") else 0)
        if _nums(K.get("b"), 6, 1):
            c, mah, w8, w, h, ln = K["b"][:6]
            E["batt"] = {**E["batt"], "cells": c, "mAh": mah, "g": w8, "w": w, "h": h, "len": ln}
            E.update({k: v for k, v in (("cells", c), ("mAh", mah)) if k in E})
        lay = ((raw or {}).get("engines") or {}).get("layout")
        if n and lay in ("edf", "edf_pods"):
            if _nums(K.get("edf"), 4):
                E["motor_g"], E["P"] = K["edf"][3], K["edf"][2] * n
        elif n:
            if _nums(K.get("m"), 3):
                E["motor_g"], E["P"] = K["m"][0], K["m"][1] * n
            if _nums(K.get("p"), 1):
                mm = math.floor(K["p"][0] * 25.4 + 0.5)
                E["prop_g"] = math.floor(0.00025 * mm * mm + 2 + 0.5)
                if "prop_mm" in E:
                    E["prop_mm"] = mm
        if n and _nums(K.get("e"), 2):
            E["esc_g"] = K["e"][1]
            if "amps" in E:
                E["amps"] = K["e"][0]
        if isinstance(K.get("s"), (list, tuple)) and K["s"] and isinstance(K["s"][0], str) and K["s"][0] in SERVO and _nums(K["s"][1:], 1):
            E["servo_g"] = K["s"][1]
            if "servo" in E:
                E["servo"] = K["s"][0]
        if "total" in E:
            E["total"] = max(n, 1) * (E["motor_g"] + E["prop_g"] + E["esc_g"]) + E.get("nb", 1) * E["batt"]["g"] + E["rx_g"] + E["nServo"] * E["servo_g"] + E["wires_g"]
        return E
    return g
