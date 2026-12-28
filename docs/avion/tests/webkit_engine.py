"""El motor del navegador (engine.js) en WebKit, el de Safari y el iPad, con la biblioteca libwebkit2gtk del sistema y sin abrir ventana.
Uso: python3 docs/avion/tests/webkit_engine.py http://127.0.0.1:8172/workshop      (con el Python del sistema)"""
import ctypes as C, json, os, sys, time
D=os.path.join(os.path.dirname(os.path.abspath(__file__)),"designs")
gtk=C.CDLL("libgtk-3.so.0"); wk=C.CDLL("libwebkit2gtk-4.1.so.0"); gl=C.CDLL("libglib-2.0.so.0")
for f in (gtk.gtk_offscreen_window_new,wk.webkit_web_context_new_ephemeral,wk.webkit_web_view_new_with_context,wk.webkit_web_view_get_settings): f.restype=C.c_void_p
wk.webkit_web_view_get_title.restype=C.c_char_p
gtk.gtk_init(None,None)
w=C.c_void_p(gtk.gtk_offscreen_window_new()); ctx=C.c_void_p(wk.webkit_web_context_new_ephemeral()); v=C.c_void_p(wk.webkit_web_view_new_with_context(ctx))
s=C.c_void_p(wk.webkit_web_view_get_settings(v)); wk.webkit_settings_set_enable_write_console_messages_to_stdout(s,1)
gtk.gtk_container_add(w,v); gtk.gtk_window_set_default_size(w,1200,800); gtk.gtk_widget_show_all(w)
wk.webkit_web_view_load_uri(v,(sys.argv[1]+"?engine=local").encode())
def spin(t):
    e=time.time()+t
    while time.time()<e:
        while gl.g_main_context_iteration(None,0): pass
        time.sleep(.01)
def title(): return (wk.webkit_web_view_get_title(v) or b"").decode()
spin(12); print("titulo",title())
cases={k:dict(json.load(open(f"{D}/{k}.json"))["designs"]["def"],build={"method":"foamboard"},name=k) for k in ("trainer","biplane","jet_edf")}
js="""(async()=>{const out=[navigator.userAgent.slice(-40)];const C=%s;for(const [k,u] of [['trainer','foam'],['biplane','foam/fold'],['jet_edf','foam/trace'],['trainer','foam/guide?page=A4'],['trainer','foam/dxf']]){const t=performance.now();try{const r=await fetch('/api/plane/'+u,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(C[k])});const x=await r.arrayBuffer();out.push([u,r.status,x.byteLength,Math.round(performance.now()-t)])}catch(e){out.push(String(e).slice(-200))}}document.title='R'+JSON.stringify([out,planeEngine.state()])})()"""%json.dumps(cases)
b=js.encode(); wk.webkit_web_view_evaluate_javascript.argtypes=[C.c_void_p,C.c_char_p,C.c_ssize_t]+[C.c_void_p]*5
wk.webkit_web_view_evaluate_javascript(v,b,len(b),None,None,None,None,None)
for _ in range(80):
    spin(1)
    if title().startswith("R["): break
r=title(); print(r); sys.exit(0 if r.startswith("R[") and all(isinstance(x,list) and x[1]==200 for x in json.loads(r[1:])[0][1:]) else 1)
