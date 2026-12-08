'use strict';
const fs=require('node:fs');
const {Dex}=require('../vendor/pokemon-showdown/dist/sim');
const species=Object.fromEntries(Dex.species.all().map(s=>[s.id,{name:s.name,types:s.types,baseStats:s.baseStats,weightkg:s.weightkg}]));
const moves=Object.fromEntries(Dex.moves.all().map(m=>[m.id,{name:m.name,basePower:m.basePower,category:m.category,type:m.type,accuracy:m.accuracy,pp:m.pp,priority:m.priority,multihit:m.multihit,target:m.target,mustpressure:!!m.flags.mustpressure}]));
const types=Object.fromEntries(Dex.types.all().map(t=>[t.name,t.damageTaken]));
fs.writeFileSync('data/dex_gen9.json',JSON.stringify({species,moves,types}));
