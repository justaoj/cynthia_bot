// Actual MIT simulator weather protocol and immutable pre-move truth frame.
'use strict';
const {Battle,extractChannelMessages}=require('../vendor/pokemon-showdown/dist/sim/battle');
const {frame}=require('./audit_frame.cjs');
const {damage}=require('./damage_frame_oracle_v98.cjs');
const b=new Battle({formatid:'gen9customgame',seed:[130,2026,12,7]});
try{
 b.setPlayer('p1',{name:'Cynthia 1',team:[{species:'Abomasnow',ability:'Snow Warning',moves:['woodhammer','blizzard','iceshard','protect'],level:80},{species:'Blissey',ability:'Natural Cure',moves:['seismictoss','softboiled'],level:80}]});
 b.setPlayer('p2',{name:'Cynthia 2',team:[{species:'Great Tusk',ability:'Protosynthesis',moves:['closecombat','headlongrush','knockoff','icespinner'],level:80}]});
 b.choose('p1','team 12');b.choose('p2','team 1');
 const raw=JSON.parse(JSON.stringify(frame(b)));
 process.stdout.write(JSON.stringify({log:extractChannelMessages(b.log.join('\n'),[1])[1].join('\n'),request:b.sides[0].activeRequest,frame:raw,moves:['woodhammer','closecombat'],showdown_damage:damage(b,['woodhammer','closecombat'],'normal',true)})+'\n');
}finally{b.destroy();}
