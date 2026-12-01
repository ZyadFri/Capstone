"""Personal contextual-bandit ranking and isolated, reproducible experiments.

LinUCB is disjoint by (capability, agent); ridge regression learns the residual
over a fixed catalog prior. Only actual chosen-arm feedback is used online.
Observations are the durable policy state; rebuild sufficient statistics from
the latest bounded history to avoid concurrent mutable-model writes.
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
SPEED_SCALE_SECONDS = 10.0


def weights(prefs):
    q = float(prefs["quality_weight"]) / 100
    s = float(prefs["speed_weight"]) / 100
    return ((1-s)*q, (1-s)*(1-q), s)


def clip(value):
    return min(1.0, max(0.0, float(value)))


def features(prefs, request_length):
    return [1.0, prefs["quality_weight"]/100, prefs["speed_weight"]/100,
            math.log1p(prefs["max_credits"])/math.log(201),
            math.log1p(min(10000, max(0, request_length)))/math.log(10001)]


def cost_efficiency(price, budget):
    # Use listed price even for trials, so promotions do not distort the policy.
    return clip(1-price/max(0.1, budget))


def speed_efficiency(seconds):
    return 1/(1+max(0, seconds)/SPEED_SCALE_SECONDS)


def weighted(components, prefs):
    return float(sum(w*v for w,v in zip(weights(prefs), components)))


def prior(agent, prefs):
    return weighted((agent["quality_estimate"], cost_efficiency(agent["credit_cost"], prefs["max_credits"]),
                     speed_efficiency(agent["latency_seconds"])), prefs)


class LinUCB:
    def __init__(self, alpha=ALPHA):
        self.alpha = alpha
        self.arms = {}

    def _arm(self, key):
        if key not in self.arms:
            self.arms[key] = [np.eye(DIM), np.zeros(DIM), 0]
        return self.arms[key]

    def update(self, key, x, reward, initial):
        a,b,n = self._arm(key)
        v = np.asarray(x, dtype=float)
        a += np.outer(v,v)
        b += v*(reward-initial)
        self.arms[key][2] = n+1

    def predict(self, key, x, initial):
        a,b,n = self._arm(key)
        v = np.asarray(x, dtype=float)
        mean = clip(initial + v @ np.linalg.solve(a,b))
        bonus = float(self.alpha * math.sqrt(max(0, v @ np.linalg.solve(a,v))))
        return mean, bonus, n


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
    return weighted(((row.rating-1)/4, cost_efficiency(row.price_units/10, prefs["max_credits"]),
                     speed_efficiency(row.elapsed_ms/1000)), prefs)


def fit(rows):
    policy = LinUCB()
    for row in rows:
        reward = observed_reward(row)
        if reward is not None:
            policy.update((row.capability,row.agent_id), row.context["features"], reward, row.context["prior"])
    return policy


def adaptive_rank(candidates, task, prefs, request_length, policy):
    x = features(prefs, request_length)
    capability = task["capability"]
    has_evidence = any(key[0] == capability and arm[2] for key,arm in policy.arms.items())
    adaptive = prefs.get("ranking_mode") == "adaptive"
    for i, a in enumerate(candidates):
        mean, bonus, count = policy.predict((capability,a["id"]), x, prior(a,prefs))
        a["learning"] = {"static_rank":i+1,"estimated_reward":round(mean,4),"exploration_bonus":round(bonus,4),
                         "observations":count,"active":bool(adaptive and has_evidence and len(candidates)>1)}
    if adaptive and has_evidence and len(candidates)>1:
        candidates.sort(key=lambda a:(-(a["learning"]["estimated_reward"]+a["learning"]["exploration_bonus"]),
                                      a["learning"]["static_rank"]))
        for a in candidates:
            a["selection_reason"] = "LinUCB reward estimate + exploration bonus, based on your observed feedback. Eligible for the confirmed task and budget."
    elif adaptive:
        for a in candidates:
            a["selection_reason"] = "Static fallback: no feedback for this capability yet, or only one compatible agent."
    return candidates


def observation(user_id, execution_id, agent, task, prefs, request_length, elapsed_ms, charge, outcome):
    public = {"quality_estimate":agent.quality, "credit_cost":agent.price_units/10,
              "latency_seconds":agent.latency_seconds}
    saved_prefs = {k:prefs[k] for k in ("quality_weight","speed_weight","max_credits")}
    return LearningObservation(id=str(uuid4()), user_id=user_id, execution_id=execution_id,
        agent_id=agent.id, capability=task["capability"], elapsed_ms=max(0,int(elapsed_ms)),
        price_units=agent.price_units, charged_units=charge, outcome=outcome,
        context={"preferences":saved_prefs,"features":features(prefs,request_length),
                 "prior":prior(public,prefs)})


def dashboard(rows):
    rewards = []
    timeline = []
    agents = defaultdict(lambda:{"attempts":0,"successes":0,"rated":0,"learned":0,"elapsed":0,"reward_sum":0.0})
    for row in rows:
        stat=agents[row.agent_id]
        stat["attempts"]+=1
        stat["successes"]+=int(row.outcome=="success")
        stat["rated"]+=int(row.rating is not None)
        stat["elapsed"]+=row.elapsed_ms
        reward=observed_reward(row)
        if reward is not None:
            stat["learned"]+=1
            stat["reward_sum"]+=reward
            rewards.append(reward)
            timeline.append({"step":len(rewards),"reward":round(reward,4),
                             "average":round(sum(rewards)/len(rewards),4)})
    return {"attempts":len(rows),"successes":sum(r.outcome=="success" for r in rows),
            "ratings":sum(r.rating is not None for r in rows),"updates":len(rewards),
            "pending_feedback":sum(r.outcome=="success" and r.rating is None for r in rows),
            "average_reward":round(sum(rewards)/len(rewards),4) if rewards else None,
            "history_limit":HISTORY_LIMIT,"alpha":ALPHA,"timeline":timeline,
            "agents":[{"agent_id":aid,"attempts":s["attempts"],"successes":s["successes"],
                       "ratings":s["rated"],"updates":s["learned"],
                       "average_latency_ms":round(s["elapsed"]/s["attempts"]),
                       "average_reward":round(s["reward_sum"]/s["learned"],4) if s["learned"] else None}
                      for aid,s in sorted(agents.items())]}


def simulate(episodes, seed, quality_weight, speed_weight, alpha):
    """Synthetic benchmark only. Both policies face identical hidden outcomes."""
    rng=random.Random(seed)
    policy=LinUCB(alpha)
    specs=[
        {"id":"swift","name":"Swift Summary","quality_estimate":.70,"credit_cost":1.1,"latency_seconds":2},
        {"id":"balanced","name":"Balanced Summary","quality_estimate":.83,"credit_cost":1.8,"latency_seconds":4},
        {"id":"deep","name":"Deep Summary","quality_estimate":.93,"credit_cost":4.5,"latency_seconds":12},
    ]
    prefs={"quality_weight":quality_weight,"speed_weight":speed_weight,"max_credits":5}
    cumulative={"static":0.0,"adaptive":0.0,"oracle":0.0}
    selections={a["id"]:{"static":0,"adaptive":0} for a in specs}
    curve=[]
    for step in range(1,episodes+1):
        complexity=rng.random()
        x=features(prefs,int(10+9990*complexity**4))
        outcomes={}
        for i,a in enumerate(specs):
            # Hidden quality changes with task length; catalog estimates are fixed.
            quality=clip([.91-.68*complexity,.77+.08*complexity,.67+.30*complexity][i]+rng.gauss(0,.045))
            latency=max(.1,[.8+2*complexity,2+3*complexity,5+6*complexity][i]+rng.gauss(0,.35))
            failed=rng.random()<[.03+.10*complexity,.03,.05][i]
            outcomes[a["id"]]=0.0 if failed else weighted((quality,cost_efficiency(a["credit_cost"],5),speed_efficiency(latency)),prefs)
        # Same static min-max scoring used in the production selector.
        def norm(v, values, reverse=False):
            lo,hi=min(values),max(values)
            s=(v-lo)/(hi-lo) if hi>lo else 1.0
            return 1-s if reverse and hi>lo else s
        def static_score(a):
            return weighted((norm(a["quality_estimate"],[b["quality_estimate"] for b in specs]),
                             norm(a["credit_cost"],[b["credit_cost"] for b in specs],True),
                             norm(a["latency_seconds"],[b["latency_seconds"] for b in specs],True)),prefs)
        static=max(specs,key=static_score)
        adaptive=max(specs,key=lambda a:sum(policy.predict(a["id"],x,prior(a,prefs))[:2]))
        for name,a in (("static",static),("adaptive",adaptive)):
            cumulative[name]+=outcomes[a["id"]]
            selections[a["id"]][name]+=1
        cumulative["oracle"]+=max(outcomes.values())
        policy.update(adaptive["id"],x,outcomes[adaptive["id"]],prior(adaptive,prefs))
        if step==1 or step==episodes or step%max(1,episodes//100)==0:
            curve.append({"episode":step,**{k:round(v/step,4) for k,v in cumulative.items()}})
    return {"synthetic":True,"episodes":episodes,"seed":seed,"alpha":alpha,
            "weights":list(weights(prefs)),"curve":curve,"final":curve[-1],
            "agents":[{"id":a["id"],"name":a["name"],**selections[a["id"]]} for a in specs]}
