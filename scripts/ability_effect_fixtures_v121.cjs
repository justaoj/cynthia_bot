// Independent simulator fixtures for public ability effect projection.
'use strict';
const {Battle,extractChannelMessages}=require('../vendor/pokemon-showdown/dist/sim/battle');
const {frame}=require('./audit_frame.cjs');
const {damage}=require('./damage_frame_oracle_v98.cjs');
const rows=[];
function record(b,label){
 const active=b.sides.map(s=>s.active[0]);
 const reference=b.sides.every(s=>s.pokemon.every(p=>!p.transformed))?damage(b,['tackle','splash'],'normal',true):null;
 rows.push({label,damage_reference:reference,log:extractChannelMessages(b.log.join('\n'),[1])[1].join('\n'),request:b.sides[0].activeRequest,frame:JSON.parse(JSON.stringify(frame(b))),truth:active.map(p=>({name:p.name,ability:p.ability,slowstart_counter:p.abilityState.counter||0,flashfire:!!p.volatiles.flashfire,ability_state:Object.fromEntries(Object.entries(p.abilityState).filter(([k,v])=>['number','string','boolean'].includes(typeof v)))}))});
}
function init(species,ability,moves,foeMoves){
 const b=new Battle({formatid:'gen9customgame',seed:[101,2026,12,7]});
 b.setPlayer('p1',{name:'Cynthia 1',team:[{species,ability,moves,level:100},{species:'Blissey',ability:'Natural Cure',moves:['splash'],level:100}]});
 b.setPlayer('p2',{name:'Cynthia 2',team:[{species:'Eevee',ability:'Run Away',moves:foeMoves,level:100}]});
 b.choose('p1','team 12');b.choose('p2','team 1');
 for(const s of b.sides)for(const p of s.pokemon){p.hp=p.maxhp=1000;for(const k of ['atk','def','spa','spd','spe'])p.storedStats[k]=p.baseStoredStats[k]=100;}
 return b;
}
let b=init('Regigigas','Slow Start',['tackle','protect'],['splash','gastroacid']);
record(b,'slow_initial');for(let i=0;i<6;i++){b.makeChoices('move 2','move 1');record(b,'slow_turn_'+b.turn);}b.makeChoices('switch 2','move 1');record(b,'slow_switched_out');b.makeChoices('switch 2','move 1');record(b,'slow_switched_back');b.makeChoices('move 1','move 2');record(b,'slow_suppressed');b.destroy();
b=init('Houndoom','Flash Fire',['tackle','flamethrower'],['ember','splash','gastroacid']);
record(b,'flash_initial');b.makeChoices('move 1','move 1');record(b,'flash_activated');b.makeChoices('move 1','move 3');record(b,'flash_suppressed');b.makeChoices('switch 2','move 2');record(b,'flash_switched_out');b.makeChoices('switch 2','move 2');record(b,'flash_switched_back');b.destroy();
b=new Battle({formatid:'gen9customgame',seed:[108,2026,12,7]});
b.setPlayer('p1',{name:'Cynthia 1',team:[{species:'Regigigas',ability:'Slow Start',moves:['tackle','protect'],level:100}]});
b.setPlayer('p2',{name:'Cynthia 2',team:[{species:'Eevee',ability:'Run Away',moves:['splash'],level:100},{species:'Ditto',ability:'Imposter',moves:['transform'],level:100}]});
b.choose('p1','team 1');b.choose('p2','team 12');record(b,'copy_initial');b.makeChoices('move 2','switch 2');record(b,'copy_entered');b.makeChoices('move 2','move 1');record(b,'copy_after_upkeep');b.destroy();
b=new Battle({formatid:'gen9customgame',seed:[109,2026,12,7]});
b.setPlayer('p1',{name:'Cynthia 1',team:[{species:'Ditto',ability:'Limber',moves:['transform','protect'],level:100}]});
b.setPlayer('p2',{name:'Cynthia 2',team:[{species:'Regigigas',ability:'Slow Start',moves:['splash'],level:100}]});
b.choose('p1','team 1');b.choose('p2','team 1');record(b,'manual_initial');b.makeChoices('move 1','move 1');record(b,'manual_transformed');b.makeChoices('move 1','move 1');record(b,'manual_after_upkeep');b.destroy();
process.stdout.write(JSON.stringify(rows)+'\n');
