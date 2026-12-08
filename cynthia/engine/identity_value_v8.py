"""Cooperate through the audited identity view and independent value selector."""
from .identity_history_v7 import IdentityBayesFloor
from .expected_value_v6 import ExpectedValueBayesFloor


class IdentityExpectedValueFloor(IdentityBayesFloor,ExpectedValueBayesFloor):
    pass
