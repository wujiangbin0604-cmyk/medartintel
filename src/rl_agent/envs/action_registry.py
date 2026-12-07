from dataclasses import dataclass
from enum import IntEnum


class Action(IntEnum):
    RUN_CNN = 0
    RUN_RF = 1
    RUN_LR = 2
    ANALYZE_RR = 3
    RUN_FUSION = 4
    CHECK_QUALITY = 5
    ANALYZE_MORPHOLOGY = 6
    ACCEPT = 7
    ABSTAIN = 8


NAMES = [a.name for a in Action]
COSTS = (.08, .04, .02, .03, .12, .03, .05, 0., 0.)
DIMS = (4, 4, 4, 7, 4, 4, 4)
PREDICTORS = (0, 1, 2, 4)


@dataclass(frozen=True)
class ActionSpec:
    name: str
    cost: float
    prerequisite: int | None
    terminal: bool


REGISTRY = [ActionSpec(a.name, COSTS[a], 3 if a == 4 else None, a >= 7) for a in Action]
