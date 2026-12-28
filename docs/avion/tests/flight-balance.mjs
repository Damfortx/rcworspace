// node --experimental-default-type=module docs/avion/tests/flight-balance.mjs
import assert from 'node:assert/strict';
import {loadingModel,solve} from '../../../app/static/plane/balanceLab.js';
import {fromTemplate} from '../../../app/static/plane/geom.js';
const close=(x,y)=>assert.ok(Math.abs(x-y)<1e-7, x+' ≠ '+y);
for(const id of ['trainer','glider','fw09','sport']){
  const d=fromTemplate(id);
  const m=loadingModel(d,[]);
  const b=m.rows.find(r=>r.id==='battery');
  const a=solve(m);
  b.x+=90;
  const t=solve(m);
  close(t.cg-a.cg,90*b.g/t.mass);
  if(t.tail!==null){
    close(t.lift+t.tail,t.weight);
    close(t.lift*(t.cg-t.cp)+t.tail*(t.cg-t.tailX),0);
  }
  m.trim=false;
  const manual=solve(m);
  m.speed*=2;
  close(solve(m).lift,4*manual.lift);
  m.speed=0;
  assert.equal(solve(m).cp,null);
  b.g=0;
  assert.equal(solve(m).target,null);
}
