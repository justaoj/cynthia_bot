'use strict';
const {Battle,extractChannelMessages}=require('../vendor/pokemon-showdown/dist/sim/battle');
const {opponentFirst}=require('./initial_protocol.cjs');
for(let seed=0;seed<200;seed++){
 const battle=new Battle({formatid:'gen9randombattle',seed:[seed,77,20,26]});
 battle.setPlayer('p1',{name:'One'});battle.setPlayer('p2',{name:'Two'});
 const messages=extractChannelMessages(battle.log.join('\n'),[1,2]);
 for(const side of [1,2]){
  const original=messages[side].join('\n');
  console.log(JSON.stringify({seed,side:`p${side}`,original,adapted:opponentFirst(original,side),request:battle.sides[side-1].activeRequest}));
 }
 battle.destroy();
}
