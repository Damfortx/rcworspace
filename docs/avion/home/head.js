/* antes de pintar: enlaces viejos, idioma guardado y si ya tienes aviones */
(function(l,h){var s=l.search,p='mech3d.plane.',g=function(k){try{return localStorage.getItem(p+k)}catch(e){return null}},to=/^#(p|a)=/.test(h)?'/workshop':h==='#community'?'/community':h==='#mine'?'/my-planes':'';if(to)return l.replace(to+s+(to==='/workshop'?h:''));if(/[?&]lang=en/.test(s))try{localStorage.setItem(p+'lang','en')}catch(e){}
if(document.documentElement.lang==='en'&&g('lang')==='es'&&!/[?&]lang=en/.test(s)&&l.pathname==='/')return l.replace('/es'+s+h);
if(document.documentElement.lang==='es')try{localStorage.setItem(p+'lang','es')}catch(e){}
var c=document.documentElement.classList,v=g('saved');if(v&&v!=='{}'||g('before_link')||g('current')&&(+g('simple.stage')>1||/full/.test(g('ui'))))c.add('back')})(location,location.hash)
