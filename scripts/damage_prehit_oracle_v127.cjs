// Original diagnostic: observe pre-hit gates omitted by the legacy on-hit oracle.
// This never changes a bot, engine, or benchmark candidate.
'use strict';
const readline=require('node:readline');
const {restore}=require('./damage_frame_oracle_v98.cjs');
const SAFE_TRY=new Set(['poltergeist','suckerpunch','thunderclap']);
function serial(v){
 if(v===undefined)return 'undefined';
 if(v===null||typeof v==='boolean'||typeof v==='number'||typeof v==='string')return v;
 if(Array.isArray(v))return v.map(serial);
 return typeof v;
}
function blocked(v){return v===false||v===null||v===0;}
function gate(q,side,event){
 const c=restore(q.frame);
 try{
  const source=c.sides[side].active[0],target=c.sides[1-side].active[0];
  let move=c.dex.getActiveMove(q.moves[side]);move.hit=1;
  c.setActiveMove(move,source,target);
  c.singleEvent('ModifyType',move,null,source,target,move,move);
  c.singleEvent('ModifyMove',move,null,source,target,move,move);
  move=c.runEvent('ModifyType',source,target,move,move);
  move=c.runEvent('ModifyMove',source,target,move,move);
  c.queue.clear();
  // Native's supplied move-order context, not reconstructed unknown history.
  if((side===0)===q.side_one_moves_first)c.queue.list.push({choice:'move',pokemon:target,move:c.dex.getActiveMove(q.moves[1-side])});
  let value;
  if(event==='Try'){
   if(!SAFE_TRY.has(move.id))return {event,skipped:'intrinsic condition not in stateless/queue-context allowlist'};
   value=c.singleEvent('Try',move,null,source,target,move);
  }else if(event==='TryMove')value=c.runEvent('TryMove',source,target,move);
  else if(event==='TryImmunity')value=c.singleEvent('TryImmunity',move,{},target,source,move);
  else if(event==='TryHit')value=c.runEvent('TryHit',[target],source,move);
  else throw Error('unsupported gate');
  const outcome=Array.isArray(value)?value[0]:value;
  return {event,result:serial(value),blocked:blocked(outcome)};
 }finally{c.destroy();}
}
function handle(q){return q.sides.map(side=>({side,gates:['Try','TryMove','TryImmunity','TryHit'].map(event=>gate(q,side,event))}));}
module.exports={handle};
if(require.main===module)(async()=>{for await(const line of readline.createInterface({input:process.stdin})){try{process.stdout.write(JSON.stringify(handle(JSON.parse(line)))+'\n');}catch(e){process.stdout.write(JSON.stringify({error:String(e),stack:e.stack})+'\n');}}})();
