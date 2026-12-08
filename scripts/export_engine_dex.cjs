'use strict';
const fs=require('node:fs');
const {Dex}=require('../vendor/pokemon-showdown/dist/sim');
const species=Object.fromEntries(Dex.species.all().map(s=>[s.id,{name:s.name,baseSpecies:s.baseSpecies,battleOnly:s.battleOnly,changesFrom:s.changesFrom,types:s.types,baseStats:s.baseStats,weightkg:s.weightkg}]));
const cosmeticAliases={};
for (const s of Dex.species.all()) for (const form of s.cosmeticFormes || []) cosmeticAliases[Dex.toID(form)]=s.id;
const natures=Object.fromEntries(Dex.natures.all().map(n=>[n.id,{plus:n.plus,minus:n.minus}]));
fs.writeFileSync('data/dex_engine.json',JSON.stringify({species,natures,cosmeticAliases}));
