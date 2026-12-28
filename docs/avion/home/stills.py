"""Tres imágenes fijas (i/print, i/balsa, i/front .webp) sacadas del mismo visor 3D del inicio. Uso: nice -n 15 python3 stills.py"""
import base64, io, os
from shot import open_, READY, WEB, HERE
import serve
from PIL import Image
p = open_(serve.start(), 1366, 768)
try:
    p.wait(READY, 30)
    for n, m, w, h, js in [('print', 'trainer', 1000, 760, "s.k=.5;s.az=-128;s.el=36;s.grid=0;a=[[-128,36]];k=.3;u=.9;dx=26;dy=-26"), ('balsa', 'balsa', 900, 560, "s.az=-52;s.el=40;s.grid=0;a=[[-52,40]];k=0;u=.93;dx=0;dy=-24"), ('front', 'biplane', 1000, 560, "s.az=205;s.el=12;s.grid=0;a=[[205,12]];k=0;u=.92;dx=0;dy=-30")]:
        b = p.js(f"""const c=document.createElement('canvas');c.style.cssText='position:fixed;left:0;top:0;width:{w}px;height:{h}px;z-index:99';document.body.append(c);const r=Rig(c);const s=r.S,q=by['{m}']||by.trainer;let a,k,u,dx,dy;{js};
          s.paint={{c:q.c,s:q.s,f:'#1c3459'}};const m=await load('{m}');c.width={w};c.height={h};const px=r.fit(m,{w},{h},a,k,u);r.draw(m,[{w}/2+dx,{h}/2+dy],px);const d=c.toDataURL('image/png');c.remove();return d""")
        im = Image.open(io.BytesIO(base64.b64decode(b.split(',')[1]))).convert('RGBA'); im.save(f'{WEB}/i/{n}.webp', quality=82, method=6); print(n, im.size, im.getbbox(), os.path.getsize(f'{WEB}/i/{n}.webp'))
finally: p.close()
