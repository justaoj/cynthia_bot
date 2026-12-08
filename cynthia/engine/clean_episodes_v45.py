"""Final current appearance-family attempt: same model,corrected no-target input."""
from cynthia.battle.no_target_v45 import NoTargetMixin,NoTargetItemTracker,NoTargetPressureTracker
from .tera_episodes_v37 import TeraEpisodeTracker,TeraEpisodeFloor,episode_model,episode_inference_view

class CleanEpisodeTracker(NoTargetMixin,TeraEpisodeTracker):
 def __init__(self,side):
  super().__init__(side);self.inference=NoTargetItemTracker(side);self.no_illusion=NoTargetPressureTracker(side)
 def line(self,line):
  super().line(line)
  if line.split('|')[1:2]==['start']:self.inference=NoTargetItemTracker(self.own);self.no_illusion=NoTargetPressureTracker(self.own)

class CleanEpisodeFloor(TeraEpisodeFloor):pass
