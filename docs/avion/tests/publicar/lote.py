"""Corre una lista de pruebas (nombre|orden por línea) con N a la vez; deja cada salida y un resumen.   python lote.py CARPETA N LISTA"""
import os
import queue
import subprocess
import sys
import threading
import time

out, n, lst = sys.argv[1], int(sys.argv[2]), sys.argv[3]
os.makedirs(out, exist_ok=True)
q, L = queue.Queue(), threading.Lock()
for l in open(lst):
    l = l.strip()
    if l and l[0] != "#":
        q.put(l.split("|", 1))


def w():
    while True:
        try:
            k, c = q.get_nowait()
        except queue.Empty:
            return
        t, f = time.time(), f"{out}/{k}.txt"
        r = subprocess.run(["timeout", "-s", "INT", "1300", "bash", "-c", c], stdout=open(f, "w"), stderr=subprocess.STDOUT).returncode
        x = [a for a in open(f, errors="replace").read().strip().splitlines() if a.strip()]
        with L:
            print(f"{'OK ' if r == 0 else 'MAL'} {k} {r} {time.time() - t:.0f}s · {(x or ['?'])[-1][:200]}", file=open(out + "/resumen", "a"))


T = [threading.Thread(target=w) for _ in range(n)]
[t.start() for t in T]
[t.join() for t in T]
print("FIN", file=open(out + "/resumen", "a"))
