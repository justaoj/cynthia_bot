// Original checkpointed empirical set and team prior generator.
'use strict';
const fs=require('node:fs');
const path=require('node:path');
const {execFileSync}=require('node:child_process');
const {Teams,Dex}=require('../vendor/pokemon-showdown/dist/sim');
const target=Number(process.argv[2]||1000000);
const output=process.argv[3]||'runs/sets/counts.json';
const simulatorCommit=execFileSync('git',['rev-parse','HEAD'],{cwd:path.resolve('vendor/pokemon-showdown'),encoding:'utf8'}).trim();
let counts={simulator_commit:simulatorCommit,teams:0,species:{},type_counts:{},weakness_counts:{},seed_scheme:'[high16(index),low16(index),2026,1206]'};
if(fs.existsSync(output))counts=JSON.parse(fs.readFileSync(output));
if(counts.simulator_commit!==simulatorCommit)throw new Error('Refusing to mix simulator versions');
const norm=x=>x.toLowerCase().replace(/[^a-z0-9]/g,'');
function save(){const tmp=output+'.tmp';fs.mkdirSync(path.dirname(output),{recursive:true});fs.writeFileSync(tmp,JSON.stringify(counts));fs.renameSync(tmp,output);}
for(let index=counts.teams;index<target;index++){
 const team=Teams.generate('gen9randombattle',{seed:[(index>>>16)&65535,index&65535,2026,1206]});
 const types={},weaknesses={};
 for(const set of team){
  const species=norm(set.species),entry=counts.species[species]||(counts.species[species]={count:0,sets:{}});
  const value={species:set.species,level:set.level,item:norm(set.item||''),ability:norm(set.ability),moves:set.moves.map(norm).sort(),tera_type:set.teraType,
   evs:set.evs,ivs:set.ivs,nature:set.nature||'Serious'};
  const key=JSON.stringify(value);entry.sets[key]=(entry.sets[key]||0)+1;entry.count++;
  const dex=Dex.species.get(set.species);for(const type of dex.types)types[type]=(types[type]||0)+1;
  for(const type of Dex.types.names())if(Dex.getImmunity(type,dex)&&Dex.getEffectiveness(type,dex)>0)weaknesses[type]=(weaknesses[type]||0)+1;
 }
 for(const [kind,values] of [['type_counts',types],['weakness_counts',weaknesses]])for(const [key,n] of Object.entries(values)){
  const entry=counts[kind][key]||(counts[kind][key]={});entry[n]=(entry[n]||0)+1;
 }
 counts.teams=index+1;
 if(counts.teams%10000===0){save();console.error(JSON.stringify({teams:counts.teams,target}));}
}
save();
const data={...counts,species:Object.fromEntries(Object.entries(counts.species).map(([s,e])=>[s,{count:e.count,sets:Object.entries(e.sets).map(([key,count])=>({...JSON.parse(key),count}))}]))};
fs.writeFileSync('data/sets_gen9.json.tmp',JSON.stringify(data));fs.renameSync('data/sets_gen9.json.tmp','data/sets_gen9.json');
console.log(JSON.stringify({teams:counts.teams,species:Object.keys(counts.species).length,simulator_commit:simulatorCommit,output:'data/sets_gen9.json'}));
