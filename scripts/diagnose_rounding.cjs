// Controlled level/type/item fixtures, separate from the random-position gate.
'use strict';
const fs=require('node:fs');
const {Battle}=require('../vendor/pokemon-showdown/dist/sim/battle');
const {sample}=require('./audit_frame.cjs');
const result=[];
const settings=[
 {name:'neutral',move:'tackle',foe:'Squirtle',ability:'Torrent'},
 {name:'stab',move:'thunderbolt',foe:'Eevee',ability:'Run Away'},
 {name:'stab_super_effective',move:'thunderbolt',foe:'Squirtle',ability:'Torrent'},
 {name:'stab_resisted',move:'thunderbolt',foe:'Bulbasaur',ability:'Overgrow'},
 {name:'life_orb_stab',move:'thunderbolt',foe:'Eevee',ability:'Run Away',item:'Life Orb'},
 {name:'life_orb_stab_super_effective',move:'thunderbolt',foe:'Squirtle',ability:'Torrent',item:'Life Orb'},
];
for(const config of settings)for(let level=10;level<=100;level++){
 const b=new Battle({formatid:'gen9customgame',seed:[level,1,2,3]});
 b.setPlayer('p1',{name:'Fixture 1',team:[{species:'Pikachu',level,moves:[config.move],ability:'Static',nature:'Serious',item:config.item||''}]});
 b.setPlayer('p2',{name:'Fixture 2',team:[{species:config.foe,level,moves:['tackle'],ability:config.ability,nature:'Serious'}]});
 if(b.requestState==='teampreview'){b.choose('p1','team 1');b.choose('p2','team 1');}
 for(const side of b.sides){const p=side.active[0];p.hp=p.maxhp=1000;for(const k of ['atk','def','spa','spd','spe'])p.storedStats[k]=p.baseStoredStats[k]=100;}
 result.push({setting:config.name,level,...sample(b,{index:0})});b.destroy();
}
fs.writeFileSync('runs/engine/rounding_fixtures.json',JSON.stringify(result));
