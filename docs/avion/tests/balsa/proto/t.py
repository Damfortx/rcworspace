import sys; sys.path.insert(0, "."); import copy, time
from laserfmt import *
def naca(c=180, t=.12, n=60):
    b = np.linspace(0, np.pi, n); x = (1-np.cos(b))/2; y = 5*t*(.2969*x**.5-.126*x-.3516*x*x+.2843*x**3-.1036*x**4)
    U = np.c_[x, y][::-1]; L = np.c_[x, -y][1:-1]; return np.vstack([U, L])*c
def rib(x0, y0, k, tm=3.0):
    P = naca(); i = np.argmin(abs(P[:60, 0]-54)); yy = P[i, 1]; s = 6/2   # muesca de 6 mm (larguero) arriba
    top = P[:60]; a, b = top[top[:, 0] > 54+s], top[top[:, 0] < 54-s]
    ya, yb = np.interp(54+s, top[::-1, 0], top[::-1, 1]), np.interp(54-s, top[::-1, 0], top[::-1, 1])
    Q = np.vstack([a, [[54+s, ya], [54+s, ya-6], [54-s, ya-6], [54-s, yb]], b, P[60:]]) + [x0, y0]
    th = np.linspace(0, 2*np.pi, 49)[:-1]; C = np.c_[np.cos(th), np.sin(th)]*5 + [x0+90, y0-1]
    seven = np.array([[0, 3], [2, 3], [.6, 0]]) + [x0+110, y0-1]
    return [("MARK", seven, False), ("CUT_IN", offset(C, -k/2), True), ("CUT_OUT", offset(Q, k/2), True)], Q
k = .16; W, H = 300, 100
g = [rib(5, 20+30*i, k) for i in range(3)]; items = [x for op, _, _ in OPS for r, _ in g for x in r if x[0] == op]
t0 = time.time(); bad = check(items, W, H); print("bueno ->", bad, f"{time.time()-t0:.2f}s")
s, d = write_svg(items, W, H), write_dxf(items, W, H); open("plancha.svg", "w").write(s); open("plancha.dxf", "w").write(d)
A, w, h = read_svg(s); B = read_dxf(d)
print("svg/dxf iguales al original:", [max(np.abs(p[1]-q[1]).max() for p, q in zip(items, X)) for X in (A, B)], [p[0] for p in A] == [p[0] for p in B] == [p[0] for p in items], len(s), len(d))
R = items[-1][1]; q = g[2][1]
# ancho de la muesca tras cortar: el dibujado + kerf
xs = R[(abs(R[:, 0]-59) < 4) & (R[:, 1] < q[:, 1].max()-5) & (R[:, 1] > 80)]; print("muesca dibujada", np.ptp(xs[:, 0]).round(3), "-> cortada", (np.ptp(xs[:, 0])+k).round(3), "(pedida 6)")
print("área compensada ok:", round(area(R)-area(q), 2), "~ perímetro*k/2 =", round(np.hypot(*(q-np.roll(q, 1, 0)).T).sum()*k/2, 2))
# fallos provocados
def bug(name, f):
    it = copy.deepcopy(items); f(it); print(f"{name:22}", check(it, W, H) or "NO DETECTADO")
bug("corte abierto", lambda i: i.__setitem__(-1, (i[-1][0], i[-1][1], False)))
bug("línea repetida", lambda i: i.append(i[-1]))
bug("fuera de plancha", lambda i: i.__setitem__(-1, ("CUT_OUT", i[-1][1]+[0, 30], True)))
bug("piezas pegadas", lambda i: i.__setitem__(-1, ("CUT_OUT", i[-1][1]-[0, 8.5], True)))
bug("interior como exterior", lambda i: i.__setitem__(3, ("CUT_IN", i[3][1]+[0, 15], True)))
bug("orden", lambda i: i.reverse())
bug("cruce", lambda i: i[-1][1].__setitem__([10, 14], i[-1][1][[14, 10]]))
for kk in (.08,.16,.25,.4): r,_=rib(5,20,kk); print("kerf",kk,"cruces",crosses(r[-1][1]),"lado min",round(float(np.hypot(*(r[-1][1]-np.roll(r[-1][1],1,0)).T).min()),3))
for nm, f in (("text", lambda s: s.replace("</svg>", "<text>a</text></svg>")), ("px", lambda s: s.replace('300mm"', '300"', 1)), ("class", lambda s: s.replace('style="fill:none;stroke:#FF0000;stroke-width:0.025"', 'class="cut"', 1))):
    try: read_svg(f(s)); print(nm, "NO DETECTADO")
    except Exception as e: print("svg", nm, "-> detectado", type(e).__name__)
