"""Read the plaintext battle log from a saved Showdown HTML replay."""
from html.parser import HTMLParser
from pathlib import Path

class ReplayParser(HTMLParser):
 def __init__(self):super().__init__(convert_charrefs=False);self.inside=False;self.parts=[]
 def handle_starttag(self,tag,attrs):
  d=dict(attrs)
  if tag=='script' and d.get('type')=='text/plain' and 'battle-log-data' in d.get('class','').split():self.inside=True
 def handle_endtag(self,tag):
  if tag=='script':self.inside=False
 def handle_data(self,text):
  if self.inside:self.parts.append(text)
 def handle_entityref(self,name):
  if self.inside:self.parts.append('&'+name+';')

def extract(path):
 text=Path(path).read_text();p=ReplayParser();p.feed(text)
 if not p.parts:raise ValueError('No plaintext replay log')
 return ''.join(p.parts).replace('\\/','/')
