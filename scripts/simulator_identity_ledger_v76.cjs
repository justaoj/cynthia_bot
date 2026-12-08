// Original JSON-lines interface to the permitted Showdown simulator.
'use strict';
const readline = require('node:readline');
const {Battle, extractChannelMessages} = require('../vendor/pokemon-showdown/dist/sim/battle');
require('./episode_truth_v31b.cjs').install(Battle);
require('./tera_truth_v76.cjs').install(Battle);
let battle;
function snapshot(truth = false) {
  const result = {
    turn: battle.turn, ended: battle.ended, winner: battle.winner,
    views: battle.sides.map((side, i) => ({
      request: side.activeRequest,
      log: extractChannelMessages(battle.log.join('\n'), [i + 1])[i + 1].join('\n'),
    })),
  };
  if (truth) result.fullState = battle.toJSON();
  return result;
}
async function handle(q) {
  if (q.op === 'tera_truth') return require('./tera_truth_v76.cjs').snapshot(battle);
  if (q.op === 'episode_truth') return require('./episode_truth_v31b.cjs').snapshot(battle);
  if (q.op === 'frame') return require('./audit_frame.cjs').frame(battle);
  if (q.op === 'audit') return require('./audit_frame.cjs').sample(battle,q);
  if (q.op === 'init') {
    if (battle) battle.destroy();
    battle = new Battle({formatid: 'gen9randombattle', seed: q.seed || [1,2,3,4]});
    battle.setPlayer('p1', {name: 'Cynthia 1', ...(q.p1 || {})});
    battle.setPlayer('p2', {name: 'Cynthia 2', ...(q.p2 || {})});
  } else if (q.op === 'choose') {
    if (!battle.choose(q.side, q.choice)) throw new Error('Rejected choice: ' + q.side + ' ' + q.choice);
  } else if (q.op !== 'state') {
    throw new Error('Unknown operation');
  }
  return snapshot(q.truth);
}
const input = readline.createInterface({input: process.stdin});
(async () => {
  for await (const line of input) {
    try {console.log(JSON.stringify(await handle(JSON.parse(line))));}
    catch (err) {console.log(JSON.stringify({error: String(err)}));}
  }
  if (battle) battle.destroy();
})();
