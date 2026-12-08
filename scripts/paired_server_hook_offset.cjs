// Original server-side evaluation fixture. Never imported into either agent.
'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
const root=path.resolve(__dirname,'..');
module.exports=function install(){
 const dir=process.env.CYNTHIA_EVAL_DIR;
 if(!dir)return;
 if(global.Config.bindaddress!=='127.0.0.1')throw new Error('Paired evaluation requires a loopback-only server');
 fs.mkdirSync(dir,{recursive:true});
 const file=path.join(dir,'schedule.jsonl');
 let index=fs.existsSync(file)?fs.readFileSync(file,'utf8').trim().split('\n').filter(Boolean).length:0;
 const original=global.Rooms.createBattle;
 global.Rooms.createBattle=function(options){
  const ids=options.players.map(p=>p.user?.id);
  if(!ids.includes('cynthiademo')||!ids.includes('fpopponent'))return original.call(this,options);
  if(index>=Number(process.env.CYNTHIA_EVAL_GAME_LIMIT||400))throw new Error('Evaluation schedule exhausted');
  const current=index,pair=Number(process.env.CYNTHIA_EVAL_PAIR_OFFSET||0)+Math.floor(current/2),swapped=!!(current%2);
  const candidate=options.players.find(p=>p.user.id==='cynthiademo');
  const opponent=options.players.find(p=>p.user.id==='fpopponent');
  options.players=swapped?[opponent,candidate]:[candidate,opponent];
  const teamSeeds=[[pair&65535,(pair>>>16)&65535,2026,1],[pair&65535,(pair>>>16)&65535,2026,2]];
  const teams=teamSeeds.map(seed=>global.Teams.pack(global.Teams.generate('gen9randombattle',{seed})));
  options.players.forEach((p,i)=>p.team=teams[i]);
  options.seed=[pair&65535,(pair>>>16)&65535,7,6];
  options.roomid=`battle-gen9randombattle-cynthiaeval${current}`;
  const room=original.call(this,options);
  if(room){
   fs.appendFileSync(file,JSON.stringify({index:current,pair,swapped,room:room.roomid,battle_seed:options.seed,
    team_seeds:teamSeeds,candidate_side:swapped?'p2':'p1',
    team_hashes:teams.map(t=>crypto.createHash('sha256').update(t).digest('hex')),
    simulator_commit:process.env.CYNTHIA_SIMULATOR_COMMIT||'unrecorded'})+'\n');
   index++;
  }
  return room;
 };
 if(process.env.CYNTHIA_OPPONENT_FIRST_LEADS==='1'){
  const {extractChannelMessages}=require('../vendor/pokemon-showdown/dist/sim/battle');
  const {opponentFirst}=require('./initial_protocol.cjs');
  const originalUpdate=global.Rooms.GameRoom.prototype.update;
  global.Rooms.GameRoom.prototype.update=function(...args){
   const text=this.log.broadcastBuffer.join('\n');
   if(!this.roomid.includes('cynthiaeval')||!text.includes('|start\n')||!text.includes('|switch|p1a:')||!text.includes('|switch|p2a:'))return originalUpdate.apply(this,args);
   const channels=extractChannelMessages(text,[0,1,2]);
   for(const user of Object.values(this.users)){
    const channel=this.game.playerTable[user.id]?.num||0;
    this.sendUser(user,opponentFirst(channels[channel].join('\n'),channel));
   }
   this.log.broadcastBuffer=[];this.pokeExpireTimer();
   fs.appendFileSync(path.join(dir,'protocol_compatibility.jsonl'),JSON.stringify({room:this.roomid,change:'Opponent lead announcement precedes own lead for both players; no events added/removed or mechanics changed'})+'\n');
  };
 }
 const metrics=path.join(dir,'decision_events.jsonl');let sequence=0;
 const emit=event=>fs.appendFileSync(metrics,JSON.stringify({attempt:process.env.CYNTHIA_EVAL_ATTEMPT||'1',...event})+'\n');
 const now=()=>Number(process.hrtime.bigint())/1e9;
 const playerProto=global.Rooms.RoomBattlePlayer.prototype,originalSend=playerProto.sendRoom;
 playerProto.sendRoom=function(data){
  const room=this.game?.roomid||'';
  if(room.includes('cynthiaeval')&&typeof data==='string'){
   if(data.startsWith('|request|')){
    const request=JSON.parse(data.slice(9)||'null');
    if(request&&!request.wait&&!this._cynthiaInitialLogged){this._cynthiaInitialLogged=true;fs.appendFileSync(path.join(dir,'initial_public_logs.jsonl'),JSON.stringify({room,player:this.id,public_log:this.game.room.getLog(0)})+'\n');}
    if(request&&!request.wait){this._cynthiaRequest={at:now(),rqid:request.rqid};emit({event:'request',room,player:this.id,rqid:request.rqid,at:this._cynthiaRequest.at});}
   }else if(data.startsWith('|error|')&&this._cynthiaChoice){emit({event:'choice_error',room,player:this.id,choice_id:this._cynthiaChoice,at:now()});}
  }
  return originalSend.call(this,data);
 };
 const battleProto=global.Rooms.RoomBattle.prototype,originalChoose=battleProto.choose;
 const originalForfeit=battleProto.forfeit;
 if(typeof originalForfeit==='function')battleProto.forfeit=function(...args){
  if(this.roomid.includes('cynthiaeval'))emit({event:'forfeit',room:this.roomid,timed_out:args.some(x=>typeof x==='string'&&/inactiv|disconn|time/i.test(x)),at:now()});
  return originalForfeit.apply(this,args);
 };
 battleProto.choose=function(user,data){
  const player=this.playerTable[user.id],request=player?._cynthiaRequest,room=this.roomid;
  if(room.includes('cynthiaeval')&&request){
   const received=now(),choice_id=++sequence;player._cynthiaChoice=choice_id;
   emit({event:'choice',choice_id,room,player:user.id,rqid:request.rqid,at:received,seconds:received-request.at});
  }
  return originalChoose.call(this,user,data);
 };
 console.log('Cynthia paired evaluation fixture enabled on loopback server');
};
