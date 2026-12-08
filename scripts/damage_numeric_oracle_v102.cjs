// Supplemental rounding-only interventions; never used by a playing policy.
'use strict';
const {Battle}=require('../vendor/pokemon-showdown/dist/sim/battle');
const {restore,ablate,damage}=require('./damage_frame_oracle_v98.cjs');
const readline=require('node:readline');
function numeric(b,ids,mode){
 const snapshot=JSON.stringify(b.toJSON());
 return ids.map((id,i)=>[false,true].map(critical=>{
  const c=Battle.fromJSON(snapshot),source=c.sides[i].active[0],target=c.sides[1-i].active[0];
  let m=c.dex.getActiveMove(id);m.hit=1;c.setActiveMove(m,source,target);
  c.singleEvent('ModifyType',m,null,source,target,m,m);c.singleEvent('ModifyMove',m,null,source,target,m,m);
  m=c.runEvent('ModifyType',source,target,m,m);m=c.runEvent('ModifyMove',source,target,m,m);m.willCrit=critical;c.randomizer=x=>x;
  const original=c.actions.modifyDamage;
  c.actions.modifyDamage=function(...args){
   const oldTrunc=c.trunc,oldModify=c.modify;
   if(mode!=='fractional'&&mode!=='floor'&&mode!=='nearest')c.trunc=(x,bits)=>bits===16?oldTrunc(x,bits):(Math.abs(x%1)===.5?x:oldTrunc(x,bits));
   if(mode!=='halves')c.modify=function(value,n,d=1){if(Array.isArray(n)){d=n[1];n=n[0];}const v=value*Math.floor(n*4096/d)/4096;return mode==='floor'?Math.floor(v):mode==='nearest'?Math.round(v):v;};
   try{return original.apply(this,args);}finally{c.trunc=oldTrunc;c.modify=oldModify;}
  };
  const v=c.actions.getDamage(source,target,m,true);c.destroy();return typeof v==='number'&&Number.isFinite(v)?v:v===false?0:null;
 }));
}
function handle(q){
 const b=restore(q.frame),result={rounding:{},ablated_rounding:{},rankings:[]};
 try{
  for(const mode of ['halves','fractional','delayed','floor','nearest'])result.rounding[mode]=numeric(b,q.moves,mode);
  if(q.refine)for(const group of ['item','ability','volatile','field','Tera']){
   const f=ablate(q.frame,group),copy=restore(f);try{result.ablated_rounding[group]={};for(const mode of ['halves','fractional','delayed','floor','nearest'])result.ablated_rounding[group][mode]=numeric(copy,q.moves,mode);}finally{copy.destroy();}
  }
  if(q.rank)for(let i=0;i<2;i++){
   const p=b.sides[i].active[0],options=[];
   for(const slot of p.moveSlots){const m=b.dex.moves.get(slot.id);if(slot.disabled||slot.pp<=0||m.category==='Status')continue;const ids=q.moves.slice();ids[i]=slot.id;options.push({id:slot.id,damage:damage(b,ids,'normal',true)[i],priority:m.priority});}
   result.rankings.push(options);
  }
  return result;
 }finally{b.destroy();}
}
(async()=>{for await(const line of readline.createInterface({input:process.stdin})){try{process.stdout.write(JSON.stringify(handle(JSON.parse(line)))+'\n');}catch(e){process.stdout.write(JSON.stringify({error:String(e)})+'\n');}}})();
