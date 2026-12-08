"""Unselected damage prototype with public Tera-return projection corrected.

The rejected v10 remains preserved. All exclusions and soft factors are kept;
only the public state view and current-body Tera consistency are corrected.
"""
from .damage_evidence_v10 import DamageMemory,damage_likelihood
from .identity_history_v7 import inference_view
from .tera_return_v11 import correct_public_tera
from .worlds import World


class TeraSafeDamageMemory(DamageMemory):
    def start(self,tracker,request):
        super().start(inference_view(tracker),request)
        if self.pending is None:return
        try:correct_public_tera(World(self.pending['frame'],0,{}),tracker)
        except ValueError:self.pending=None
