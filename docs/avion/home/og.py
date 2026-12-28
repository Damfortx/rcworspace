"""og.jpg y og-es.jpg (1200×630) con el 3D del inicio. Uso: nice -n 15 python3 og.py"""
import io, os
from shot import open_, READY, WEB
import serve, tempfile
U, CAP = serve.start(), tempfile.mkdtemp()
from PIL import Image
for q, f, t in [('', 'og', 'Free files for 3D printer, foam board or balsa'), ('es', 'og-es', 'Archivos gratis: impresora 3D, foamboard o balsa')]:
    p = open_(U + q, 1200, 630)
    try:
        p.wait(READY, 30)
        p.js("""const s=document.createElement('style');s.textContent=`#top,#pick,#rack,main>:not(#hero),footer{display:none!important}#hero{height:630px!important;min-height:0!important;padding:0!important;grid-template:1fr/50% 1fr!important}#say{grid-area:1/1!important;align-self:center;padding-left:54px!important;z-index:2}h1{font-size:98px!important}#sub{font-size:29px!important;max-width:14em!important;margin-top:18px!important}#sub b{display:block;margin-top:26px;font:900 32px/1 var(--d);color:var(--cta)}#stage{grid-area:1/1/2/3!important;margin:0 -10px 0 470px}`;document.head.append(s);
          document.querySelector('#sub').innerHTML=TEXTO+'<b>rcplaneworkshop.com</b>';hold=1;rig.S.az=-118;rig.S.el=27;dirty=1;dispatchEvent(new Event('resize'));await new Promise(r=>setTimeout(r,700));return 1""".replace("TEXTO", repr(t)))
        p.shot(CAP + f'/{f}.png'); im = Image.open(CAP + f'/{f}.png').convert('RGB'); im.save(WEB + f'/{f}.jpg', quality=84, optimize=True); print(f, im.size, os.path.getsize(WEB + f'/{f}.jpg'))
    finally: p.close()
