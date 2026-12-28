"""Servidor de mentira para mirar y probar sólo el inicio (sin taller): sirve en.html y es.html como los sirve app/public.py, con la misma seguridad (CSP con huellas),
la lista de la Comunidad que se le diga y un /workshop vacío. Uso suelto: PORT=8197 nice -n 15 python3 serve.py"""
import base64, gzip, hashlib, http.server, json, os, re, threading
HERE = os.path.dirname(os.path.abspath(__file__)); WEB = os.path.normpath(os.path.join(HERE, '../../../app/static/plane/home'))
CF = b'<script defer src="https://static.cloudflareinsights.com/beacon.min.js/x" data-cf-beacon="{}"></script></body>'
MIME = {'webp': 'image/webp', 'woff2': 'font/woff2', 'jpg': 'image/jpeg', 'css': 'text/css', 'bin': 'application/octet-stream'}


class State:                                                     # lo que cambia cada prueba
    items, api, cfg, cloudflare, seen, asked, slow = [], 200, {'shared': True, 'count': True, 'pre': ['/pre/a.js']}, False, [], [], {}


def page(lang):
    t = open(f'{WEB}/{lang}.html', encoding='utf-8').read(); assert t.count('id="cfg">{}</script>') == 1
    t = t.replace('id="cfg">{}</script>', 'id="cfg">' + json.dumps(State.cfg).replace('<', '\\u003c') + '</script>')
    hs = ' '.join("'sha256-" + base64.b64encode(hashlib.sha256(s.encode()).digest()).decode() + "'" for s in re.findall(r'<script(?![^>]*\ssrc=)[^>]*>(.*?)</script>', t, flags=re.S))
    return t.encode(), f"default-src 'none'; script-src {hs}; style-src 'unsafe-inline'; img-src 'self' data:; font-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'self'"


class Srv(http.server.ThreadingHTTPServer):
    def handle_error(s, *a): pass                                  # el navegador se fue a mitad de un archivo


class H(http.server.BaseHTTPRequestHandler):
    def log_message(s, *a): pass

    def out(s, code, b=b'', typ='text/html; charset=utf-8', **h):
        z = b and not typ.startswith(('font', 'image')); b = gzip.compress(b, 9) if z else b
        s.send_response(code); s.send_header('Content-Type', typ); s.send_header('Content-Length', str(len(b)))
        if z: s.send_header('Content-Encoding', 'gzip')
        for k, v in h.items(): s.send_header(k.replace('_', '-'), v)
        s.end_headers(); s.wfile.write(b)

    def do_POST(s):
        State.seen.append(json.loads(s.rfile.read(int(s.headers.get('Content-Length', 0))) or b'{}')); s.out(204)

    def do_GET(s):
        p = s.path.split('?')[0]; State.asked.append(s.path)
        if p in ('/', '/es'):
            b, csp = page('es' if p == '/es' else 'en'); return s.out(200, b.replace(b'</body>', CF) if State.cloudflare else b, Content_Security_Policy=csp, Cache_Control='no-cache')
        if p == '/api/plane/shared': return s.out(State.api, json.dumps({'items': State.items, 'page': 0, 'more': False, 'total': len(State.items)}).encode(), 'application/json')
        if p in ('/community', '/my-planes'): return s.out(302, Location='/workshop#' + {'/community': 'community', '/my-planes': 'mine'}[p])
        if p in ('/workshop', '/pre/a.js'): return s.out(200, b'<!doctype html><title>taller</title>taller')
        f = os.path.normpath(WEB + p.replace('/static/plane/home', '', 1))
        if p.endswith('/avion/balsa.bin'): return s.out(200, open(HERE + '/gen/balsa.bin', 'rb').read(), MIME['bin'])          # sólo para stills.py: no se publica
        if not p.startswith('/static/plane/home/') or not f.startswith(WEB) or f.endswith('.html') or not os.path.isfile(f): return s.out(404, b'no')
        if f.endswith('.bin') and State.slow.get(os.path.basename(f)) == 'no': return s.out(503, b'no')
        s.out(200, open(f, 'rb').read(), MIME[f.rsplit('.', 1)[1]])


def start(port=None):
    srv = Srv(('127.0.0.1', port or int(os.environ.get('PORT', 8197))), H); threading.Thread(target=srv.serve_forever, daemon=True).start(); return f'http://127.0.0.1:{srv.server_port}/'


if __name__ == '__main__':
    print(start()); threading.Event().wait()
