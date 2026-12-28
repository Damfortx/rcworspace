"""Como Cloudflare: un script ajeno metido al final de cada página (inicio, /es y taller), que nuestra seguridad bloquea y que dispara un «error» de tipo SCRIPT.
Uso: python3 cloudflare_sim.py [puerto de la web = 8213] [puerto propio = 8214]"""
import http.server
import sys
import urllib.error
import urllib.request

WEB, PORT = (int(x) for x in (sys.argv[1:3] + ["8213", "8214"][len(sys.argv[1:3]):]))
TAG = b'<script defer src="https://static.cloudflareinsights.com/beacon.min.js/x" data-cf-beacon="{}"></script></body>'


class Same(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):                         # las redirecciones las sigue el navegador, no nosotros
        return None


OPEN = urllib.request.build_opener(Same)


class Srv(http.server.ThreadingHTTPServer):
    def handle_error(s, *a):                                     # el navegador se fue, o la web aún no arrancó
        pass


class H(http.server.BaseHTTPRequestHandler):
    def go(s):
        page = s.command == "GET" and s.path.split("?")[0] in ("/", "/es", "/workshop")
        n = int(s.headers.get("Content-Length") or 0)
        h = {k: v for k, v in s.headers.items() if k.lower() not in ("host", "connection", "content-length") and not (page and k.lower() == "accept-encoding")}
        rq = urllib.request.Request(f"http://127.0.0.1:{WEB}" + s.path, data=s.rfile.read(n) if n else (b"" if s.command == "POST" else None), headers=h, method=s.command)
        try:
            r = OPEN.open(rq)
        except urllib.error.HTTPError as e:
            r = e
        b = r.read()
        if page:
            b = b.replace(b"</body>", TAG)
        s.send_response(r.status if hasattr(r, "status") else r.code)
        for k, v in r.headers.items():
            if k.lower() not in ("content-length", "transfer-encoding", "connection", "etag"):
                s.send_header(k, v)
        s.send_header("Content-Length", str(len(b)))
        s.end_headers()
        s.wfile.write(b)
    do_GET = do_POST = do_HEAD = go

    def log_message(s, *a):
        pass


if __name__ == "__main__":
    Srv(("127.0.0.1", PORT), H).serve_forever()
