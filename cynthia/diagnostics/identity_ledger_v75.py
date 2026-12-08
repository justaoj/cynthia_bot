"""Independent append-only public identity/Tera provenance, diagnostic only.

Displayed names are not identity proofs. Each entry receives a new episode even
when its nickname/species repeats. Explicit replacements stay within that entry;
no inference is copied backwards from a later appearance. This module neither
samples teams nor converts engine states and consumes no private requests/truth.
"""
from dataclasses import asdict,dataclass
import re

@dataclass(frozen=True)
class PublicFact:
    line_number:int
    kind:str
    side:str
    episode:int|None
    value:str
    actor:str
    called_or_modified:bool=False


def side_of(actor):
    match=re.match(r'^(p[12])[a-z]?:',actor)
    return match.group(1) if match else None


class PublicIdentityLedger:
    def __init__(self):
        self._facts=[];self._active={};self._serial=0;self._line=0;self._issues=[]

    @property
    def facts(self):return tuple(self._facts)

    @property
    def issues(self):return tuple(self._issues)

    def feed(self,public_log):
        if not isinstance(public_log,str):raise TypeError('Only public protocol text is accepted')
        for line in public_log.splitlines():self.line(line)
        return self

    def line(self,line):
        self._line+=1;parts=line.split('|')
        if len(parts)<3:return
        kind=parts[1]
        if kind not in {'switch','drag','replace','detailschange','-formechange','-terastallize','-transform','move','faint'}:return
        actor=parts[2];side=side_of(actor)
        if side is None:return
        episode=self._active.get(side)
        if kind in {'switch','drag'}:
            if len(parts)<4:return
            self._serial+=1;episode=self._serial;self._active[side]=episode
            value=parts[3].split(',')[0].strip();fact_kind='entry'
        elif kind in {'replace','detailschange','-formechange'}:
            if len(parts)<4:return
            value=parts[3].split(',')[0].strip();fact_kind={'replace':'public_replacement','detailschange':'details_change','-formechange':'form_change'}[kind]
        elif kind=='-terastallize':
            if len(parts)<4:return
            value=parts[3];fact_kind='tera_cast'
        elif kind=='-transform':
            value=parts[3] if len(parts)>3 else '';fact_kind='transform'
        elif kind=='move':
            if len(parts)<4:return
            value=parts[3];fact_kind='move'
        else:
            # Illusion can be revealed after the faint line. Keep that entry
            # available until the next switch instead of losing the binding.
            value='';fact_kind='faint'
        if episode is None:self._issues.append((self._line,fact_kind,'no_observed_entry'))
        self._facts.append(PublicFact(self._line,fact_kind,side,episode,value,actor,kind=='move' and any(p.startswith('[from]') for p in parts[4:])))

    def tera_history(self):
        result=[]
        for cast in self._facts:
            if cast.kind!='tera_cast':continue
            related=[f for f in self._facts if f.side==cast.side and f.episode==cast.episode] if cast.episode is not None else []
            entry=next((f for f in related if f.kind=='entry'),None)
            result.append({'side':cast.side,'episode':cast.episode,'cast_line':cast.line_number,'tera_type':cast.value,'entry_line':entry.line_number if entry else None,'displayed_species_at_entry':entry.value if entry else None,'public_replacements':[asdict(f) for f in related if f.kind=='public_replacement'],'moves_in_that_entry':[asdict(f) for f in related if f.kind=='move'],'transform_or_form_change_observed':any(f.kind in {'transform','form_change','details_change'} for f in related),'identity_claim':'Unresolved; displayed species alone is not proof'})
        return result
