"""El taller entero, pantalla por pantalla: Simple y Avanzado, tres materiales, dos idiomas y seis tamaños. Cuenta símbolos y palabras, y busca lo que está mal puesto.
Uso: python test_todo.py [URL] [--tam 1366x768,390x844…] [--lang es,en] [--shots CARPETA] [--json SALIDA] [--contar] [--ventanas]      (no arranca servidor)
--ventanas: en vez de los pasos, las ventanas (galería, compras, partes, servos, Trazar, Armar, Comunidad…).
--contar: sólo cuenta (sirve también con el taller de antes). Con --shots deja UNA hoja por tamaño e idioma, no una captura por pantalla."""
import io
import json
import os
import re
import sys
import time

sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
from ui_cdp import Page  # noqa: E402

A = sys.argv[1:]
arg = lambda k, d=None: A[A.index(k) + 1] if k in A else d  # noqa: E731
URL = next((a for a in A if a.startswith("http")), "http://127.0.0.1:8360").rstrip("/")
SH, OUT, CONTAR = arg("--shots"), arg("--json"), "--contar" in A
TAM = [tuple(map(int, x.split("x"))) for x in arg("--tam", "1366x768,1920x1080,1024x768,768x1024,390x844,360x640,844x390").split(",")]
LANG = arg("--lang", "es,en").split(",")
good, bad, R = 0, [], {}

# lo mismo que contó la propuesta (build/pendientes/iconos/audita.py), con más símbolos
COUNT = r"""
const rx=/[\u{1F000}-\u{1FAFF}\u2600-\u27BF\u2B00-\u2BFF\u2300-\u23FF\u2139\u2190\u2191\u2193-\u21FF\u2295-\u2299\u25A0-\u25FF]\uFE0F?/gu;
const vis=(e)=>{if(e.checkVisibility&&!e.checkVisibility())return false;for(let x=e;x&&x!==document.body;x=x.parentElement){const c=getComputedStyle(x);if(c.display==='none'||c.visibility==='hidden'||+c.opacity<.05||x.hidden)return false}return true};
const inv=(r)=>r.width>1&&r.height>1&&r.bottom>0&&r.right>0&&r.top<innerHeight&&r.left<innerWidth;
const top=[...document.querySelectorAll('dialog[open]')].filter((d)=>d.getClientRects().length).pop(), root=top||document.body;
const w=document.createTreeWalker(root,NodeFilter.SHOW_TEXT), L=[];
while(w.nextNode()){const n=w.currentNode,t=n.textContent.trim();if(!t||!n.parentElement||/SCRIPT|STYLE|NOSCRIPT|TITLE|OPTION/.test(n.parentElement.tagName)||n.parentElement.closest('.vh,#s-boot'))continue;if(!vis(n.parentElement))continue;const Q=document.createRange();Q.selectNode(n);const r=Q.getBoundingClientRect();if(!r.width)continue;
 let on=inv(r);if(on){const x=Math.min(innerWidth-1,Math.max(0,r.left+r.width/2)),y=Math.min(innerHeight-1,Math.max(0,r.top+r.height/2)),e=document.elementFromPoint(x,y);on=!!e&&(e.contains(n.parentElement)||n.parentElement.contains(e)||getComputedStyle(n.parentElement).pointerEvents==='none')}
 L.push([on?1:0,t])}
const pseudo=[...root.querySelectorAll('*')].filter((e)=>vis(e)&&e.getClientRects().length).flatMap((e)=>['::before','::after'].map((k)=>getComputedStyle(e,k).content)).filter((t)=>t&&t!=='none'&&t!=='normal').join('').match(rx)||[];
const words=(a)=>a.reduce((s,x)=>s+(x[1].match(/[\p{L}\p{N}]+/gu)||[]).length,0), emo=(a)=>a.flatMap(x=>x[1].match(rx)||[]);
const V=L.filter(x=>x[0]);
"""
# lo que un diseñador vería mal: botones que se pisan o se salen, textos cortados, más de un amarillo, letra floja, blancos pequeños al dedo
LOOK = r"""
const rgb=(s)=>(s.match(/[\d.]+/g)||[]).map(Number), lum=(c)=>{const f=(v)=>{v/=255;return v<=.03928?v/12.92:((v+.055)/1.055)**2.4};return .2126*f(c[0])+.7152*f(c[1])+.0722*f(c[2])};
const back=(e)=>{const B=[];for(let x=e;x;x=x.parentElement){const s=getComputedStyle(x);if(s.backgroundImage!=='none')return null;const c=rgb(s.backgroundColor);if(c.length>2&&(c[3]??1)>0){B.push(c);if((c[3]??1)===1)break}}let b=[15,26,39];for(const c of B.reverse()){const a=c[3]??1;b=b.map((v,i)=>v*(1-a)+c[i]*a)}return b};
const o={cta:[],fuera:[],pisa:[],corta:[],flojo:[],chico:[],sin:[]}, name=(e)=>((e.id?'#'+e.id:'')+' '+(e.innerText||e.getAttribute('aria-label')||e.outerHTML)).trim().replace(/\s+/g,' ').slice(0,46), touch=matchMedia('(pointer:coarse)').matches;
const hit=(e)=>{const r=e.getBoundingClientRect(),x=r.left+r.width/2,y=r.top+r.height/2;if(x<0||y<0||x>=innerWidth||y>=innerHeight)return null;return document.elementFromPoint(x,y)};
if(document.documentElement.scrollWidth>innerWidth+1)o.fuera.push('la página: '+document.documentElement.scrollWidth);
const B=[...root.querySelectorAll('button,a[href],input:not([type=hidden]),select,summary,textarea,[role=button]')].filter((e)=>vis(e)&&inv(e.getBoundingClientRect()));
const scroller=(e)=>{for(let x=e.parentElement;x&&x!==document.body;x=x.parentElement){const s=getComputedStyle(x);if(/auto|scroll/.test(s.overflowX+s.overflowY)&&(x.scrollWidth>x.clientWidth+1||x.scrollHeight>x.clientHeight+1))return x}return null};
const on=[];
for(const e of B){const r=e.getBoundingClientRect(),sc=scroller(e),h=hit(e);
 if(!e.textContent.trim()&&!e.getAttribute('aria-label')&&!e.getAttribute('title')&&!e.labels?.length&&!/INPUT|SELECT|TEXTAREA/.test(e.nodeName))o.sin.push(name(e));
 if(!sc&&(r.left<-1||r.right>innerWidth+1||r.top<-1||r.bottom>innerHeight+1))o.fuera.push(name(e));
 const mine=h&&(e===h||e.contains(h)||h.contains(e)||h.closest('label')?.contains(e));
 if(!mine&&!sc&&h&&!h.closest('canvas')&&!e.closest(':disabled'))o.pisa.push(name(e)+' ← '+name(h));
 if(!mine)continue; on.push(e);
 if(e.nodeName==='BUTTON'&&!e.matches('.u-lab')&&e.scrollWidth>e.clientWidth+2)o.corta.push(name(e));
 if(e.nodeName==='BUTTON'&&getComputedStyle(e).backgroundColor==='rgb(255, 210, 31)')o.cta.push(name(e));
 if(touch&&!e.matches('.u-lab,#gal-q,input[type=checkbox],input[type=range],a:not(.u-b)')&&!e.closest('p')&&Math.min(r.width,r.height)<39.5&&r.top>=0&&r.bottom<=innerHeight)o.chico.push(name(e)+` ${Math.round(r.width)}×${Math.round(r.height)}`)}
for(const e of root.querySelectorAll('*')){if(e.closest('svg,canvas,:disabled,[aria-disabled=true]')||!vis(e))continue;const own=[...e.childNodes].filter((n)=>n.nodeType===3).map((n)=>n.textContent).join('').trim();if(!own)continue;const r=e.getBoundingClientRect(),s=getComputedStyle(e);if(!inv(r))continue;const h=hit(e);if(!h||!(e===h||e.contains(h)||h.contains(e)))continue;
 const an=e.matches('.u-lab')?(()=>{const q=document.createRange();q.selectNodeContents(e);return Math.floor(q.getBoundingClientRect().width)})():e.scrollWidth;
 if(/hidden|clip/.test(s.overflowX)&&an>e.clientWidth+1&&e.clientWidth>4&&!/INPUT|TEXTAREA/.test(e.nodeName))o.corta.push(name(e));
 const b=back(e);if(!b)continue;const c=rgb(s.color),a=c[3]??1,f=c.slice(0,3).map((v,i)=>v*a+b[i]*(1-a)),x=[lum(f),lum(b)].sort((p,q)=>q-p),k=(x[0]+.05)/(x[1]+.05),big=parseFloat(s.fontSize)>=24||parseFloat(s.fontSize)>=18.6&&+s.fontWeight>=700;if(k<(big?3:4.5))o.flojo.push(own.slice(0,30)+' '+k.toFixed(1))}
o.roto=V.map((x)=>x[1]).filter((t)=>/undefined|NaN|\[object|\bnull\b/.test(t));
"""
DAT = "return {emo:[...emo(V),...pseudo],emoT:[...emo(L),...pseudo],pal:words(V),palT:words(L),con:[...root.querySelectorAll('button,a[href],input,select,summary,textarea')].filter((e)=>vis(e)&&inv(e.getBoundingClientRect())).length,"
QUE = {"cta": "más de un amarillo", "fuera": "se sale de la pantalla", "pisa": "tapado", "corta": "texto cortado", "flojo": "contraste bajo", "chico": "pequeño al dedo", "sin": "botón sin nombre", "roto": "texto roto"}
MAT = (("impresora", "print3d"), ("foam", "foamboard"), ("balsa", "balsa"))
FIN = "dialog[open]:not(#partes)"


def ver(p, tag, F, r0=None):
    global good
    if isinstance(r0, dict) and r0.get("error"):
        bad.append((tag, "no abre", r0["error"])); print("  MAL", tag, "no abre", r0["error"][:200], flush=True)
    if " ventana " not in tag:
        p.js("document.querySelectorAll('dialog[open]:not(#partes)').forEach((d) => d.close()); document.querySelector('#cm-ask')?.remove()")
    r = p.js(COUNT + ("" if CONTAR else LOOK) + DAT + ("}" if CONTAR else "o}"))
    R[tag] = r
    if SH:
        F.append((tag.split(" ", 2)[-1], p.shot(os.path.join(SH, "_x.png")) and open(os.path.join(SH, "_x.png"), "rb").read()))
    if CONTAR:
        return
    M = [] if not r["emo"] else [("símbolos", r["emo"])]
    for k, v in r["o"].items():
        if len(v) > (k == "cta") and not (k == "pisa" and " ventana " in tag):
            M.append((QUE[k], sorted(set(v))[:7]))
    good += 1
    for k, v in M:
        bad.append((tag, k, v))
        print("  MAL", tag, "·", k, v, flush=True)


def hoja(F, fn, w, h):
    from PIL import Image, ImageDraw
    col = 3 if w > h else 7
    s = min(1, 620 / w if w > h else 270 / w)
    W, H = int(w * s), int(h * s)
    im = Image.new("RGB", (col * (W + 10), -(-len(F) // col) * (H + 26)), (18, 90, 214))
    d = ImageDraw.Draw(im)
    for i, (t, b) in enumerate(F):
        x, y = i % col * (W + 10), i // col * (H + 26)
        d.text((x + 4, y + 6), t, fill="white")
        im.paste(Image.open(io.BytesIO(b)).convert("RGB").resize((W, H), Image.LANCZOS), (x, y + 22))
    im.save(fn, quality=86)


def ventanas(w, h, lang):
    """las ventanas, una a una: se abren, se miran y se cierran"""
    F, q, tel = [], f"{w}x{h} {lang} ", min(w, h) < 500
    p = Page(f"{URL}/workshop#new=trainer", w, h, mobile=tel, lang=lang, ui="full")
    J = lambda s: p.js(s, raise_=False)  # noqa: E731
    cierra = lambda: (J("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); document.querySelectorAll('.menu.open').forEach((m) => m.classList.remove('open')); document.querySelector('#cm-ask')?.remove()"), time.sleep(.25))  # noqa: E731
    try:
        p.wait("document.documentElement.classList.contains('s-ready') && window.shop && window.shared && window.community", 60)
        J("localStorage.setItem('mech3d.plane.tip_seen', '1'); localStorage.setItem('mech3d.plane.assist.seen', '1')"); p.settle(900); cierra()
        J("window.plane.stepId('wing')"); p.settle(500)
        L = [("menu", "document.querySelector('#bar .mbtn').click()", 500), ("galeria", "window.plane.gallery.open({})", 2500), ("comprar", "window.shop.open()", 500), ("donar", "window.community.donate()", 500),
             ("sugerencias", "window.community.open()", 500), ("al-computador", "window.community.pc()", 700), ("perfiles", "document.querySelector('.afbtn').click()", 1200), ("fuerza", "window.fuerza.open()", 5000)]
        for k in ("layout", "form", "fuselage", "tail", "engines", "gear", "canopy", "paint"):
            L.append(("parte-" + k, f"window.plane.parts.open('{k}')", 1500))
        L.append(("vista", "document.querySelector('#v-tel').click()", 500) if tel else ("leyenda", "document.querySelector('#v-legend').click()", 500))
        for n, s, ms in L:
            r = J(s); p.settle(ms); ver(p, q + "ventana " + n, F, r); cierra(); J("window.plane.parts.close()")
        J("window.plane.contextMenu && window.plane.contextMenu(innerWidth / 2, innerHeight * .4)"); p.settle(500); ver(p, q + "ventana menu-de-pieza", F); J("window.plane.menuClose && window.plane.menuClose()"); cierra()
        J("document.querySelector('#rail [data-rail=servos]').click()"); p.settle(2500); ver(p, q + "ventana servos", F); J("document.querySelector('#radio-open').click()"); p.settle(800); cierra()
        for k in ("all", "mine"):
            J(f"await window.shared.open('{k}')"); p.settle(1500); ver(p, q + "ventana comunidad-" + k, F)
        J("await window.shared.close()"); p.settle(600)
        J("window.plane.method('foamboard')"); p.settle(2500); p.wait("!document.querySelector('#toasts > *')", 15); cierra()
        for n, b, c in (("trazar", "#trace-open", ".tr"), ("armar", "#fold-open", ".fold")):
            J(f"document.querySelector('{b}').click()"); p.settle(2500); ver(p, q + "ventana " + n, F)
            J("const h = document.querySelector('.howbox [data-how=trace],.howbox .u-op,.howbox button:not([aria-label])'); if (h) h.click()"); p.settle(3500)
            ver(p, q + "ventana " + n + " 2", F); p.key("Escape"); p.settle(500); p.key("Escape"); p.settle(700); cierra()
        p.pump()
        E = [e for e in p.errors if "favicon" not in e]
        if E or p.failed:
            bad.append((q, "consola", E[:3])); print("  MAL", q, "ventanas consola", E[:3], p.failed[:3], flush=True)
    finally:
        p.close()
    if SH:
        hoja(F, os.path.join(SH, f"ventanas_{w}x{h}_{lang}.jpg"), w, h)
        os.remove(os.path.join(SH, "_x.png"))


def tanda(w, h, lang):
    F, q = [], f"{w}x{h} {lang} "
    p = Page(f"{URL}/workshop#new=trainer", w, h, mobile=min(w, h) < 800 and w != 1366 and w != 1024, lang=lang, ui="simple")
    C = lambda s: p.js(f"const e = document.querySelector({json.dumps(s)}); if (e) e.click(); return !!e")  # noqa: E731
    listo = lambda t=70: p.wait("!document.querySelector('#busy:not([hidden])') && ![...document.querySelectorAll('#simple .spin,#step-body .spin')].some((e) => e.checkVisibility()) && !document.querySelector('#toasts > *')", t)  # noqa: E731
    fuera = lambda: p.js("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); const a = document.querySelector('#cm-ask'); if (a) a.remove()")  # noqa: E731
    try:
        p.wait("document.documentElement.classList.contains('s-ready')", 60)
        p.js("localStorage.setItem('mech3d.plane.tip_seen', '1'); localStorage.setItem('mech3d.plane.assist.seen', '1')")
        p.settle(900)
        fuera()
        p.js("document.documentElement.classList.remove('s-flow')")
        for m, b in MAT:
            C('.s-tabs [data-v="1"]'); time.sleep(.3)
            C(f'.s-how [data-s="{b}"]') or C(f'#simple [data-s="{b}"]'); p.settle(1100); fuera(); listo()
            for s in (1, 2, 3):
                C(f'.s-tabs [data-v="{s}"]'); p.settle(450); listo(40); ver(p, q + f"simple {m} {s}", F)
        C('.s-tabs [data-v="1"]'); C('#simple [data-s="print3d"]'); p.settle(900)
        C('#ui-sw [data-ui="full"]'); p.settle(1000); fuera()
        for m, b in MAT:
            p.js(f"window.plane.method('{b}')" if b != "balsa" else "window.plane.balsa.pick(() => {})", raise_=False); p.settle(1400); fuera(); listo()
            for i in range(p.js("return document.querySelectorAll('#steps [data-step]').length")):
                C(f'#steps [data-step="{i}"]'); p.settle(400); listo(40); ver(p, q + f"avanzado {m} {i + 1}", F)
        p.js("window.plane.method('print3d')"); p.settle(900)
        for k in ("partes", "piezas", "equilibrio", "datos") if not CONTAR else ():
            if p.js(f"const v = document.querySelector('#rail [data-rail={k}]'), e = v && v.offsetWidth ? v : [...document.querySelectorAll('#inspect-tabs button')].find((b) => b.textContent.trim().toLowerCase() === '{k}'); if (e) e.click(); return !!e"):
                p.settle(700); ver(p, q + f"avanzado {k}", F)
        p.pump()
        E = [e for e in p.errors if "favicon" not in e]
        if E or p.failed:
            bad.append((q, "consola", E[:3])); print("  MAL", q, "consola", E[:3], p.failed[:3], flush=True)
    finally:
        p.close()
    if SH:
        hoja(F, os.path.join(SH, f"{w}x{h}_{lang}.jpg"), w, h)
        os.remove(os.path.join(SH, "_x.png"))


if __name__ == "__main__":
    if SH:
        os.makedirs(SH, exist_ok=True)
    for w, h in TAM:
        for lang in LANG:
            t0 = time.time()
            if "--ventanas" in A:
                ventanas(w, h, lang); print(f"   {time.time() - t0:.0f} s", flush=True)
                continue
            tanda(w, h, lang)
            for u in ("simple", "avanzado"):
                X = [v for k, v in R.items() if k.startswith(f"{w}x{h} {lang} {u}")]
                print(f"{w}x{h} {lang} {u}: símbolos {sum(len(x['emo']) for x in X) / len(X):.1f} · palabras a la vista {sum(x['pal'] for x in X) / len(X):.0f} (con lo de abajo {sum(x['palT'] for x in X) / len(X):.0f}) · controles {sum(x['con'] for x in X) / len(X):.0f}", flush=True)
            print(f"   {time.time() - t0:.0f} s", flush=True)
    if OUT:
        json.dump(R, open(OUT, "w"), ensure_ascii=False)
    print(f"{len(R)} pantallas, {len(bad)} avisos")
    sys.exit(bool(bad))
