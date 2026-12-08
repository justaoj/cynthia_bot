// Original oracle fields mapped to the adapter's declared schema.
'use strict';
const original=require('./audit_frame_v25.cjs');
function frame(battle){
 const out=original.frame(battle);
 for(let i=0;i<battle.sides.length;i++)for(let j=0;j<battle.sides[i].pokemon.length;j++){
  const p=battle.sides[i].pokemon[j],mon=out.sides[i].pokemon[j];
  // Showdown's p.baseTypes is initialized before battle forme changes and is
  // never used by its damage STAB calculation. Preserve it as raw metadata.
  // The current adapter's base_types field means current species' types.
  mon.raw_base_types=mon.base_types;mon.base_types=p.species.types;
 }
 return out;
}
module.exports={frame,sample:original.sample};
