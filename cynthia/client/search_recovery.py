"""Sanitized, nonblocking recovery of between-game search rejections."""
import asyncio
import html
import json
import os
import re
import time
from html.parser import HTMLParser


class _PlainText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in {'script', 'style'}:
            self.hidden += 1

    def handle_endtag(self, tag):
        if tag in {'script', 'style'}:
            self.hidden = max(0, self.hidden - 1)

    def handle_data(self, text):
        if not self.hidden:
            self.parts.append(text)


def plain_text(text):
    parser = _PlainText()
    parser.feed(html.unescape(text))
    return ' '.join(parser.parts)


def sanitized(text):
    # Drop whole authentication-bearing lines, including unlabelled /trn fields.
    lines = []
    for line in text.splitlines():
        if re.search(r'(?i)assertion|challstr|password|passwd|token|csrf|sessionid|/trn\b', html.unescape(line)):
            lines.append('[login-related content removed]')
        else:
            lines.append(plain_text(line))
    result = ' '.join(lines)
    for key, value in os.environ.items():
        if value and any(word in key.upper() for word in ('PASSWORD', 'TOKEN', 'ASSERTION', 'CHALLSTR')):
            result = result.replace(value, '[redacted]')
    result = re.sub(r'\b[A-Za-z0-9_+/=-]{32,}\b', '[redacted]', result)
    return ' '.join(''.join(c if c.isprintable() else ' ' for c in result).split())[:2000]


def login_failure(text):
    return bool(re.search(r'(?i)log[ -]?in|authenticat|password|assertion|challstr|not registered|invalid token|expired token', plain_text(text)))


class SearchRecoveryMixin:
    def search_event(self, **row):
        path = self.results.parent / 'telemetry' / (self.results.stem + '.server_events.jsonl')
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('a') as stream:
            stream.write(json.dumps({'at': time.time(), **row}) + '\n')

    async def queue(self):
        task = getattr(self, 'search_retry_task', None)
        if task is not None and not task.done():
            return
        await super().queue()

    async def retry_search(self, delay):
        await asyncio.sleep(delay)
        active = any(s.get('side') and not s.get('done') for s in self.rooms.values())
        if self.mode == 'ladder' and self.completed < self.games and self.ready.is_set() and not active:
            self.pending_search_retries = getattr(self, 'pending_search_retries', 0) + 1
            self.search_retry_level = getattr(self, 'search_retry_level', 0) + 1
            self.search_event(event='retrying_search', wait_seconds=delay)
            await self.send('|/search gen9randombattle')

    async def handle(self, payload):
        lines = payload.split('\n')
        room = lines[0][1:] if lines and lines[0].startswith('>') else ''
        if self.mode == 'ladder':
            # A finished battle can still carry its last server rejection.
            # Handle the boundary inside a batched win/popup message as well.
            between_games = not room.startswith('battle-') or self.rooms.get(room, {}).get('done', False)
            kept = []
            for line in lines:
                if line.startswith('|win|') or line == '|tie':
                    between_games = True
                if between_games and line.startswith(('|popup|', '|error|')):
                    text = line.split('|', 2)[2]
                    if login_failure(text):
                        raise RuntimeError('Showdown login/authentication failure; retry disabled')
                    delay = min(300, 30 * 2 ** min(getattr(self, 'search_retry_level', 0), 4))
                    self.search_event(event='outside_battle_search_rejection', server_text=sanitized(text), retry_after_seconds=delay)
                    task = getattr(self, 'search_retry_task', None)
                    if task is None or task.done():
                        self.search_retry_task = asyncio.create_task(self.retry_search(delay))
                else:
                    kept.append(line)
            payload = '\n'.join(kept)
        await super().handle(payload)
        if room.startswith('battle-') and self.rooms.get(room, {}).get('side') and not self.rooms[room].get('done'):
            self.search_retry_level = 0

    async def stop_search_retry(self):
        task = getattr(self, 'search_retry_task', None)
        if task is not None and not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
