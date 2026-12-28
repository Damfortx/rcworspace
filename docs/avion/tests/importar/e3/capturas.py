"""Las capturas de ../../capturas: el modelo y lo que sale, juntos.  IMP_URL=…/workshop?engine=server IMP_MUESTRAS=… python3 capturas.py CARPETA   (muestras: muestras.mjs y, en trainer/, piezas.mjs)"""
import glob, os, sys, time
OUT = os.path.abspath(sys.argv[1]); os.environ["IMP_CAPTURAS"] = TMP = OUT + "/tmp"; os.makedirs(TMP, exist_ok=True)
from base import *
from PIL import Image
B = "(()=>{const s=window.planeImport.state();return s.scr==='B'&&(s.res&&s.res.like||s.bad)&&document.querySelector('#imp-b').children.length&&document.querySelector('#imp-busy').hidden})()"


def strip(name, L, crop=None):
    I = [Image.open(f"{TMP}/{f}.png").convert("RGB") for f in L]; I = [i.crop(crop) if crop else i for i in I]; O = Image.new("RGB", (sum(i.width for i in I) + 12 * (len(I) - 1), I[0].height), "white"); x = 0
    for i in I: O.paste(i, (x, 0)); x += i.width + 12
    O.save(f"{OUT}/{name}.png", optimize=True)


def walk(tag, w, h, f, lang):
    p = page(w, h, lang=lang); p.js("window.planeImport.open();return 1"); p.wait("document.querySelector('#imp-file')", 20); time.sleep(.6); shot(p, tag + "0"); load(p, [f]); p.js("document.activeElement.blur();return 1"); time.sleep(.6); shot(p, tag + "A"); click(p, "#imp [data-a=like]"); p.wait(B, 60); time.sleep(.5); shot(p, tag + "B")
    for v in ("model", "plane"): click(p, f"#imp [data-a=what][data-v={v}]"); shot(p, tag + v)
    click(p, "#imp [data-a=what][data-v=both]"); click(p, "#imp [data-a=use]"); p.wait("window.planeImport.guide()", 20); time.sleep(1); p.js("document.querySelectorAll('#toasts .toast').forEach(e=>e.remove());return 1"); shot(p, tag + "T"); print(tag, p.js("return window.plane.design().name")); p.js("window.plane.undo();return 1"); time.sleep(.8)
    load(p, [f]); click(p, "#imp [data-a=guide]"); p.wait("window.planeImport.guide()&&window.planeImport.guide().lines", 20); time.sleep(1); p.js("document.querySelectorAll('#toasts .toast').forEach(e=>e.remove());return 1"); shot(p, tag + "G"); kill(p)


walk("pc", 1280, 800, "caza_mm.stl", "es"); walk("mo", 390, 844, "biplano.obj", "en")
strip("pc_1_elegir_y_colocar", ["pc0", "pcA"]); strip("pc_2_modelo_y_avion", ["pcmodel", "pcplane"], (80, 30, 860, 770)); strip("pc_3_se_parece_y_en_el_taller", ["pcB", "pcT"]); strip("pc_4_de_guia_sobre_otro_avion", ["pcG"])
strip("movil_1_recorrido", ["mo0", "moA", "moB", "moT"]); strip("movil_2_modelo_avion_y_guia", ["momodel", "moplane", "moG"])
p = page(390, 844, lang="es"); T = lambda k: sorted(glob.glob(f"{M}/trainer/{k}_*.stl"))
for n, f in (("x1", T("sitio")[:10]), ("x2", T("cama")), ("x3", ["pieza.step"]), ("x4", T("sitio"))): load(p, f); time.sleep(.4); shot(p, n)
kill(p); strip("movil_3_en_piezas_y_cuando_sale_mal", ["x4", "x1", "x2", "x3"])
import shutil; shutil.rmtree(TMP)
