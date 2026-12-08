// Original additional oracle fields. Never passed to a runtime policy.
'use strict';
const original=require('./audit_frame.cjs');
function frame(battle){
 const out=original.frame(battle);
 for(let i=0;i<battle.sides.length;i++)for(const [key,value] of Object.entries(battle.sides[i].sideConditions))if(typeof value.layers==='number')out.sides[i].conditions[key].layers=value.layers;
 return out;
}
module.exports={frame,sample:original.sample};
