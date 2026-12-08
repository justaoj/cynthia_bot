// Original audit-only hook. Real RoomBattleTimer logic is never replaced.
'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto');
module.exports=function install(){
 const dir=process.env.CYNTHIA_EVAL_DIR;if(!dir)return;
 if(global.Config.bindaddress!=='127.0.0.1')throw new Error('Timer tests must be loopback-only');
 fs.mkdirSync(dir,{recursive:true});const emit=e=>fs.appendFileSync(path.join(dir,'timer_events.jsonl'),JSON.stringify(e)+'\n');
 let index=fs.existsSync(path.join(dir,'schedule.jsonl'))?fs.readFileSync(path.join(dir,'schedule.jsonl'),'utf8').trim().split('\n').filter(Boolean).length:0;
 const original=global.Rooms.createBattle;
 global.Rooms.createBattle=function(options){
  const ids=options.players.map(p=>p.user?.id);
  if(!ids.includes('cynthiatime')||!ids.includes('cynthiacontrol'))return original.call(this,options);
  if(index>=Number(process.env.CYNTHIA_EVAL_GAME_LIMIT))throw new Error('Timer schedule exhausted');
  const pair=Number(process.env.CYNTHIA_EVAL_PAIR_OFFSET)+Math.floor(index/2),swap=!!(index%2),one=options.players.find(p=>p.user.id==='cynthiatime'),two=options.players.find(p=>p.user.id==='cynthiacontrol');
  options.players=swap?[two,one]:[one,two];options.challengeType='rated';options.rated=0;
  const seeds=[[pair&65535,pair>>>16,2026,1],[pair&65535,pair>>>16,2026,2]],teams=seeds.map(seed=>global.Teams.pack(global.Teams.generate('gen9randombattle',{seed})));
  options.players.forEach((p,i)=>p.team=teams[i]);options.seed=[pair&65535,pair>>>16,9,8];options.roomid=`battle-gen9randombattle-timeaudit${index}`;
  const room=original.call(this,options);
  if(room){const game=room.battle||room.game;if(!game?.timer)throw new Error('No real server timer');
   const settings={...game.timer.settings};if(settings.starting!==150||settings.addPerTurn!==10||settings.maxPerTurn!==150||!settings.accelerate)throw new Error('Rated timer profile mismatch');
   fs.appendFileSync(path.join(dir,'schedule.jsonl'),JSON.stringify({index,pair,swap,room:room.roomid,seeds,battle_seed:options.seed,team_hashes:teams.map(t=>crypto.createHash('sha256').update(t).digest('hex')),timer:settings,challenge_type:game.challengeType,rated:game.rated})+'\n');index++;
   const check=game.timer.checkTimeout.bind(game.timer);game.timer.checkTimeout=function(){
    for(const p of game.players)if(!p.request.isWait&&p.turnSecondsLeft<=0)emit({event:'timer_expiry',room:room.roomid,player:p.id,bank:p.secondsLeft,turn_seconds:p.turnSecondsLeft});
    return check();
   };
   game.timer.start();emit({event:'timer_started',room:room.roomid,settings});}
  return room;
 };
 const pp=global.Rooms.RoomBattlePlayer.prototype,send=pp.sendRoom;
 pp.sendRoom=function(data){
  if(this.game?.roomid.includes('timeaudit')&&typeof data==='string'){
   if(data.startsWith('|request|')){const q=JSON.parse(data.slice(9)||'null');if(q&&!q.wait)this._timeAudit={rqid:q.rqid,at:Date.now()/1000,bank:Math.min(this.game.timer.settings.starting,this.secondsLeft)};}
   if(data.startsWith('|inactive|Time left: ')&&this._timeAudit){const m=data.match(/\| ([0-9]+) sec total/);if(m)this._timeAudit.bank=Number(m[1]);}
   if(data.startsWith('|error|'))emit({event:'choice_error',room:this.game.roomid,player:this.id});
  }
  return send.call(this,data);
 };
 const bp=global.Rooms.RoomBattle.prototype,choose=bp.choose,forfeit=bp.forfeit;
 bp.choose=function(user,data){const p=this.playerTable[user.id],q=p?._timeAudit;
  if(this.roomid.includes('timeaudit')&&q)emit({event:'choice',room:this.roomid,player:user.id,rqid:q.rqid,bank_at_request:q.bank,seconds:Date.now()/1000-q.at,timer_active:!!this.timer.timerRequesters.size,bank_at_choice:Math.min(this.timer.settings.starting,p.secondsLeft)});
  return choose.call(this,user,data);
 };
 bp.forfeit=function(user,message=''){if(this.roomid.includes('timeaudit'))emit({event:'forfeit',room:this.roomid,player:typeof user==='string'?user:user.id,timer_loss:/inactiv|time|disconn/i.test(message)});return forfeit.call(this,user,message);};
 console.log('Cynthia real timer audit enabled on loopback server');
};
