"""El recorrido entero en Firefox (WebDriver BiDi) y en WebKitGTK, el motor de Safari:  python3 otros.py firefox|webkit [URL]   (las muestras van dentro del guion; las hace muestras.mjs en IMP_MUESTRAS)"""
import ctypes as C, json, os, re, shutil, subprocess, sys, tempfile, time
from base import HERE, URL, M
import base64
from ui_cdp import WS
U = sys.argv[2] if len(sys.argv) > 2 else URL; JS = "const MUESTRAS=" + json.dumps({n: base64.b64encode(open(os.path.join(M, n), "rb").read()).decode() for n in ("caza_mm.stl", "caza_pulgadas.3mf", "biplano.obj")}) + ";" + open(os.path.join(HERE, "humo.js")).read()


OUT = []
def said(s): print(s); OUT.append(str(s))


def firefox():
    prof = tempfile.mkdtemp(prefix="e3ff_"); port = 9471
    open(prof + "/user.js", "w").write('user_pref("webgl.force-enabled",true);user_pref("datareporting.policy.dataSubmissionEnabled",false);user_pref("browser.shell.checkDefaultBrowser",false);')
    p = subprocess.Popen(["firefox", "--headless", "--no-remote", "--profile", prof, f"--remote-debugging-port={port}", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(150):
            try: ws = WS(f"ws://127.0.0.1:{port}/session"); break
            except Exception: time.sleep(.2)
        ws.call("session.new", capabilities={}); ctx = ws.call("browsingContext.getTree")["result"]["contexts"][0]["context"]; ws.call("session.subscribe", events=["log.entryAdded"])
        ws.call("browsingContext.navigate", context=ctx, url=U, wait="complete"); r = ws.call("script.evaluate", expression=f"(async()=>{{{JS}}})().then(JSON.stringify,e=>'ERROR '+e+' '+(e&&e.stack))", target={"context": ctx}, awaitPromise=True); said(r["result"].get("result", r).get("value"))
        print("consola:", [e["params"].get("text", "")[:200] for e in ws.events if e.get("method") == "log.entryAdded" and e["params"].get("level") == "error"][:6])
    finally: p.terminate(); p.wait(10); shutil.rmtree(prof, ignore_errors=True)


def webkit():
    gtk = C.CDLL("libgtk-3.so.0"); wk = C.CDLL("libwebkit2gtk-4.1.so.0"); gl = C.CDLL("libglib-2.0.so.0")
    for f in (gtk.gtk_offscreen_window_new, wk.webkit_web_context_new_ephemeral, wk.webkit_web_view_new_with_context, wk.webkit_web_view_get_settings): f.restype = C.c_void_p
    wk.webkit_web_view_get_title.restype = C.c_char_p; gtk.gtk_init(None, None); w = C.c_void_p(gtk.gtk_offscreen_window_new()); v = C.c_void_p(wk.webkit_web_view_new_with_context(C.c_void_p(wk.webkit_web_context_new_ephemeral())))
    s = C.c_void_p(wk.webkit_web_view_get_settings(v)); wk.webkit_settings_set_enable_write_console_messages_to_stdout(s, 1); wk.webkit_settings_set_enable_webgl(s, 1); gtk.gtk_container_add(w, v); gtk.gtk_window_set_default_size(w, 1200, 800); gtk.gtk_widget_show_all(w); wk.webkit_web_view_load_uri(v, U.encode())

    def spin(t):
        e = time.time() + t
        while time.time() < e:
            while gl.g_main_context_iteration(None, 0): pass
            time.sleep(.005)
    spin(6); b = f"(async()=>{{{JS}}})().then(r=>{{document.title='R'+JSON.stringify(r)}},e=>{{document.title='RERROR '+e}});0".encode(); wk.webkit_web_view_evaluate_javascript.argtypes = [C.c_void_p, C.c_char_p, C.c_ssize_t] + [C.c_void_p] * 5; wk.webkit_web_view_evaluate_javascript(v, b, len(b), None, None, None, None, None)
    for _ in range(80):
        spin(1); t = (wk.webkit_web_view_get_title(v) or b"").decode()
        if t.startswith("R") and not t.startswith("RC"): break
    said(t)


globals()[sys.argv[1]](); sys.exit(not (OUT and "ERROR" not in OUT[0] and OUT[0].count("true") >= 6 and re.search("M[yi] mode", OUT[0])))
