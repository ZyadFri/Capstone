"""Personal recency-weighted contextual bandits and isolated experiments.

Three ridge heads learn quality, speed (conditional on success), and completion
probability. Missing ratings never become quality labels. Only chosen agents
are updated. Durable observations rebuild policy state without mutable writes.
"""
import math
import random
from collections import defaultdict
from uuid import uuid4

import numpy as np

from app.db.models import LearningObservation

DIM = 5
ALPHA = 0.22
HISTORY_LIMIT = 2000
HALF_LIFE = 100
POLICY_VERSION = "component-linucb-v2"
SPEED_SCALE_SECONDS = 10.0


def weights(prefs):
    q = float(prefs["quality_weight"]) / 100
    s = float(prefs["speed_weight"]) / 100
    return ((1 - s) * q, (1 - s) * (1 - q), s)


def clip(value):
    return min(1.0, max(0.0, float(value)))


def features(prefs, request_length):
    return [1.0, prefs["quality_weight"] / 100, prefs["speed_weight"] / 100,
            math.log1p(prefs["max_credits"]) / math.log(201),
            math.log1p(min(10000, max(0, request_length))) / math.log(10001)]


def cost_efficiency(price, budget):
    # Listed prices prevent free trials from distorting paid-run recommendations.
    return clip(1 - price / max(0.1, budget))


def speed_efficiency(seconds):
    return 1 / (1 + max(0, seconds) / SPEED_SCALE_SECONDS)


def weighted(components, prefs):
    return float(sum(w * v for w, v in zip(weights(prefs), components)))


def prior_components(agent):
    return {"quality": agent["quality_estimate"],
            "speed": speed_efficiency(agent["latency_seconds"]), "reliability": 1.0}


def prior(agent, prefs):
    return weighted((agent["quality_estimate"], cost_efficiency(agent["credit_cost"], prefs["max_credits"]),
                     speed_efficiency(agent["latency_seconds"])), prefs)


class LinUCB:
    """Ridge residual model; the ridge prior is never discounted.

    The exploration term is a ranking heuristic, not a calibrated confidence
    interval. Decay restores uncertainty as evidence becomes stale.
    """
    def __init__(self, alpha=ALPHA):
        self.alpha = alpha
        self.arms = {}

    def _arm(self, key):
        if key not in self.arms:
            self.arms[key] = [np.eye(DIM), np.zeros(DIM), 0, 0.0]
        return self.arms[key]

    def update(self, key, x, reward, initial):
        arm = self._arm(key)
        v = np.asarray(x, dtype=float)
        arm[0] += np.outer(v, v)
        arm[1] += v * (reward - initial)
        arm[2] += 1
        arm[3] += 1

    def discount(self, capability, factor):
        for key, arm in self.arms.items():
            if key[0] == capability:
                arm[0] = np.eye(DIM) + factor * (arm[0] - np.eye(DIM))
                arm[1] *= factor
                arm[3] *= factor

    def predict(self, key, x, initial):
        a, b, n, _ = self._arm(key)
        v = np.asarray(x, dtype=float)
        solved = np.linalg.solve(a, np.column_stack((b, v)))
        mean = clip(initial + v @ solved[:, 0])
        bonus = float(self.alpha * math.sqrt(max(0, v @ solved[:, 1])))
        return mean, bonus, n


class ComponentPolicy:
    def __init__(self, alpha=ALPHA, half_life=HALF_LIFE):
        self.alpha = alpha
        self.half_life = half_life
        self.heads = {name: LinUCB(alpha) for name in ("quality", "speed", "reliability")}

    def observe(self, key, x, initial, success, quality=None, speed=None):
        # Age all arms of this capability, including ones not selected.
        # Unrelated capabilities cannot erase evidence.
        factor = 0.5 ** (1 / self.half_life) if self.half_life else 1.0
        for head in self.heads.values():
            head.discount(key[0], factor)
        self.heads["reliability"].update(key, x, float(success), initial["reliability"])
        if success:
            if quality is not None:
                self.heads["quality"].update(key, x, quality, initial["quality"])
            if speed is not None:
                self.heads["speed"].update(key, x, speed, initial["speed"])

    def predict(self, key, x, agent, prefs):
        initial = prior_components(agent)
        estimates = {name: head.predict(key, x, initial[name]) for name, head in self.heads.items()}
        q, c, s = weights(prefs)
        cost = cost_efficiency(agent["credit_cost"], prefs["max_credits"])
        quality, speed, reliability = (estimates[name][0] for name in ("quality", "speed", "reliability"))
        mean = reliability * (q * quality + c * cost + s * speed)
        # Propagate optimistic component estimates, keeping scores bounded.
        upper = clip(reliability + estimates["reliability"][1]) * (
            q * clip(quality + estimates["quality"][1]) + c * cost +
            s * clip(speed + estimates["speed"][1]))
        return {"estimated_reward": mean, "exploration_bonus": max(0, upper - mean),
                "score": upper, "observations": estimates["reliability"][2],
                "effective_observations": self.heads["reliability"]._arm(key)[3],
                "components": {"quality": quality, "cost": cost, "speed": speed, "reliability": reliability},
                "signals": {name: estimate[2] for name, estimate in estimates.items()}}


def recent(db, user_id):
    return list(reversed(db.query(LearningObservation).filter_by(user_id=user_id)
                         .order_by(LearningObservation.created_at.desc(), LearningObservation.id.desc())
                         .limit(HISTORY_LIMIT).all()))


def observed_reward(row):
    if row.outcome == "failed":
        return 0.0
    if row.rating is None:
        return None
    prefs = row.context["preferences"]
    return weighted(((row.rating - 1) / 4, cost_efficiency(row.price_units / 10, prefs["max_credits"]),
                     speed_efficiency(row.elapsed_ms / 1000)), prefs)


def _saved_prior(row):
    if "prior_components" in row.context:
        return row.context["prior_components"]
    # V1 stored only a scalar prior. Reuse catalog component priors for those
    # records without rewriting the user's existing data.
    from app.services.agent_orchestrator import AGENTS
    agent = AGENTS.get(row.agent_id)
    return {"quality": agent.quality if agent else 0.5,
            "speed": speed_efficiency(agent.latency_seconds) if agent else 0.5, "reliability": 1.0}


def fit(rows, alpha=ALPHA, half_life=HALF_LIFE):
    policy = ComponentPolicy(alpha, half_life)
    for row in rows:
        policy.observe((row.capability, row.agent_id), row.context["features"], _saved_prior(row),
                       row.outcome == "success", (row.rating - 1) / 4 if row.rating is not None else None,
                       speed_efficiency(row.elapsed_ms / 1000))
    return policy


def adaptive_rank(candidates, task, prefs, request_length, policy):
    x = features(prefs, request_length)
    capability = task["capability"]
    for i, agent in enumerate(candidates):
        estimate = policy.predict((capability, agent["id"]), x, agent, prefs)
        agent["learning"] = {**estimate, "static_rank": i + 1, "policy_version": POLICY_VERSION,
                             "half_life": policy.half_life}
    active = (prefs.get("ranking_mode") == "adaptive" and len(candidates) > 1 and
              any(a["learning"]["observations"] for a in candidates))
    if active:
        # Sort before rounding to avoid spurious ties.
        candidates.sort(key=lambda a: (-a["learning"]["score"], a["learning"]["static_rank"]))
    for agent in candidates:
        info = agent["learning"]
        info["active"] = bool(active)
        if active:
            info["reason"] = "exploration" if not info["observations"] else "learned"
            agent["selection_reason"] = (
                "Exploring an eligible agent with limited personal evidence." if not info["observations"] else
                "Ranked using your quality ratings, measured speed, reliability and recent outcomes.")
        else:
            info["reason"] = "static" if prefs.get("ranking_mode") != "adaptive" else "cold_start"
            if prefs.get("ranking_mode") == "adaptive":
                agent["selection_reason"] = "Static fallback: no observations for eligible agents yet, or only one compatible agent."
        for name in ("estimated_reward", "exploration_bonus", "score", "effective_observations"):
            info[name] = round(info[name], 4)
        info["components"] = {k: round(v, 4) for k, v in info["components"].items()}
    return candidates


def decision_snapshot(candidates, agent_id, prefs):
    """Record the recommendation at execution time, never a fake propensity.

    The user chooses the action. These logs alone cannot support unbiased
    off-policy evaluation without a randomized logging policy.
    """
    chosen = next((a for a in candidates if a["id"] == agent_id), None)
    if chosen is None:
        return None
    return {"policy_version": POLICY_VERSION, "selection_source": "user",
            "ranking_mode": prefs.get("ranking_mode", "static"),
            "recommended_agent_id": candidates[0]["id"],
            "chosen_rank": candidates.index(chosen) + 1,
            "eligible_agent_ids": [a["id"] for a in candidates], **chosen["learning"]}


def observation(user_id, execution_id, agent, task, prefs, request_length, elapsed_ms, charge, outcome, decision=None):
    public = {"quality_estimate": agent.quality, "credit_cost": agent.price_units / 10,
              "latency_seconds": agent.latency_seconds}
    saved_prefs = {k: prefs[k] for k in ("quality_weight", "speed_weight", "max_credits")}
    return LearningObservation(id=str(uuid4()), user_id=user_id, execution_id=execution_id,
        agent_id=agent.id, capability=task["capability"], elapsed_ms=max(0, int(elapsed_ms)),
        price_units=agent.price_units, charged_units=charge, outcome=outcome,
        context={"version": 2, "preferences": saved_prefs, "features": features(prefs, request_length),
                 "prior": prior(public, prefs), "prior_components": prior_components(public), "decision": decision})


def dashboard(rows):
    rewards, timeline = [], []
    agents = defaultdict(lambda: {"attempts": 0, "successes": 0, "rated": 0, "learned": 0, "elapsed": 0, "reward_sum": 0.0})
    total_reward = 0.0
    for row in rows:
        stat = agents[row.agent_id]
        stat["attempts"] += 1
        stat["successes"] += int(row.outcome == "success")
        stat["rated"] += int(row.rating is not None)
        stat["elapsed"] += row.elapsed_ms
        reward = observed_reward(row)
        if reward is not None:
            stat["learned"] += 1
            stat["reward_sum"] += reward
            rewards.append(reward)
            total_reward += reward
            timeline.append({"step": len(rewards), "reward": round(reward, 4),
                             "average": round(total_reward / len(rewards), 4),
                             "recent_average": round(sum(rewards[-20:]) / len(rewards[-20:]), 4)})
    successes = sum(r.outcome == "success" for r in rows)
    ratings = sum(r.rating is not None for r in rows)
    pending = [r for r in rows if r.outcome == "success" and r.rating is None]
    return {"attempts": len(rows), "successes": successes, "ratings": ratings, "updates": len(rewards),
            "pending_feedback": len(pending), "feedback_coverage": ratings / successes if successes else None,
            "signal_updates": {"quality": ratings, "speed": successes, "reliability": len(rows)},
            "average_reward": round(total_reward / len(rewards), 4) if rewards else None,
            "history_limit": HISTORY_LIMIT, "alpha": ALPHA, "half_life": HALF_LIFE,
            "policy_version": POLICY_VERSION, "timeline": timeline,
            "pending_runs": [{"execution_id": r.execution_id, "agent_id": r.agent_id,
                              "elapsed_ms": r.elapsed_ms, "created_at": r.created_at.isoformat()}
                             for r in reversed(pending) if r.execution_id][:10],
            "agents": [{"agent_id": aid, "attempts": s["attempts"], "successes": s["successes"],
                        "ratings": s["rated"], "updates": s["learned"],
                        "average_latency_ms": round(s["elapsed"] / s["attempts"]),
                        "success_rate": s["successes"] / s["attempts"],
                        "feedback_coverage": s["rated"] / s["successes"] if s["successes"] else None,
                        "average_reward": round(s["reward_sum"] / s["learned"], 4) if s["learned"] else None}
                       for aid, s in sorted(agents.items())]}


SYNTHETIC_AGENTS = [
    {"id": "swift", "name": "Swift Summary", "quality_estimate": .70, "credit_cost": 1.1, "latency_seconds": 2},
    {"id": "balanced", "name": "Balanced Summary", "quality_estimate": .83, "credit_cost": 1.8, "latency_seconds": 4},
    {"id": "deep", "name": "Deep Summary", "quality_estimate": .93, "credit_cost": 4.5, "latency_seconds": 12},
]


def _static_score(agent, prefs):
    def norm(field, reverse=False):
        values = [a[field] for a in SYNTHETIC_AGENTS]
        lo, hi = min(values), max(values)
        score = (agent[field] - lo) / (hi - lo) if hi > lo else 1.0
        return 1 - score if reverse and hi > lo else score
    return weighted((norm("quality_estimate"), norm("credit_cost", True), norm("latency_seconds", True)), prefs)


def _simulate_run(episodes, seed, prefs, alpha, scenario, half_life):
    # Separate RNGs keep environment noise independent of policy decisions.
    rng, random_policy = random.Random(seed), random.Random(seed + 1000003)
    policy = ComponentPolicy(alpha, half_life)
    names = ("static", "adaptive", "random", "oracle")
    cumulative = dict.fromkeys(names, 0.0)
    regret = dict.fromkeys(names, 0.0)
    selections = {a["id"]: dict.fromkeys(names[:-1], 0) for a in SYNTHETIC_AGENTS}
    static = max(SYNTHETIC_AGENTS, key=lambda a: _static_score(a, prefs))
    curve, regret_curve = [], []
    for step in range(1, episodes + 1):
        complexity = rng.random()
        x = features(prefs, int(10 + 9990 * complexity ** 4))
        expected, outcomes = {}, {}
        for i, agent in enumerate(SYNTHETIC_AGENTS):
            quality = [.91 - .68 * complexity, .77 + .08 * complexity, .67 + .30 * complexity][i]
            latency = [.8 + 2 * complexity, 2 + 3 * complexity, 5 + 6 * complexity][i]
            failure = [.03 + .10 * complexity, .03, .05][i]
            if scenario == "drift" and step > episodes // 2:
                quality = [.88 - .15 * complexity, .38 + .08 * complexity, .67 + .30 * complexity][i]
                latency = [1 + complexity, 10 + 3 * complexity, 5 + 6 * complexity][i]
                failure = [.02, .30, .05][i]
            speed = speed_efficiency(latency)
            expected[agent["id"]] = (1 - failure) * weighted(
                (quality, cost_efficiency(agent["credit_cost"], prefs["max_credits"]), speed), prefs)
            success = rng.random() >= failure
            # Stochastic 1–5 ratings have exactly this expected normalized quality.
            scaled = quality * 4
            rating_quality = (math.floor(scaled) + int(rng.random() < scaled % 1)) / 4
            noise = min(.03, speed, 1 - speed)
            outcomes[agent["id"]] = (success, rating_quality, speed + rng.uniform(-noise, noise))
        estimates = {a["id"]: policy.predict(("summarize", a["id"]), x, a, prefs) for a in SYNTHETIC_AGENTS}
        # Same cold-start rule as production.
        adaptive = (max(SYNTHETIC_AGENTS, key=lambda a: (estimates[a["id"]]["score"], _static_score(a, prefs)))
                    if step > 1 else static)
        selected = {"static": static, "adaptive": adaptive, "random": random_policy.choice(SYNTHETIC_AGENTS)}
        oracle = max(expected.values())
        for name, agent in selected.items():
            value = expected[agent["id"]]
            cumulative[name] += value
            regret[name] += max(0.0, oracle - value)
            selections[agent["id"]][name] += 1
        cumulative["oracle"] += oracle
        success, quality, speed = outcomes[adaptive["id"]]
        policy.observe(("summarize", adaptive["id"]), x, prior_components(adaptive), success, quality, speed)
        if step == 1 or step == episodes or step % max(1, episodes // 100) == 0:
            curve.append({"episode": step, **{k: v / step for k, v in cumulative.items()}})
            regret_curve.append({"episode": step, **regret})
    return {"seed": seed, "curve": curve, "regret_curve": regret_curve, "final": curve[-1],
            "regret": regret, "selections": selections}


def simulate(episodes, seed, quality_weight, speed_weight, alpha, runs=5, scenario="stationary", half_life=HALF_LIFE):
    """Paired independent-seed benchmark using the production learner.

    Metrics use expected rewards of selected actions, not a hindsight oracle
    that knows random failures. Pseudo-regret is consequently nonnegative.
    Learning sees only noisy outcomes of its chosen action.
    """
    prefs = {"quality_weight": quality_weight, "speed_weight": speed_weight, "max_credits": 5}
    results = [_simulate_run(episodes, seed + i, prefs, alpha, scenario, half_life) for i in range(runs)]
    names = ("static", "adaptive", "random", "oracle")

    def aggregate(field):
        return [{"episode": point["episode"],
                 **{name: round(sum(r[field][i][name] for r in results) / runs, 6) for name in names}}
                for i, point in enumerate(results[0][field])]

    curve, regret_curve = aggregate("curve"), aggregate("regret_curve")
    differences = [r["final"]["adaptive"] - r["final"]["static"] for r in results]
    interval = None
    if runs > 1:
        # Student-t paired interval across independent seeds (df = runs - 1).
        critical = {1: 12.706, 2: 4.303, 3: 3.182, 4: 2.776, 5: 2.571, 6: 2.447, 7: 2.365, 8: 2.306, 9: 2.262}[runs - 1]
        mean = float(np.mean(differences))
        margin = critical * float(np.std(differences, ddof=1)) / math.sqrt(runs)
        interval = {"low": round(mean - margin, 6), "high": round(mean + margin, 6)}
    return {"synthetic": True, "policy_version": POLICY_VERSION, "episodes": episodes, "seed": seed,
            "alpha": alpha, "runs": runs, "scenario": scenario, "half_life": half_life,
            "change_episode": episodes // 2 + 1 if scenario == "drift" else None,
            "weights": list(weights(prefs)), "curve": curve, "regret_curve": regret_curve,
            "final": curve[-1], "regret": {name: regret_curve[-1][name] for name in names},
            "difference_ci95": interval, "win_rate": sum(d > 0 for d in differences) / runs,
            "per_run": [{"seed": r["seed"], "final": r["final"], "regret": r["regret"]} for r in results],
            "agents": [{"id": a["id"], "name": a["name"],
                        **{name: sum(r["selections"][a["id"]][name] for r in results) for name in names[:-1]}}
                       for a in SYNTHETIC_AGENTS]}
