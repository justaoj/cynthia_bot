// Conservative legal-move support from the permitted MIT simulator's public Dex.
'use strict';
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),cp=require('node:child_process');
const root=path.resolve(__dirname,'..');
const {Dex}=require('../vendor/pokemon-showdown/dist/sim/dex');
const dex=Dex.forGen(9),species={};
for(const id of ['zoroark','zoroarkhisui']){
 const rows=dex.species.getFullLearnset(id),moves=new Set();
 for(const row of rows){
  for(const move of Object.keys(row.learnset||{}))moves.add(move);
  for(const event of row.eventData||[])for(const move of event.moves||[])moves.add(String(move).toLowerCase().replace(/[^a-z0-9]/g,''));
 }
 if(!moves.size)throw new Error('Empty legal move support for '+id);
 species[id]={moves:[...moves].sort(),inherited_learnset_records:rows.length};
}
const union=[...new Set(Object.values(species).flatMap(x=>x.moves))].sort();
const priors=JSON.parse(fs.readFileSync(path.join(root,'data/sets_gen9.json'),'utf8'));
for(const id of Object.keys(species))for(const set of priors.species[id].sets)for(const move of set.moves){
 if(!union.includes(move))throw new Error('Empirical Illusion move missing from conservative legal union: '+move);
}
const digest=file=>crypto.createHash('sha256').update(fs.readFileSync(path.join(root,file))).digest('hex');
const record={semantics:'Conservative union across all available generations, pre-evolutions, both Illusion forms and event moves. Historical sources are deliberately included, making exclusion stricter than current-generation legality. Copied/borrowed moves must still be excluded by the observer.',simulator_commit:cp.execFileSync('git',['rev-parse','HEAD'],{cwd:path.join(root,'vendor/pokemon-showdown'),encoding:'utf8'}).trim(),source_hashes:Object.fromEntries(['vendor/pokemon-showdown/data/learnsets.ts','vendor/pokemon-showdown/data/pokedex.ts','scripts/export_illusion_moves.cjs'].map(p=>[p,digest(p)])),species,union,empirical_illusion_moves_covered:true};
fs.writeFileSync(path.join(root,'data/illusion_legal_moves_gen9.json'),JSON.stringify(record,null,2)+'\n');
console.log(JSON.stringify({species_counts:Object.fromEntries(Object.entries(species).map(([k,v])=>[k,v.moves.length])),union:union.length,shadowball:union.includes('shadowball'),revivalblessing:union.includes('revivalblessing')}));
