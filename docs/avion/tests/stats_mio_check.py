import json,urllib.request,time
U='http://127.0.0.1:8231'; K='Bearer prueba-local-prueba-local-prueba'; UA='Mozilla/5.0 (X11; Linux x86_64) Firefox/140.0'
def q(p,ip,body=None,key=None,ua=UA):
    h={'X-Real-IP':ip,'User-Agent':ua,'Content-Type':'application/json'}; 
    if key: h['Authorization']=key
    r=urllib.request.Request(U+p,headers=h,data=None if body is None else json.dumps(body).encode(),method='GET' if body is None else 'POST')
    try: x=urllib.request.urlopen(r); b=x.read(); return x.status,(json.loads(b) if b else None)
    except urllib.error.HTTPError as e: return e.code,None
seen=lambda ip,ua=UA: q('/api/plane/seen',ip,{'e':'open','lang':'es','dev':'pc'},ua=ua)[0]
num=lambda ip='9.9.9.9':(lambda j:(j['days'][-1]['p'].get('open',0),j['days'][-1]['n'].get('open',0),j['mine']))(q('/api/plane/stats?days=1',ip,key=K)[1])
for ip in ('200.1.1.1','200.1.1.1','190.2.2.2'): assert seen(ip)==204
print('antes',num('200.1.1.1')); print('sin clave',q('/api/plane/stats/mine','200.1.1.1',{'on':True})[0]); print('activar',q('/api/plane/stats/mine','200.1.1.1',{'on':True},K)); print('después',num('200.1.1.1'),'otro',num())
seen('200.1.1.1'); seen('200.1.1.1','Otro/1.0 movil'); print('entro 2 veces más',num()); seen('190.3.3.3'); print('entra otra persona',num()); print('desactivar',q('/api/plane/stats/mine','200.1.1.1',{'on':False},K)); seen('200.1.1.1'); print('cuenta otra vez',num('200.1.1.1'))
