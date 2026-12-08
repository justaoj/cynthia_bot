"""Live-target Pressure eligibility for the conditional retained-move view.

A holder already marked fainted by public protocol cannot charge Pressure for
an attack with no surviving target. Core Tracker stays source-frozen.
"""
from cynthia.battle.tracker import Tracker
from .conditional_moves_v16 import ConditionalMovesTracker,ConditionalMovesFloor


class LivePressureTracker(Tracker):
    def pressure_active(self,mon,side):
        return bool(mon and mon.hp!=0 and super().pressure_active(mon,side))


class LivePressureMovesTracker(ConditionalMovesTracker):
    def __init__(self,side):
        super().__init__(side);self.no_illusion=LivePressureTracker(side)

    def line(self,line):
        super().line(line)
        if line.split('|')[1:2]==['start']:self.no_illusion=LivePressureTracker(self.own)


class LivePressureMovesFloor(ConditionalMovesFloor):
    pass
