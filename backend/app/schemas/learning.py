"""Learning API contracts; simulation changes never modify personal policy state."""
from typing import Literal

from pydantic import BaseModel, Field


class RatingInput(BaseModel):
    rating: int = Field(ge=1, le=5, strict=True)


class SimulationInput(BaseModel):
    episodes: int = Field(default=500, ge=50, le=2000)
    seed: int = Field(default=42, ge=0, le=1000000)
    quality_weight: int = Field(default=50, ge=0, le=100)
    speed_weight: int = Field(default=30, ge=0, le=100)
    alpha: float = Field(default=0.22, ge=0, le=1, allow_inf_nan=False)
    runs: int = Field(default=5, ge=1, le=10, description="Independent seeds starting at seed.")
    scenario: Literal["stationary", "drift"] = "stationary"
    half_life: int = Field(default=100, ge=0, le=2000,
                           description="Comparable attempts to halve evidence weight; 0 disables forgetting.")


class PolicyValues(BaseModel):
    static: float
    adaptive: float
    random: float
    oracle: float


class SimulationPoint(PolicyValues):
    episode: int


class Interval(BaseModel):
    low: float
    high: float


class SimulationAgent(BaseModel):
    id: str
    name: str
    static: int
    adaptive: int
    random: int


class SimulationRun(BaseModel):
    seed: int
    final: SimulationPoint
    regret: PolicyValues


class SimulationResult(BaseModel):
    synthetic: Literal[True]
    policy_version: str
    episodes: int
    seed: int
    alpha: float
    runs: int
    scenario: Literal["stationary", "drift"]
    half_life: int
    change_episode: int | None
    weights: list[float]
    curve: list[SimulationPoint]
    regret_curve: list[SimulationPoint]
    final: SimulationPoint
    regret: PolicyValues
    difference_ci95: Interval | None
    win_rate: float
    per_run: list[SimulationRun]
    agents: list[SimulationAgent]


class SignalCounts(BaseModel):
    quality: int
    speed: int
    reliability: int


class LearningPoint(BaseModel):
    step: int
    reward: float
    average: float
    recent_average: float


class PendingRun(BaseModel):
    execution_id: str
    agent_id: str
    elapsed_ms: int
    created_at: str


class AgentPerformance(BaseModel):
    agent_id: str
    attempts: int
    successes: int
    ratings: int
    updates: int
    average_latency_ms: int
    success_rate: float
    feedback_coverage: float | None
    average_reward: float | None


class LearningDashboard(BaseModel):
    attempts: int
    successes: int
    ratings: int
    updates: int = Field(description="Complete observed rewards: rated successes and recorded failures.")
    pending_feedback: int
    feedback_coverage: float | None
    signal_updates: SignalCounts
    average_reward: float | None
    history_limit: int
    alpha: float
    half_life: int
    policy_version: str
    timeline: list[LearningPoint]
    pending_runs: list[PendingRun]
    agents: list[AgentPerformance]
