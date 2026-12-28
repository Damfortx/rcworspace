"""Saca los textos en español de los módulos Python del taller de aviones (mismo formato que extract_js.cjs). Uso: python extract_py.py archivo.py… > salida.json"""
import ast
import json
import os
import re
import sys

H = "\x01"
FMT = re.compile(r"%(?:\([^)]*\))?[-+ #0]*\d*(?:\.\d+)?[sdfgeixr]")


def alts(n, depth=0):
    """expresión → lista de variantes de texto (H = hueco), o None si no es texto"""
    if isinstance(n, ast.Constant):
        return [n.value] if isinstance(n.value, str) else None
    if isinstance(n, ast.JoinedStr):
        out = [""]
        for v in n.values:
            a = alts(v.value, depth + 1) if isinstance(v, ast.FormattedValue) else alts(v)
            out = [x + y for x in out for y in (a or [H])][:200]
        return out
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Add):
        a, b = alts(n.left, depth), alts(n.right, depth)
        if a is None and b is None:
            return None
        return [x + y for x in (a or [H]) for y in (b or [H])][:200]
    if isinstance(n, ast.BinOp) and isinstance(n.op, ast.Mod):
        a = alts(n.left, depth)
        return a and [FMT.sub(H, x) for x in a]
    if isinstance(n, ast.IfExp):
        a, b = alts(n.body, depth), alts(n.orelse, depth)
        if a is None and b is None:
            return None
        return (a or [H]) + (b or [H])
    if isinstance(n, ast.BoolOp):
        L = [alts(v, depth) for v in n.values]
        if isinstance(n.op, ast.And):
            return None if L[-1] is None else L[-1] + [""]
        if all(x is None for x in L):
            return None
        return [y for x in L for y in (x or [H])]
    if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "format":
        a = alts(n.func.value, depth)
        return a and [re.sub(r"\{[^{}]*\}", H, x) for x in a]
    return None


BAD = {"get", "startswith", "endswith", "split", "strip", "replace", "join", "encode", "open", "compile", "match", "search", "sub", "findall", "pop", "setdefault", "isinstance", "getattr", "hasattr", "index", "count"}
out = []


def visit(n, base, par=None, fld=None, call=""):
    if isinstance(n, (ast.Module, ast.FunctionDef, ast.ClassDef, ast.AsyncFunctionDef)) and n.body and isinstance(n.body[0], ast.Expr) and isinstance(n.body[0].value, ast.Constant):
        for c in n.body[1:]:
            visit(c, base, n)
        return
    if isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant):
        return
    a = alts(n) if isinstance(n, ast.expr) else None
    if a is not None:
        k = "text"
        if isinstance(par, (ast.Subscript,)) or isinstance(par, ast.Dict) and fld == "keys" or isinstance(par, ast.Compare):
            k = "id"
        elif call in BAD:
            k = "arg"
        prop = ""
        if isinstance(par, ast.Dict) and fld == "values":
            i = par.values.index(n)
            prop = getattr(par.keys[i], "value", "") if par.keys[i] is not None else ""
        elif isinstance(par, ast.keyword):
            prop = par.arg or ""
        elif call:
            prop = call
        for t in dict.fromkeys(a):
            for ln in t.split("\n"):
                if ln.strip():
                    out.append(dict(f=base, l=n.lineno, k=k, prop=str(prop), t=ln))
        # dentro: sólo lo que no era texto
        for c in ast.walk(n):
            if c is not n and isinstance(c, ast.expr) and alts(c) is None:
                for d in ast.iter_child_nodes(c):
                    if isinstance(d, ast.expr) and alts(d) is not None:
                        visit(d, base, c, next((f for f, v in ast.iter_fields(c) if v is d or isinstance(v, list) and d in v), None), c.func.attr if isinstance(c, ast.Call) and isinstance(c.func, ast.Attribute) else c.func.id if isinstance(c, ast.Call) and isinstance(c.func, ast.Name) else "")
        return
    cal = ""
    if isinstance(n, ast.Call):
        cal = n.func.attr if isinstance(n.func, ast.Attribute) else n.func.id if isinstance(n.func, ast.Name) else ""
        if isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) and n.func.value.id == "self":
            cal = "self." + cal                                 # (self.sub(…) escribe un subtítulo; re.sub(…) no)
    for f, v in ast.iter_fields(n):
        for c in v if isinstance(v, list) else [v]:
            if isinstance(c, ast.AST):
                visit(c, base, n, f, cal if f == "args" else "")


for fn in sys.argv[1:]:
    visit(ast.parse(open(fn, encoding="utf-8").read()), os.path.basename(fn))
seen, res = set(), []
for o in out:
    k = (o["f"], o["l"], o["t"], o["k"])
    if k not in seen:
        seen.add(k)
        res.append(o)
json.dump(res, sys.stdout, ensure_ascii=False)
