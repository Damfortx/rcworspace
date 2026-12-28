import sys, time, json, traceback
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../..')))
from mech3d import aircraft as A
import build123d as b

log = []
for meth in ("cut", "fuse", "__and__"):
    orig = getattr(b.Shape, meth)

    def wrap(self, *a, _o=orig, _m=meth, **k):
        t0 = time.time()
        r = _o(self, *a, **k)
        dt = time.time() - t0
        if dt > 0.15:
            st = traceback.extract_stack(limit=4)[-2]
            log.append((round(dt, 2), _m, st.lineno, st.line))
        return r
    setattr(b.Shape, meth, wrap)

orig_loft = A._loft


def loft(p):
    t0 = time.time()
    r = orig_loft(p)
    dt = time.time() - t0
    if dt > 0.1:
        st = traceback.extract_stack(limit=3)[-2]
        log.append((round(dt, 2), "loft", st.lineno, st.line))
    return r
A._loft = loft

d = A.normalize_design(json.loads(sys.argv[1]) if len(sys.argv) > 1 else {})
t0 = time.time()
comps = A._components(d)
print("total", time.time() - t0)
for x in sorted(log, reverse=True)[:25]:
    print(x)
print("sum logged", sum(x[0] for x in log))
