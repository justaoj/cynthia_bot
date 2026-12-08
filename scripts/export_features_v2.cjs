'use strict';
const fs=require('node:fs');
const {Dex}=require('../vendor/pokemon-showdown/dist/sim');
const moves=Object.fromEntries(Dex.moves.all().map(m=>[m.id,{
 type:m.type,category:m.category,heal:m.heal,drain:m.drain,recoil:m.recoil,
 boosts:m.boosts,selfBoosts:m.self?.boosts,status:m.status,sideCondition:m.sideCondition,
 selfSwitch:m.selfSwitch,forceSwitch:m.forceSwitch,flags:m.flags,
 volatileStatus:m.volatileStatus,weather:m.weather,terrain:m.terrain,
}]));
const species=Object.fromEntries(Dex.species.all().map(s=>[s.id,{nfe:s.nfe,abilities:s.abilities}]));
fs.writeFileSync('data/dex_features_v2.json',JSON.stringify({moves,species}));
