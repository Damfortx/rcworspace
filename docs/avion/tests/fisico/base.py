"""Lo físico de los aviones nuevos, mirado con un programa aparte: rayos sobre las mallas ya hechas (dex.py), sin usar las comprobaciones del taller.
Deja sus datos en la carpeta de la variable FISICO (o ./fisico_tmp). Los nombres son los de test_twin.mjs («racer 1500», «barrel golden_racer def»…).

    FISICO=<carpeta> .venv/bin/python docs/avion/tests/fisico/base.py prepara             los diseños de la página, con sus baterías y pesos
    … base.py construye NOMBRE…     piezas impresas de verdad, con servos (1 a 4 min cada uno: con heavy.sh)
    … base.py planos NOMBRE…        planos de foamboard, con servos (unos 10 s)
    … impreso.py NOMBRE…            cierran, caben, no se pisan; mandos y varillas de tope a tope; tubos y alambres
    … espuma.py NOMBRE…             lo mismo en foamboard, y que en las planchas nada se pisa ni se sale
    … bateria.py NOMBRE…            si la batería entra por la tapa y llega a su sitio
    … suelo.py NOMBRE…              peso y CG con las piezas de verdad, ruedas, hélices
    … vuela.py [todos]              margen y guiñada con los cuerpos de verdad, frente a los de siempre; tubo del ala
"""
import gzip, json, os, subprocess, sys, time
W = os.path.abspath(os.environ.get('FISICO') or 'fisico_tmp'); H = os.path.dirname(os.path.abspath(__file__)); T = os.path.abspath(H + '/../../../..'); sys.path[:0] = [T, H]; sys.dont_write_bytecode = True
DIS = lambda: {j['n']: j for j in json.load(open(W + '/pag.json'))['out']}


class N(json.JSONEncoder):
    def default(s, o): return o.tolist() if hasattr(o, 'tolist') else str(o)


def guarda(n, r, k):
    os.makedirs(f'{W}/{k}', exist_ok=True)
    json.dump(r, gzip.open(f"{W}/{k}/{n.replace(' ', '_')}.json.gz", 'wt'), cls=N)


def lee(n, k): return json.load(gzip.open(f"{W}/{k}/{n.replace(' ', '_')}.json.gz"))


def main(que, L):
    os.makedirs(W, exist_ok=True)
    if que == 'prepara':
        r = subprocess.run(['node', H + '/../test_twin.mjs'], capture_output=True, text=True); assert not r.returncode, r.stderr[-2000:]
        open(W + '/pag.json', 'w').write(r.stdout); print(*DIS(), sep=' · '); return
    from mech3d import aircraft as A, aircraft_build as bl, foamboard as fb, radio_links as RL
    D = DIS()
    for n in L:
        t, raw = time.time(), D[n]['design']
        if que == 'planos':
            raw = dict(raw, foam=dict(wing_method='auto', thickness=5, paper=True, spar='foam_box'), build={'method': 'foamboard'}); a = RL.auto_response(raw, 'foamboard'); raw['radio'] = RL.strip(a['radio'])
            P = fb.plans(raw); P['_check'] = {k: a['check'][k] for k in ('controls', 'links', 'servos', 'warnings')}; P['_raw'] = raw; guarda(n, P, 'f'); print(n, f'{time.time() - t:.0f} s', P['summary']['sheets'], 'planchas', flush=True)
        else:
            a = RL.auto_response(raw, 'print3d'); d = A.normalize_design(dict(raw, radio=RL.strip(a['radio']))); r = json.loads(bl.build_json(d))
            r['_check'] = {k: v for k, v in a['check'].items() if not k.startswith('_')}; r['_d'] = d; guarda(n, r, 'b'); print(n, len(r['pieces']), 'piezas', r['warnings'], f'{time.time() - t:.0f} s', flush=True)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
