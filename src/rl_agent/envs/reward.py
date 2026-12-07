from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class RewardConfig:
    correct: float = 1.
    incorrect: float = 2.
    abstention: float = .3
    cost_lambda: float = 1.

    def __post_init__(self):
        if min(asdict(self).values()) < 0:
            raise ValueError("Reward magnitudes must be nonnegative")

    def terminal(self, prediction, label, accepted):
        return (self.correct if prediction == label else -self.incorrect) if accepted else -self.abstention
