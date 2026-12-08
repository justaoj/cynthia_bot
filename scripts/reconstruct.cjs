// Original strict input-log reconstruction. No target-assisted state edits.
'use strict';
const fs=require('node:fs'),path=require('node:path'),zlib=require('node:zlib');
const source=path.resolve(process.argv[2]),rawFile=process.argv[3],output=process.argv[4];
const {Battle}=require(path.join(source,'dist/sim/battle'));
const reconstructorHash=require('node:crypto').createHash('sha256').update(fs.readFileSync(__filename)).digest('hex');
function reconstruct(rawFile,output){
const raw=JSON.parse(fs.readFileSync(rawFile));
let battle,decisions=[];
function view(log,side){
 const result=[];
 for(let i=0;i<log.length;i++){
  if(log[i].startsWith('|split|')){const target=log[i].split('|')[2];result.push(log[i+(target===side||side==='omniscient'?1:2)]);i+=2;}
  else result.push(log[i]);
 }
 return result.join('\n');
}
for(const line of raw.inputlog.split('\n')){
 if(line.startsWith('>start '))battle=new Battle(JSON.parse(line.slice(7)));
 else if(line.startsWith('>player ')){
  const match=line.match(/^>player (p[12]) (.*)$/);battle.setPlayer(match[1],JSON.parse(match[2]));
 }else if(line.startsWith('>forcelose ')){battle.lose(line.slice(11));
 }else if(line.startsWith('>forcewin ')){battle.win(line.slice(10));
 }else if(line==='>forcetie'){battle.tie();
 }else if(/^>p[12] /.test(line)){
  const side=line.slice(1,3),action=line.slice(4),index=Number(side[1])-1;
  if(battle.ended)throw new Error('Input choices after end');
  const truth=battle.toJSON();delete truth.log;delete truth.inputLog;delete truth.messageLog;
  decisions.push({turn:battle.turn,player:side,action,request:battle.sides[index].activeRequest,
   publicLog:view(battle.log,side),fullState:JSON.parse(JSON.stringify(truth)),
   publicTruth:battle.sides.map(s=>({id:s.id,pokemon:s.pokemon.map(p=>({name:p.name,health:p.getHealth().shared}))}))});
  if(!battle.choose(side,action))throw new Error('Input choice rejected at turn '+battle.turn+': '+side+' '+action);
 }
}
if(!battle?.ended)throw new Error('Input log did not complete a battle');
function essential(text){return text.split('\n').filter(l=>/^\|(turn|switch|drag|replace|move|faint|cant|win|tie|-)/.test(l)&&!/^\|-(message|hint|anim)\|/.test(l));}
const privateLines=essential(view(battle.log,'omniscient')),publicLines=essential(view(battle.log,'spectator')),expected=essential(raw.log);
const actual=privateLines.map((line,index)=>{
 const p=line.split('|'),target=(expected[index]||'').split('|'),shared=(publicLines[index]||'').split('|');
 const first=['switch','drag'].includes(p[1])?4:['-damage','-heal','-sethp'].includes(p[1])?3:-1;
 if(first>=0)for(let i=first;i<p.length;i+=2){
  if(!/^\d+(?:\/\d+)?(?:[a-z])?(?: |$)/.test(p[i]))break;
  // Compare exact HP whenever the raw replay supplies it. Use the historical
  // simulator's public projection only when the raw replay itself is percent.
  if(/^\d+\/100(?:[a-z])?(?: |$)/.test(target[i]||''))p[i]=shared[i];
 }
 return p.join('|');
});
const differences=[];
for(let i=0;i<Math.max(actual.length,expected.length);i++)if(actual[i]!==expected[i]){
 differences.push({index:i,actual:actual[i],expected:expected[i]});if(differences.length===20)break;
}
const record={audit_schema:3,reconstructor_sha256:reconstructorHash,id:raw.id,winner:battle.winner,recordedVersion:path.basename(source),decisions,
 strict_validation:{passed:differences.length===0,actual_lines:actual.length,expected_lines:expected.length,first_differences:differences,
 normalization:'Exclude non-battle envelope; compare exact HP when raw replay supplies it, otherwise use that historical simulator public projection.'}};
fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(output+'.tmp',zlib.gzipSync(JSON.stringify(record)));fs.renameSync(output+'.tmp',output);
const summary={id:record.id,decisions:decisions.length,...record.strict_validation};battle.destroy();return summary;
}
if(rawFile==='--batch'){
 const jobs=JSON.parse(fs.readFileSync(output));
 for(const job of jobs){try{console.log(JSON.stringify(reconstruct(job.raw,job.output)));}catch(error){console.log(JSON.stringify({id:job.id,passed:false,error:String(error)}));}}
}else console.log(JSON.stringify(reconstruct(rawFile,output)));
