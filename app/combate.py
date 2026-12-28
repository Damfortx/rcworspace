"""Los disparos del simulador en una sala: quién manda, quién está vivo y quién le dio a quién. Lo llama app/rooms.py; aquí no hay red ni física ni relojes en marcha.
Un disparo es un estado de vuelo con la bandera 32: el servidor sabe desde dónde y hacia dónde salió. Un impacto lo dice quien dispara («mi disparo s le dio al estado o de tal, que es el que yo veía»)
y aquí se mira que sea creíble. Vida, derribos y caídas sólo se cuentan aquí. Contrato: docs/avion/specs/combate.md. Pruebas: docs/avion/tests/test_combate.py"""
import json
import math
from collections import deque

LIFE = 6                                                        # impactos que derriban
SHOT = 32                                                       # la bandera de «aquí sale un disparo»
RATE, BURST = 8.0, 4.0                                          # disparos/s, y cuántos de golpe (la red los junta)
COOL, HEAT = 3.4, 26.0                                          # se enfría (disparos/s) y aguanta: un poco más que el cliente (sim_tiros.js), para no quitarle ninguno a quien juega limpio
SPEED, FLIGHT, G = 140.0, 1.1, 9.81                             # la bala: m/s además de lo que lleva el avión, y cuánto dura
TILT = math.radians(-3.0)                                       # la mira, respecto al morro (la misma de FPV en sim_escena.js)
NEAR, LAG = 3.0, (-0.05, 1.6)                                   # m de margen al pasar; s entre lo que vio y lo que pasaba
LOW, BACK, STUCK = 1.5, 3.0, 12.0                               # m del suelo sin combate; s hasta volver, y tope por si nunca dice que volvió
SHIELD, SHIELD_GAP, HEAL, BLAME = 4.0, 20.0, 12.0, 8.0          # protección al volver y cada cuánto como mucho; sin recibir, como nuevo; estrellarse en ese rato es del que dio
JUMP_V, JUMP_M, JUMP_S = 90.0, 45.0, 1.0                        # más de esto entre dos estados es volver a empezar: ese rato no se dispara
KEEP_S, KEEP_N, MEMORY = 180.0, 16, 64                          # a quien se le cortó la red se le guarda el marcador; estados recordados de cada uno (unos 4 s)

_wars = {}                                                      # código de sala → War


class War:
    __slots__ = ("on", "maker", "gone")

    def __init__(self, on):
        self.on, self.maker, self.gone = on, None, {}           # gone: llave → (Fighter, cuándo)


class Fighter:
    __slots__ = ("life", "kills", "falls", "shield", "gave", "back", "fresh", "hurt", "by", "flying", "broken", "jump", "past", "quick", "heat", "last")

    def __init__(self):
        self.life, self.kills, self.falls, self.by = LIFE, 0, 0, None
        self.gave = self.hurt = self.jump = -1e9
        self.shield = self.back = 0.0
        self.quick, self.heat, self.last = BURST, HEAT, 0.0
        self.rest()

    def rest(self):
        """Conexión nueva: lo de antes no sirve para mirar impactos (los números de estado empiezan otra vez)."""
        self.fresh = self.flying = self.broken = False
        self.past = deque(maxlen=MEMORY)                        # [seq, cuándo, x, y, z, w, i, j, k, vx, vy, vz, disparo sin usar, vuela]

    def find(self, seq):
        return next((s for s in reversed(self.past) if s[0] == seq), None)


def _score(f):
    return [f.life, f.kills, f.falls]


def _say(room, o):
    s = json.dumps(o, separators=(",", ":"))
    for p in room.values():
        if p.war:
            p.say(s)


def _boss(w, room):
    """Quién manda en el interruptor: quien creó la sala y, si no está, el de número más bajo."""
    there = {i: p.war for i, p in room.items() if p.war}
    return next((i for i, f in there.items() if f is w.maker), min(there, default=None))


def _table(w, room):
    _say(room, {"t": "combate", "on": w.on, "manda": _boss(w, room), "p": {str(i): _score(p.war) for i, p in sorted(room.items()) if p.war}})


# ================================================================================================ entrar, salir, el interruptor
def wants(hello):
    """Del saludo: None si ese navegador no sabe de combate; si no, cómo quiere la sala si la crea."""
    return hello.get("combate") is not False if hello.get("tiros") == 1 else None


def joins(p, room, old, t):
    """p.war llega como lo dejó wants(); sale como su Fighter o None."""
    wish, w = p.war, _wars.get(p.code)
    made = w is None
    if made:
        w = _wars[p.code] = War(wish is not False)
    p.war = None
    if wish is not None:
        kept = w.gone.pop(p.key, None) if p.key else None
        f = old.war if old else kept[0] if kept and t - kept[1] < KEEP_S else None
        p.war = f or Fighter()
        p.war.rest()
        if made:
            w.maker = p.war
        _table(w, room)


def leaves(p, room, t):
    """Ya no está en room."""
    w = _wars.get(p.code)
    if not room:
        _wars.pop(p.code, None)
    elif w and p.war:
        if p.key:
            w.gone[p.key] = (p.war, t)
            while len(w.gone) > KEEP_N:
                del w.gone[next(iter(w.gone))]
        _table(w, room)


def switch(p, room, on):
    w = _wars.get(p.code)
    if not w or not p.war or not isinstance(on, bool) or on == w.on or room.get(p.id) is not p or _boss(w, room) != p.id:
        return
    w.on = on
    for o in room.values():
        if o.war:
            f = o.war
            f.life, f.by, f.shield, f.fresh = LIFE, None, 0.0, False
    _table(w, room)


# ================================================================================================ cada estado de vuelo
def state(p, room, v, t):
    """v = los 17 números del estado. → (banderas, byte 39) que ven los demás."""
    f, me, w = v[1] & 31, p.war, _wars.get(p.code)
    if not me or not w or not w.on:
        return f, 0
    flying, past = f & 1 and not f & 14, me.past
    if past and math.dist(v[4:7], past[-1][2:5]) > JUMP_M + JUMP_V * (t - past[-1][1]):
        me.jump = t
    new = flying and (not me.flying or me.jump == t)
    if not me.life:
        me.fresh = me.fresh or new
        if t >= me.back and me.fresh and flying or t >= me.back + STUCK:
            me.life, me.by, me.fresh = LIFE, None, False
            _shield(p, me, t)
    elif f & 4 and not me.broken:
        _down(w, room, p, me.by if t - me.hurt < BLAME else None, t)
    elif new and t - me.gave > SHIELD_GAP:
        _shield(p, me, t)
    elif me.life < LIFE and t - me.hurt > HEAL:
        me.life, me.by = LIFE, None
        p.say(f'{{"t":"vida","vida":{LIFE},"escudo":0}}')
    me.flying, me.broken = bool(flying), bool(f & 4)
    dt, me.last = max(0.0, t - me.last), t
    me.quick, me.heat = min(BURST, me.quick + dt * RATE), min(HEAT, me.heat + dt * COOL)
    shot = bool(v[1] & SHOT and flying and me.life and v[6] < -LOW and t - me.jump >= JUMP_S and me.quick >= 1 and me.heat >= 1)
    if shot:
        me.quick, me.heat, me.shield = me.quick - 1, me.heat - 1, 0.0
        f |= SHOT
    past.append([v[2], t, *v[4:7], *(x / 32767 for x in v[7:11]), *(x / 100 for x in v[11:14]), shot, bool(flying)])
    return f, LIFE - me.life | (16 if t < me.shield or v[6] >= -LOW else 0)


def _shield(p, me, t):
    me.shield, me.gave = t + SHIELD, t
    p.say(f'{{"t":"vida","vida":{me.life},"escudo":{SHIELD:g}}}')


def _down(w, room, p, by, t):
    """p cae. by: el Fighter que lo hizo, si sigue en la sala."""
    me = p.war
    me.life, me.falls, me.back, me.fresh, me.by = 0, me.falls + 1, t + BACK, False, None
    who = next((i for i, o in room.items() if by and o.war is by and o is not p), None)
    if who is not None:
        by.kills += 1
    _say(room, {"t": "derribo", "de": who, "a": p.id, "p": {str(i): _score(room[i].war) for i in (who, p.id) if i is not None}})


# ================================================================================================ «le di»
def hit(p, room, o, t):
    w, me, i = _wars.get(p.code), p.war, o.get("id")
    if not me or not w or not w.on or type(i) is not int or i == p.id or room.get(p.id) is not p:
        return
    foe = room[i].war if i in room else None
    if not foe or not foe.life or not foe.flying or t < foe.shield:
        return
    a, b = me.find(o.get("s")), foe.find(o.get("o"))
    if not a or not b or not a[12] or not b[13] or b[4] >= -LOW or not credible(a, b, t):
        return
    a[12] = False                                               # cada disparo, un impacto
    foe.life, foe.hurt, foe.by = foe.life - 1, t, me
    s = f'{{"t":"toque","de":{p.id},"a":{i},"vida":{foe.life}}}'
    p.say(s)
    room[i].say(s)
    if not foe.life:
        _down(w, room, room[i], me, t)


def credible(a, b, t):
    """¿La bala del disparo a pudo pasar por el avión visto en el estado b?"""
    qw, x, y, z = a[5:9]
    n = qw * qw + x * x + y * y + z * z
    c, s = math.cos(TILT) / n, -math.sin(TILT) / n              # la mira en ejes del avión: (cos, 0, −sen) con z hacia abajo
    d = (c * (qw * qw + x * x - y * y - z * z) + s * 2 * (x * z + qw * y), c * 2 * (x * y + qw * z) + s * 2 * (y * z - qw * x), c * 2 * (x * z - qw * y) + s * (qw * qw - x * x - y * y + z * z))
    v = [a[9 + k] + SPEED * d[k] for k in range(3)]
    r, u = [b[2 + k] - a[2 + k] for k in range(3)], b[9:12]     # hasta él, y su velocidad: entre dos paquetes se le ve un poco antes o después de ese estado
    vv, uu = sum(k * k for k in v), sum(k * k for k in u)
    if vv < 1:
        return False
    e = [0.0, 0.0, 0.0]
    for _ in range(3):
        f = sum((r[k] + e[k]) * v[k] for k in range(3)) / vv
        f = min(max(f, 0.0), FLIGHT + 0.1)
        m = [r[k] - v[k] * f - (G * f * f / 2 if k == 2 else 0.0) for k in range(3)]
        j = min(max(-sum(m[k] * u[k] for k in range(3)) / uu, -0.08), 0.32) if uu > 1e-6 else 0.0
        e = [u[k] * j for k in range(3)]
    return math.hypot(*(m[k] + e[k] for k in range(3))) <= NEAR and LAG[0] <= a[1] + f - b[1] <= LAG[1] and t - a[1] <= FLIGHT + 1.5
