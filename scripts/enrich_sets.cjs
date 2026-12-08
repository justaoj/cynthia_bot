'use strict';
const fs=require('node:fs');
const {Dex}=require('../vendor/pokemon-showdown/dist/sim');
const filename='data/sets_gen9.json',data=JSON.parse(fs.readFileSync(filename));
for(const entry of Object.values(data.species))for(const set of entry.sets){
 const species=Dex.species.get(set.species),ev=set.evs?.spe??85,iv=set.ivs?.spe??31;
 let speed=Math.floor((2*species.baseStats.spe+iv+Math.floor(ev/4))*set.level/100)+5;
 const nature=Dex.natures.get(set.nature);if(nature.plus==='spe')speed=Math.floor(speed*1.1);if(nature.minus==='spe')speed=Math.floor(speed*.9);
 if(set.item==='choicescarf')speed=Math.floor(speed*1.5);
 set.speed=speed;set.base_species=species.baseSpecies;set.types=species.types;
 set.weaknesses=Dex.types.names().filter(t=>Dex.getImmunity(t,species)&&Dex.getEffectiveness(t,species)>0);
}
fs.writeFileSync(filename+'.tmp',JSON.stringify(data));fs.renameSync(filename+'.tmp',filename);
console.log(JSON.stringify({teams:data.teams,species:Object.keys(data.species).length,sets:Object.values(data.species).reduce((n,e)=>n+e.sets.length,0)}));
