"""Alguien tocándolo todo sin orden: mover la batería y los servos, «Equilibrio», «Probarla», deshacer, rehacer, tamaño, largo, material, recargar. Tras cada paso, la balanza, «Equilibrio» y la frase no se contradicen, la batería cabe y nada se encima; al final, deshacer todo devuelve el avión.
    … test_azar_ui.py http://127.0.0.1:PUERTO/workshop semilla pasos tipo,tipo…      (unos 2 s por paso)"""
import json, os, random, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
from ui_cdp import Page
U = sys.argv[1]
LISTO="window.plane.equipo && window.plane.equipo.state().estado"
class P(Page):
    def st(self): return self.js("return window.plane.equipo.state()")
    def lab(self): return self.js("return window.plane.design().balanceLab || null")
    def cierra(self): self.js("document.querySelectorAll('dialog[open]').forEach((x) => x.close())"); time.sleep(.25)
    def fab(self,m):
        self.js(f"document.querySelector('#fab-sel [data-fab={m}]').click()"); time.sleep(.6); self.settle(500); self.wait(LISTO+f" && window.plane.method()==='{m}'",60); time.sleep(.6); self.cierra()
    def tipo(self,t,span=0,m=''):
        self.js(f"await window.plane.chooseType({json.dumps(t)}{',' + str(span) if span else ''})"); self.settle(900); self.wait(LISTO,60); time.sleep(.5); self.cierra()
        if m: self.fab(m)
    def labtxt(self): return self.js("const q=document.querySelector('#balance-lab'); return q? [q.querySelector('.lab-read strong')?.textContent, q.querySelector('.lab-read .ok,.lab-read .wy')?.textContent, q.querySelector('.lab-target')?.textContent, q.querySelector('[name=x][data-row=battery]')?.value]:null")
def abre(w=1440,h=860,ui='simple',movil=False,lang='es',u=U):
    p=P(u,w,h,ui=ui,mobile=movil,lang=lang); p.wait(LISTO,40); p.js("await window.plane.chooseType('trainer')"); p.settle(900)
    for _ in range(4): p.cierra()
    p.goto(u); p.wait(LISTO,40); time.sleep(.8); p.cierra(); return p


sem = int(sys.argv[2]); N = int(sys.argv[3]); tipos = sys.argv[4].split(',')
rnd=random.Random(sem); bad=0; n=0
p=abre(ui='full',movil=False)
INV="""const P=window.plane,E=P.equipo,s=E.state(),B=P.balance(),d=P.design(); if(!B||B.wait||!s.estado) return {wait:1};
 const len=(B.E.batt.len||70);
 return {k:P.method(),t:(d.assist||{}).type,x:s.x,best:s.best,sx:s.sx,s0:s.s0,cg:s.cg,min:B.cgMin,max:B.cgMax,lvl:s.lvl,est:s.estado,lead:s.lead,T:s.tramos,len,lab:d.balanceLab||null,say:B.say.text,saylvl:B.say.lvl,alt:s.alt&&s.alt.mAh,span:d.wing.span,cabe:B.cabe,sv:B.sv,xB:B.xBest,M:B.M}"""
def espera(): 
    p.settle(350); p.wait(LISTO,60); time.sleep(.45)
def mira(op):
    global bad,n
    q=p.js(INV)
    if q.get('wait'): p.wait(LISTO,60); time.sleep(.5); q=p.js(INV)
    lab=p.labtxt(); e=[]
    if lab and lab[0]:
        cg=float(lab[0].split()[0])
        if abs(cg-q['cg'])>.16: e.append(f'Equilibrio CG {cg} y balanza {q["cg"]:.2f}')
        if abs(float(lab[3])-q['x'])>.11: e.append(f'Equilibrio bat {lab[3]} y balanza {q["x"]:.2f}')
        dentro='En rango' in (lab[1] or '')
        if dentro!=(q['lvl']=='ok') and min(abs(cg-q['min']),abs(cg-q['max']))>.2: e.append(f'{lab[1]} / {q["est"]}')
    if not any(a-.11<=q['x']<=b+.11 for a,b in q['T']): e.append(f'batería {q["x"]} fuera de {q["T"]}')
    if q.get('sv') and q['cabe'] and q['sx'] is not None:
        a,b=q['sx']-q['sv']['a'],q['sx']+q['sv']['b']
        if a<q['x']+q['len']/2-.7 and b>q['x']-q['len']/2+.7: e.append(f'servos {a:.0f}-{b:.0f} encima de batería {q["x"]:.0f}±{q["len"]/2}')
    if q['est'][0]=='ok' and not (q['min']-.06<=q['cg']<=q['max']+.06): e.append('dice ok fuera de zona')
    if q['est'][0]=='ok' and q['saylvl']!='ok' : e.append(f'balanza ok y la frase: {q["say"][:80]}')
    if not q['lab'] and abs(q['x']-q['xB'])>.6: e.append(f'sin nada guardado está en {q["x"]} y va en {q["xB"]}')
    n+=1
    if e: bad+=1; print('MAL',op,q['t'],q['k'],q['span'],e,q['lab'],flush=True)
    return q
try:
    for t in tipos:
        p.tipo(t); p.click("#inspect-tabs [data-ins=equilibrio]"); time.sleep(.4); mira('inicio'); D0=p.js("return JSON.stringify(window.plane.design())"); H=0
        hay=p.js("return [...document.querySelectorAll('#fab-sel [data-fab]')].map(b=>b.dataset.fab)")
        for i in range(N):
            q=p.st(); op=rnd.choice(['bat','bat','lab','sv','alt','undo','redo','span','mat','chord','volver','recarga' if rnd.random()<.3 else 'bat','peso' if rnd.random()<.3 else 'lab'])
            if op=='bat': p.js(f"window.plane.equipo.mueve({rnd.uniform(q['tramos'][0][0]-20,q['tramos'][-1][1]+20):.1f},true)")
            elif op=='sv' and q['TS']: p.js(f"window.plane.equipo.mueve({rnd.uniform(q['TS'][0][0],q['TS'][-1][1]):.1f},true,'sv')")
            elif op=='lab': p.js(f"const r=document.querySelector('#lab-bx'); if(r){{r.value=(+r.min+(+r.max-r.min)*{rnd.random():.3f}).toFixed(1); r.dispatchEvent(new Event('input',{{bubbles:true}})); r.dispatchEvent(new Event('change',{{bubbles:true}}));}}")
            elif op=='alt': p.js("const E=window.plane.equipo; if(!E.state().open) document.querySelector('#equipo .eq-h').click(); const b=document.querySelector('#equipo [data-alt]'); if(b) b.click()")
            elif op=='volver': p.js("const b=document.querySelector('#equipo .eq-ok'); if(b&&!b.hidden) b.click()")
            elif op=='undo':
                if H is None or p.js("return JSON.stringify(window.plane.design())") != D0: p.js("window.plane.undo()")      # (más atrás está el avión anterior)
            elif op=='redo': p.js("window.plane.redo()")
            elif op=='span': p.js(f"window.plane.set('wing.span',{rnd.choice([900,1000,1100,1250,1400])})")
            elif op=='chord': p.js(f"window.plane.set('fuselage.length',Math.round(+window.plane.design().fuselage.length*{rnd.uniform(.95,1.06):.3f}))") if t not in('fw_zagi','fw_glider') else None
            elif op=='mat': p.js(f"document.querySelector('#fab-sel [data-fab={rnd.choice(['print3d','foamboard'])}]').click()"); time.sleep(.5); p.settle(400)
            elif op=='recarga': p.goto(U); p.wait(LISTO,60); time.sleep(1.2); p.cierra(); p.click("#inspect-tabs [data-ins=equilibrio]"); H=None
            elif op=='peso': p.js("const r=document.querySelector('#balance-lab [data-row=motor][name=g]'); if(r){r.value=+r.value+20; r.dispatchEvent(new Event('input',{bubbles:true})); r.dispatchEvent(new Event('change',{bubbles:true}));}")
            espera(); mira(op)
        if H==0:
            for k in range(N * 3 + 8):
                if p.js("return JSON.stringify(window.plane.design())") == D0: break
                p.js("window.plane.undo()"); time.sleep(.25); p.settle(100)
            else: bad += 1; print('MAL deshaciendo todo no se vuelve al avión de partida:', t, flush=True)
            espera(); mira('deshacer todo')
        print(t,'hecho',n,'miradas',bad,'mal',flush=True)
    print('errores',p.errors[:4],[f for f in p.failed if '499' not in f][:4])
finally: p.close()
print(n, 'miradas,', bad, 'fallos'); sys.exit(bool(bad))
