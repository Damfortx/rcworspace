import sys, time
sys.path.insert(0, ".")
import test_server as T
from mech3d import aircraft as A
import numpy as np
d = A.normalize_design({})
s = A.Surf("wing", d["wing"], A.get_airfoil("clarky-il"), A.get_airfoil("clarky-il"))
o = s.solid(0, 250)
t0 = time.time()
r = np.random.default_rng(0).uniform([140, 0, 0], [340, 250, 50], (4000, 3))
n = T._inside_many(o, r).sum()
print(n, n / 4000 * 200 * 250 * 50, o.volume, time.time() - t0)
