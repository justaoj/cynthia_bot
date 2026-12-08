// Independent positive/negative simulator controls for the reference-only gate probe.
'use strict';
const assert=require('node:assert/strict');
const {Battle}=require('../vendor/pokemon-showdown/dist/sim/battle');
const {frame}=require('./audit_frame.cjs');
const {handle}=require('./damage_prehit_oracle_v127.cjs');
function probe(move,other='tackle',ability='Run Away',item='',first=true,terrain=''){
 const b=new Battle({formatid:'gen9customgame',seed:[127,2026,12,7]});
 try{
  b.setPlayer('p1',{name:'Control 1',team:[{species:'Eevee',ability:'Run Away',moves:[move],level:100}]});
  b.setPlayer('p2',{name:'Control 2',team:[{species:'Eevee',ability,item,moves:[other],level:100}]});
  b.choose('p1','team 1');b.choose('p2','team 1');
  if(terrain){b.field.terrain=terrain;b.field.terrainState={id:terrain,duration:5};}
  return handle({frame:JSON.parse(JSON.stringify(frame(b))),moves:[move,other],sides:[0],side_one_moves_first:first})[0].gates;
 }finally{b.destroy();}
}
const fails=g=>g.filter(x=>x.blocked).map(x=>x.event);
assert.deepEqual(fails(probe('tackle')),[]);
assert.ok(fails(probe('ember','tackle','Flash Fire')).includes('TryHit'));
assert.ok(fails(probe('surf','tackle','Water Absorb')).includes('TryHit'));
assert.ok(fails(probe('thunderbolt','tackle','Volt Absorb')).includes('TryHit'));
assert.ok(fails(probe('poltergeist')).includes('Try'));
assert.deepEqual(fails(probe('poltergeist','tackle','Run Away','Leftovers')),[]);
assert.ok(fails(probe('suckerpunch','splash')).includes('Try'));
assert.deepEqual(fails(probe('suckerpunch','tackle')),[]);
assert.ok(fails(probe('suckerpunch','tackle','Run Away','',false)).includes('Try'));
assert.ok(fails(probe('quickattack','tackle','Queenly Majesty')).includes('TryMove'));
assert.ok(fails(probe('quickattack','tackle','Run Away','',true,'psychicterrain')).includes('TryHit'));
assert.equal(probe('fakeout').find(g=>g.event==='Try').skipped,'intrinsic condition not in stateless/queue-context allowlist');
process.stdout.write(JSON.stringify({controls:12,passed:true})+'\n');
