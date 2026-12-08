// Audit-only switch identities, once per outer add before channel expansion.
'use strict';
const labels=new WeakMap(),depths=new WeakMap();
function install(Battle){
 const add=Battle.prototype.add;
 Battle.prototype.add=function(...args){
  const depth=depths.get(this)||0;depths.set(this,depth+1);
  try{
   if(depth===0&&(args[0]==='switch'||args[0]==='drag')&&args[1]?.side&&args[1]?.set){
    const p=args[1],rows=labels.get(this)||[];rows.push({side:p.side.id,serial:1+rows.filter(x=>x.side===p.side.id).length,set:JSON.parse(JSON.stringify(p.set)),actual_name:p.name,actual_species:p.species.id,shown_name:p.illusion?.name||p.name});labels.set(this,rows);
   }
   return add.apply(this,args);
  }finally{depths.set(this,depth);}
 };
}
function snapshot(battle){return labels.get(battle)||[];}
module.exports={install,snapshot};
