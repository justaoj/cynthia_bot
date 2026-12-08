"""Canonical Snow input for the unchanged native engine, isolated from parents.

Showdown emits 'Snowscape'; the native API calls this Gen9 weather 'snow'.
Normalize the final sampled frame after all public identity views are applied.
The existing damage-evidence model already abstains under any active weather.
"""
from .ability_effects_v108 import AbilityDamageFloor

def normalize_weather_frame(frame):
 return {**frame,'weather':'snow'} if frame.get('weather')=='snowscape' else frame

class SnowAbilityDamageFloor(AbilityDamageFloor):
 def build_world(self,tracker,request,seed):
  world=super().build_world(tracker,request,seed)
  world.frame=normalize_weather_frame(world.frame)
  return world
