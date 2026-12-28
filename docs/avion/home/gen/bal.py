import sys,json,time
sys.dont_write_bytecode=True
import os as _os; sys.path.insert(0, _os.path.abspath(_os.path.join(_os.path.dirname(__file__), '../../../..')))
D='/tmp/rcworkshop-scratch/inicio/hangar/tmp/'
from mech3d import balsa
d=json.load(open(D+'trainer_design.json')); d.setdefault('build',{})['method']='balsa'
t=time.time(); r=balsa.plans_json(d); 
if isinstance(r,(str,bytes)): r=json.loads(r)
elif isinstance(r,tuple): r=json.loads(r[0]) if isinstance(r[0],(str,bytes)) else r[0]
print(time.time()-t, list(r)[:30])
m=r.get('model3d'); print(len(m), sum(len(x['mesh']['i']) for x in m)//3, sorted(set(x['group'] for x in m)), r['summary'])
json.dump(r,open(D+'balsa_trainer.json','w'))
