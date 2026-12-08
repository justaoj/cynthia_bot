// Original diagnostic reconstruction of saved audit frames using MIT Showdown.
'use strict';
const readline=require('node:readline');
const {Battle}=require('../vendor/pokemon-showdown/dist/sim/battle');
function restore(raw){
 const b=new Battle({formatid:'gen9customgame',seed:[7,12,6,98]});
 for(let i=0;i<2;i++){
  b.setPlayer('p'+(i+1),{name:'Audit '+i,team:raw.sides[i].pokemon.map(p=>({species:p.id,level:p.level,ability:p.ability||'No Ability',item:p.item||'',nature:p.nature||'Serious',evs:p.evs||{},moves:p.moves.map(m=>m.id),teraType:p.tera_type||'Normal'}))});
 }
 if(b.requestState==='teampreview'){b.choose('p1','team 123456');b.choose('p2','team 123456');}
 for(let i=0;i<2;i++){
  const side=b.sides[i],s=raw.sides[i];
  for(let j=0;j<s.pokemon.length;j++){
   const p=side.pokemon[j],r=s.pokemon[j];
   Object.assign(p,{level:r.level,hp:r.hp,maxhp:r.maxhp,types:r.types.slice(),baseTypes:(r.base_types||r.types).slice(),ability:r.ability,baseAbility:r.base_ability||r.ability,item:r.item||'',status:r.status||'',terastallized:r.terastallized||'',teraType:r.tera_type||'Normal',weighthg:r.weightkg*10,boosts:{...r.boosts},storedStats:{...r.stats},baseStoredStats:{...r.stats},fainted:r.hp===0,isActive:j===Number(s.active_index),timesAttacked:r.times_attacked||0,stellarBoostedTypes:r.stellar_boosted_types||[]});
   p.abilityState={id:p.ability,target:p};p.itemState={id:p.item,target:p};p.statusState={id:p.status,target:p,...r.status_state};
   p.volatiles=Object.fromEntries(Object.entries(r.volatiles||{}).map(([k,v])=>[k,{id:k,target:p,source:p,...v}]));
   p.moveSlots=r.moves.map(m=>({...b.dex.moves.get(m.id),...m,move:b.dex.moves.get(m.id).name,maxpp:m.pp,target:b.dex.moves.get(m.id).target,used:false}));
  }
  side.active=[side.pokemon[Number(s.active_index)]];
  side.sideConditions=Object.fromEntries(Object.entries(s.conditions||{}).map(([k,v])=>[k,{id:k,target:side,...v}]));
 }
 b.field.weather=raw.weather||'';b.field.weatherState={id:b.field.weather,duration:raw.weather_turns||0};
 b.field.terrain=raw.terrain||'';b.field.terrainState={id:b.field.terrain,duration:raw.terrain_turns||0};
 b.field.pseudoWeather=raw.trickroom?{trickroom:{id:'trickroom',duration:raw.trickroom_turns||0}}:{};
 return b;
}
function damage(b,ids,rounding='normal',repairHit=false){
 const snapshot=JSON.stringify(b.toJSON());
 return ids.map((id,i)=>[false,true].map(critical=>{
  const c=Battle.fromJSON(snapshot),source=c.sides[i].active[0],target=c.sides[1-i].active[0];
  let move=c.dex.getActiveMove(id);if(repairHit)move.hit=1;
  c.setActiveMove(move,source,target);
  c.singleEvent('ModifyType',move,null,source,target,move,move);
  c.singleEvent('ModifyMove',move,null,source,target,move,move);
  move=c.runEvent('ModifyType',source,target,move,move);
  move=c.runEvent('ModifyMove',source,target,move,move);
  move.willCrit=critical;c.randomizer=x=>x;
  if(rounding!=='normal'){
   const original=c.actions.modifyDamage;
   c.actions.modifyDamage=function(...args){
    const oldTrunc=c.trunc,oldModify=c.modify;
    c.trunc=(x,bits)=>bits===16?Math.floor(x):(rounding==='float'?x:oldTrunc(x,bits));
    c.modify=function(value,numerator,denominator=1){
     if(Array.isArray(numerator)){denominator=numerator[1];numerator=numerator[0];}
     const v=value*numerator/denominator;
     return rounding==='floor'?Math.floor(v):v;
    };
    try{return original.apply(this,args);}finally{c.trunc=oldTrunc;c.modify=oldModify;}
   };
  }
  const v=c.actions.getDamage(source,target,move,true);c.destroy();
  return typeof v==='number'&&Number.isFinite(v)?v:v===false?0:null;
 }));
}
function ablate(raw,group){
 const f=JSON.parse(JSON.stringify(raw));
 for(const s of f.sides)for(const p of s.pokemon){
  if(group==='item')p.item='';
  if(group==='ability'){p.ability='';p.base_ability='';}
  if(group==='volatile')p.volatiles={};
  if(group==='Tera')p.terastallized='';
  if(group==='stat'){for(const k of Object.keys(p.stats))p.stats[k]=100;for(const k of Object.keys(p.boosts))p.boosts[k]=0;}
 }
 if(group==='field'){f.weather='';f.terrain='';f.weather_turns=f.terrain_turns=0;f.trickroom=false;for(const s of f.sides)s.conditions={};}
 return f;
}
function handle(q){
 const b=restore(q.frame);
 try{
  const baseline=damage(b,q.moves),fixed=damage(b,q.moves,'normal',true);
  const result={baseline,repaired_first_hit:fixed,rounding:{}};
  if(q.rounding!==false)for(const mode of ['float','floor','fractional_modifiers'])result.rounding[mode]=damage(b,q.moves,mode,true);
  result.move_metadata=q.moves.map(id=>{const m=b.dex.moves.get(id);return {id:m.id,priority:m.priority,basePower:m.basePower,damage:m.damage,damageCallback:!!m.damageCallback,basePowerCallback:!!m.basePowerCallback,multihit:m.multihit,type:m.type,category:m.category};});
  if(q.ablations){result.ablations={};for(const group of q.ablations){const frame=ablate(q.frame,group),copy=restore(frame);try{result.ablations[group]={frame,damage:damage(copy,q.moves,'normal',true)};}finally{copy.destroy();}}}
  return result;
 }finally{b.destroy();}
}
module.exports={restore,damage,ablate,handle};
if(require.main===module){(async()=>{const lines=readline.createInterface({input:process.stdin});for await(const line of lines){try{process.stdout.write(JSON.stringify(handle(JSON.parse(line)))+'\n');}catch(e){process.stdout.write(JSON.stringify({error:String(e),stack:e.stack})+'\n');}}})();}
