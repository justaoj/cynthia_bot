"""Save the bot's own copy of every finished battle (wins, losses and ties) as a Showdown replay (.html) and raw log (.log).

Showdown keeps rated battles off the replay site unless a player uploads them, so the client
records the battle room's protocol itself. Chat, PMs and any |error| / |popup| text are left out.
Our own |request| lines (our team and choices, needed to rebuild positions exactly) go to a separate
<id>.requests.jsonl file and are kept out of the shareable .html/.log.
"""
import html, json, re
from datetime import datetime, timezone
from pathlib import Path

DROP = ('|request|', '|c|', '|c:|', '|pm|', '|error|', '|popup|', '|init|', '|title|',
        '|sentchoice|', '|uhtml', '|html|', '|deinit', '|noinit|', '|tempnotify', '|bigerror|')
EVENTS = set('player teamsize gametype gen tier rated rule start turn switch drag replace move faint cant upkeep win tie detailschange swap -damage -heal -sethp -status -curestatus -cureteam -boost -unboost -setboost -clearboost -clearallboost -clearnegativeboost -clearpositiveboost -invertboost -copyboost -swapboost -item -enditem -ability -endability -transform -start -end -weather -fieldstart -fieldend -sidestart -sideend -swapsideconditions -terastallize -activate -singleturn -singlemove -crit -supereffective -resisted -immune -miss -fail -notarget -prepare -mustrecharge -hitcount -nothing -block -mega -primal -burst -zpower -zbroken -dynamax -enddynamax -formechange'.split())
TEMPLATE = '''<!DOCTYPE html>
<meta charset="utf-8" />
<!-- version 1 -->
<title>{title}</title>
<div class="wrapper replay-wrapper" style="max-width:1180px;margin:0 auto">
<input type="hidden" name="replayid" value="{replay_id}" />
<div class="battle"></div><div class="battle-log"></div><div class="replay-controls"></div><div class="replay-controls-2"></div>
<h1 style="font-weight:normal;text-align:center"><strong>{fmt}</strong><br />{p1} vs. {p2}</h1>
<script type="text/plain" class="battle-log-data">{log}</script>
</div>
<script>
let daily = Math.floor(Date.now()/1000/60/60/24);document.write('<script src="https://play.pokemonshowdown.com/js/replay-embed.js?version'+daily+'"></'+'script>');
</script>
'''

def esc(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')

class ReplayLogs:
    def __init__(self, root, keep=('win', 'loss', 'tie')):
        self.root, self.keep = Path(root), set(keep)
        self.lines, self.saved, self.indexed, self.requests = {}, {}, set(), {}

    def feed(self, payload):
        parts = payload.split('\n')
        if not parts or not re.fullmatch(r'>battle-[A-Za-z0-9-]+', parts[0]):
            return
        room = parts[0][1:]
        lines = self.lines.setdefault(room, [])
        changed = False
        for line in parts[1:]:
            if line.startswith('|request|'):
                data = json.loads(line[len('|request|'):] or 'null')
                if data is not None:
                    allowed = {'active','side','rqid','forceSwitch','wait','teamPreview','noCancel','maxTeamSize'}
                    data = {key:value for key,value in data.items() if key in allowed}
                    self.requests.setdefault(room, []).append({'after_line':len(lines),'request':data})
                continue
            if not line or line.startswith(DROP):
                continue
            event = line.split('|',2)[1] if line.startswith('|') else ''
            if event == 'raw':
                # Keep only numeric rating notifications, never arbitrary HTML.
                match = re.fullmatch(r"(.*?)'s rating: ([0-9]+) .*?<strong>([0-9]+)</strong>.*", html.unescape(line[5:]))
                if not match:
                    continue
                name,before,after = match.groups()
                line = "|raw|" + html.escape(name) + "'s rating: " + before + " &rarr; <strong>" + after + "</strong>"
            elif event not in EVENTS:
                continue
            lines.append(line)
            changed = True
        if room in self.saved and changed:
            self.write(room, self.saved[room])

    def finish(self, room, result):
        if result in self.keep:
            self.saved[room] = result
            self.write(room, result)
        else:
            self.lines.pop(room, None)
            self.requests.pop(room, None)

    def write(self, room, result):
        lines = self.lines.get(room, [])
        players = {m.group(1): m.group(2) for l in lines if (m := re.match(r'\|player\|(p[12])\|([^|]+)', l))}
        fmt = next((l.split('|', 2)[2] for l in lines if l.startswith('|tier|')), 'Gen 9 Random Battle')
        replay_id = room.removeprefix('battle-')
        p1, p2 = players.get('p1', 'p1'), players.get('p2', 'p2')
        out = self.root / result
        out.mkdir(parents=True, exist_ok=True)
        log = '\n'.join(lines)
        (out / f'{replay_id}.log').write_text(log + '\n')
        with (out / f'{replay_id}.requests.jsonl').open('w') as f:
            for r in self.requests.get(room, []):
                f.write(json.dumps(r) + '\n')
        page = TEMPLATE.format(title=esc(f'{fmt} replay: {p1} vs. {p2}'), replay_id=replay_id, fmt=esc(fmt),
                               p1=esc(p1), p2=esc(p2), log=log.replace('/', '\\/'))
        (out / f'{replay_id}.html').write_text(page)
        if room not in self.indexed:
            self.indexed.add(room)
            with (self.root / 'index.jsonl').open('a') as f:
                f.write(json.dumps({'at': datetime.now(timezone.utc).isoformat(), 'battle_id': room, 'result': result,
                                    'p1': p1, 'p2': p2, 'html': str(out / f'{replay_id}.html')}) + '\n')
