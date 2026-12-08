// Original mechanics-audit projection; never passed to either decision policy.
'use strict';
const {Battle}=require('../vendor/pokemon-showdown/dist/sim/battle');
function scalarState(s){const out={};for(const k of ['id','hp','duration','time','startTime','counter','stage','bestStat'])if(['number','string','boolean'].includes(typeof s[k]))out[k]=s[k];return out;}
function frame(battle){return {
 sides:battle.sides.map(side=>({active_index:side.active[0].position,force_switch:!!side.active[0].switchFlag,
 slot_conditions:side.slotConditions.map(slot=>Object.fromEntries(Object.entries(slot).map(([k,v])=>[k,{...scalarState(v),wish:v.hp,duration:k==='wish'?Math.max(0,v.startingTurn+3-battle.turn):v.duration,source_position:v.source?.position,source_side:v.source?.side?.id}]))),
 conditions:Object.fromEntries(Object.entries(side.sideConditions).map(([k,v])=>[k,scalarState(v)])),
 pokemon:side.pokemon.map(p=>({id:p.species.id,name:p.name,level:p.level,types:p.types,base_types:p.baseTypes,hp:p.hp,maxhp:p.maxhp,
  ability:p.ability,base_ability:p.baseAbility,item:p.item,nature:p.set.nature||'Serious',evs:p.set.evs,
  stats:p.storedStats,status:p.status,status_state:scalarState(p.statusState),rest_turns:p.statusState?.startTime===3?p.statusState.time||0:0,
  sleep_turns:p.statusState?.time||0,weightkg:p.weighthg/10,moves:p.moveSlots.map(m=>({id:m.id,pp:m.pp,disabled:m.disabled})),
  terastallized:p.terastallized||'',tera_type:p.teraType,boosts:p.boosts,
  volatiles:Object.fromEntries(Object.entries(p.volatiles).map(([k,v])=>[k,scalarState(v)])),
  times_attacked:p.timesAttacked,stellar_boosted_types:p.stellarBoostedTypes,trapped:p.trapped}))})),
 weather:battle.field.weather,weather_turns:battle.field.weatherState.duration||0,terrain:battle.field.terrain,
 terrain_turns:battle.field.terrainState.duration||0,trickroom:!!battle.field.pseudoWeather.trickroom,
 trickroom_turns:battle.field.pseudoWeather.trickroom?.duration||0};}
function sample(battle,q){
 const active=battle.sides.map(s=>s.active[0]);
 if(active.some(p=>!p?.hp)||battle.sides.some(s=>!s.activeRequest?.active||s.activeRequest.wait))return null;
 const options=battle.sides.map(s=>s.activeRequest.active[0].moves.filter(m=>!m.disabled&&m.pp>0&&battle.dex.moves.get(m.id).category!=='Status'));
 if(options.some(m=>!m.length))return null;
 const ids=options.map((m,i)=>m[(q.index*(i+3)+i)%m.length].id),snapshot=JSON.parse(JSON.stringify(battle.toJSON()));
 const damage=ids.map((id,i)=>[false,true].map(critical=>{
  const copy=Battle.fromJSON(JSON.stringify(snapshot));
  let move=copy.dex.getActiveMove(id);
  const source=copy.sides[i].active[0],target=copy.sides[1-i].active[0];
  copy.setActiveMove(move,source,target);
  copy.singleEvent('ModifyType',move,null,source,target,move,move);
  copy.singleEvent('ModifyMove',move,null,source,target,move,move);
  move=copy.runEvent('ModifyType',source,target,move,move);
  move=copy.runEvent('ModifyMove',source,target,move,move);
  move.willCrit=critical;copy.randomizer=x=>x;
  const val=copy.actions.getDamage(copy.sides[i].active[0],copy.sides[1-i].active[0],move,true);
  copy.destroy();return typeof val==='number'?val:val===false?0:null;
 }));
 return {turn:battle.turn,frame:frame(battle),moves:ids,side_one_moves_first:active[0].getActionSpeed()>=active[1].getActionSpeed(),showdown_damage:damage,
  semantics:'normal and critical maximum damage at 100% roll; not all 16 random rolls'};
}
module.exports={frame,sample};
