// Diagnostic labels only. No playing policy imports this hook.
'use strict';
const records=new WeakMap(),depths=new WeakMap();
function install(Battle){
 const add=Battle.prototype.add;
 Battle.prototype.add=function(...args){
  const depth=depths.get(this)||0;depths.set(this,depth+1);
  try{
   if(depth===0&&args[0]==='-terastallize'&&args[1]?.side&&args[1]?.set){
    const p=args[1],entries=require('./episode_truth_v31b.cjs').snapshot(this),latest=entries.filter(x=>x.side===p.side.id).at(-1);
    const rows=records.get(this)||[];rows.push({side:p.side.id,entry_serial:latest?.serial||null,original_species:p.set.species,actual_species:p.species.id,shown_name:p.illusion?.name||p.name,tera_type:args[2]});records.set(this,rows);
   }
   return add.apply(this,args);
  }finally{depths.set(this,depth);}
 };
}
module.exports={install,snapshot:battle=>records.get(battle)||[]};
