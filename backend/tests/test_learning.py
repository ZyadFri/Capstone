from uuid import uuid4

import pytest
from app.services.learning import (LinUCB, ComponentPolicy, features, adaptive_rank, simulate, weights,
                                   fit, prior_components, observed_reward, dashboard, decision_snapshot)
from app.services import llm_interpreter as llm
from app.db.models import LearningObservation


def test_linucb_updates_and_uncertainty():
    prefs={"quality_weight":50,"speed_weight":30,"max_credits":10,"ranking_mode":"adaptive"}
    assert sum(weights(prefs)) == pytest.approx(1)
    x=features(prefs,100)
    p=LinUCB()
    before=p.predict("a",x,.5)
    for _ in range(8):
        p.update("a",x,.95,.5)
    mean,bonus,count=p.predict("a",x,.5)
    assert mean>before[0] and bonus<before[1] and count==8
    assert p.predict("b",x,.5)[2]==0


def test_cold_start_and_learning_reorders_only_eligible_candidates():
    prefs={"quality_weight":50,"speed_weight":30,"max_credits":10,"ranking_mode":"adaptive"}
    a={"id":"a","quality_estimate":.8,"credit_cost":1,"latency_seconds":2}
    b={"id":"b","quality_estimate":.7,"credit_cost":1,"latency_seconds":2}
    task={"capability":"summarize"}
    policy=ComponentPolicy()
    cold=adaptive_rank([a.copy(),b.copy()],task,prefs,100,policy)
    assert [c["id"] for c in cold]==["a","b"] and not cold[0]["learning"]["active"]
    x=features(prefs,100)
    for _ in range(12):
        policy.observe(("summarize","a"),x,prior_components(a),False)
        policy.observe(("summarize","b"),x,prior_components(b),True,1,1)
    ranked=adaptive_rank([a.copy(),b.copy()],task,prefs,100,policy)
    assert [c["id"] for c in ranked]==["b","a"] and ranked[0]["learning"]["static_rank"]==2


def test_simulation_is_reproducible_and_bounded():
    a=simulate(100,42,70,20,.22)
    assert a==simulate(100,42,70,20,.22)
    assert a["synthetic"] and a["final"]["episode"]==100
    assert all(0<=a["final"][k]<=1 for k in ("adaptive","static","oracle"))
    assert sum(x["adaptive"] for x in a["agents"])==100*a["runs"]
    assert sum(x["static"] for x in a["agents"])==100*a["runs"]
    assert a["final"]["oracle"]>=max(a["final"]["static"],a["final"]["adaptive"])


def test_feedback_is_persistent_idempotent_and_private(client,auth_headers,db,monkeypatch):
    monkeypatch.setattr(llm,"_request_model",lambda *args:llm.Interpretation(status="ready",summary="Summarize",question=None,
        tasks=[llm.Task(capability="summarize",objective="summarize",depends_on=None,source_text=None)],language=None,assumptions=[]))
    base="/api/marketplace"
    assert client.get(base+"/learning",headers=auth_headers).json()["updates"]==0
    created=client.post(base+"/discoveries",headers=auth_headers,json={"request":"Summarize a text","preferences":{"input_type":"text","ranking_mode":"adaptive"}})
    assert created.status_code==201,created.text
    path=base+"/discoveries/"+created.json()["id"]
    confirmed=client.post(path+"/confirm",headers=auth_headers)
    assert confirmed.status_code==200
    assert confirmed.json()["preferences"]["ranking_mode"]=="adaptive"
    body={"task_id":"task-1","agent_id":"compact-summary","mode":"trial","request_key":str(uuid4()),
          "text":"This is a sufficiently meaningful source sentence about learning from feedback."}
    run=client.post(path+"/execute",headers=auth_headers,data=body)
    assert run.status_code==201,run.text
    runid=run.json()["id"]
    assert run.json()["learning"]["rating"] is None
    decision = run.json()["learning"]["decision"]
    assert decision["selection_source"] == "user"
    assert body["agent_id"] in decision["eligible_agent_ids"]
    assert "propensity" not in decision
    before_rating = client.get(base+"/learning",headers=auth_headers).json()
    assert before_rating["signal_updates"] == {"quality":0,"speed":1,"reliability":1}
    assert before_rating["pending_runs"][0]["execution_id"] == runid
    assert client.get(base+"/learning",headers=auth_headers).json()["pending_feedback"]==1
    endpoint=base+"/executions/"+runid+"/feedback"
    assert client.post(endpoint,headers=auth_headers,json={"rating":5}).status_code==200
    assert client.post(endpoint,headers=auth_headers,json={"rating":5}).status_code==200
    assert client.post(endpoint,headers=auth_headers,json={"rating":3}).status_code==409
    assert client.post(endpoint,headers=auth_headers,json={"rating":True}).status_code==422
    assert db.query(LearningObservation).count()==1
    dashboard=client.get(base+"/learning",headers=auth_headers).json()
    assert dashboard["updates"]==dashboard["ratings"]==1 and dashboard["pending_feedback"]==0
    assert dashboard["average_reward"]>0
    assert dashboard["signal_updates"] == {"quality":1,"speed":1,"reliability":1}
    assert dashboard["pending_runs"] == []
    assert client.get(base+"/executions/"+runid,headers=auth_headers).json()["learning"]["decision"] == decision
    simulation=client.post(base+"/learning/simulate",headers=auth_headers,json={"episodes":50})
    assert simulation.status_code==200 and simulation.json()["synthetic"]
    assert client.get(base+"/learning",headers=auth_headers).json()["updates"]==1
    assert client.get(base+"/learning").status_code in (401,403)
    from app.db.models import User
    from app.core.security import create_access_token,hash_password
    other=User(email="other-learning@example.com",full_name="Other",hashed_password=hash_password("password123"))
    db.add(other);db.commit()
    headers={"Authorization":"Bearer "+create_access_token({"sub":str(other.id)})}
    assert client.get(base+"/learning",headers=headers).json()["attempts"]==0
    assert client.get(base+"/learning",headers=headers).json()["pending_runs"]==[]
    assert client.post(endpoint,headers=headers,json={"rating":5}).status_code==404


PREFS = {"quality_weight":70,"speed_weight":15,"max_credits":10,"ranking_mode":"adaptive"}
AGENT = {"id":"compact-summary","quality_estimate":.7,"credit_cost":1,"latency_seconds":2}


def learning_row(rating=None, outcome="success", capability="summarize"):
    from datetime import datetime
    return LearningObservation(id=str(uuid4()), user_id=1, execution_id=str(uuid4()),
        agent_id=AGENT["id"], capability=capability, elapsed_ms=1000, price_units=10, charged_units=0,
        outcome=outcome, rating=rating, created_at=datetime(2026,1,1),
        context={"preferences":PREFS.copy(),"features":features(PREFS,100),
                 "prior_components":prior_components(AGENT),"prior":.7})


def test_unrated_success_learns_speed_and_reliability_without_inventing_quality():
    row=learning_row()
    estimate=fit([row]).predict(("summarize",AGENT["id"]),features(PREFS,100),AGENT,PREFS)
    assert estimate["signals"]=={"quality":0,"speed":1,"reliability":1}
    assert estimate["components"]["quality"]==pytest.approx(AGENT["quality_estimate"])
    assert estimate["components"]["speed"]>prior_components(AGENT)["speed"]
    assert observed_reward(row) is None
    assert dashboard([row])["updates"]==0
    ranked=adaptive_rank([AGENT.copy(),{**AGENT,"id":"other"}],{"capability":"summarize"},PREFS,100,fit([row]))
    assert ranked[0]["learning"]["active"]


def test_failed_attempt_only_updates_reliability_and_zeroes_observed_reward():
    row=learning_row(outcome="failed")
    estimate=fit([row]).predict(("summarize",AGENT["id"]),features(PREFS,100),AGENT,PREFS)
    assert estimate["signals"]=={"quality":0,"speed":0,"reliability":1}
    assert estimate["components"]["reliability"]<.5
    assert observed_reward(row)==0


def test_feedback_rebuild_does_not_duplicate_telemetry_and_legacy_rows_work():
    row=learning_row()
    del row.context["prior_components"]  # Existing v1 database rows.
    policy=fit([row])
    row.rating=5
    updated=fit([row])
    key=("summarize",AGENT["id"])
    x=features(PREFS,100)
    before=policy.predict(key,x,AGENT,PREFS)
    after=updated.predict(key,x,AGENT,PREFS)
    assert after["signals"]=={"quality":1,"speed":1,"reliability":1}
    assert after["components"]["quality"]>before["components"]["quality"]
    assert after==fit([row]).predict(key,x,AGENT,PREFS)


def test_component_feedback_transfers_when_reward_preferences_change():
    policy=ComponentPolicy(alpha=0,half_life=0)
    # Only speed mattered when rated; quality must still be learned independently.
    old={**PREFS,"speed_weight":100}
    for _ in range(40):
        policy.observe(("summarize","good"),features(old,100),prior_components(AGENT),True,1,.2)
        policy.observe(("summarize","fast"),features(old,100),prior_components(AGENT),True,0,1)
    candidates=[{**AGENT,"id":"fast"},{**AGENT,"id":"good"}]
    quality_prefs={**PREFS,"quality_weight":100,"speed_weight":0}
    quality=adaptive_rank([a.copy() for a in candidates],{"capability":"summarize"},quality_prefs,100,policy)
    speed=adaptive_rank([a.copy() for a in candidates],{"capability":"summarize"},old,100,policy)
    assert quality[0]["id"]=="good"
    assert speed[0]["id"]=="fast"


def test_recency_adapts_to_reversal_and_does_not_age_unrelated_capabilities():
    decayed,all_history=ComponentPolicy(0,10),ComponentPolicy(0,0)
    key=("summarize",AGENT["id"])
    x=features(PREFS,100)
    for p in (decayed,all_history):
        for _ in range(80):
            p.observe(key,x,prior_components(AGENT),True,1,1)
        for _ in range(20):
            p.observe(key,x,prior_components(AGENT),True,0,.1)
    new=decayed.predict(key,x,AGENT,PREFS)
    old=all_history.predict(key,x,AGENT,PREFS)
    assert new["components"]["quality"]<.3
    assert old["components"]["quality"]>.7
    assert new["effective_observations"]<old["effective_observations"]
    for _ in range(50):
        decayed.observe(("translate","translator"),x,prior_components(AGENT),False)
    assert decayed.predict(key,x,AGENT,PREFS)==new


def test_static_single_candidate_and_unrelated_feedback_preserve_fallback():
    policy=fit([learning_row(rating=5,capability="translate")])
    candidates=[AGENT.copy(),{**AGENT,"id":"other"}]
    task={"capability":"summarize"}
    assert not adaptive_rank(candidates,task,PREFS,100,policy)[0]["learning"]["active"]
    policy=fit([learning_row(rating=1)])
    static=adaptive_rank([a.copy() for a in candidates],task,{**PREFS,"ranking_mode":"static"},100,policy)
    assert [a["id"] for a in static]==[a["id"] for a in candidates]
    assert not static[0]["learning"]["active"]
    only=adaptive_rank([AGENT.copy()],task,PREFS,100,policy)
    assert not only[0]["learning"]["active"]
    snapshot=decision_snapshot(static,AGENT["id"],PREFS)
    assert snapshot["chosen_rank"]==1


@pytest.mark.parametrize("scenario",["stationary","drift"])
def test_repeated_benchmark_regret_aggregation_and_shared_environment(scenario):
    result=simulate(100,4,70,15,.22,runs=3,scenario=scenario)
    assert result["change_episode"]==(51 if scenario=="drift" else None)
    assert [r["seed"] for r in result["per_run"]]==[4,5,6]
    for name in ("adaptive","static","random"):
        assert sum(a[name] for a in result["agents"])==300
        assert result["final"][name]==pytest.approx(sum(r["final"][name] for r in result["per_run"])/3,abs=1e-6)
        points=[p[name] for p in result["regret_curve"]]
        assert all(b>=a for a,b in zip(points,points[1:]))
        assert result["regret"][name]==pytest.approx(100*(result["final"]["oracle"]-result["final"][name]),abs=.0002)
    difference=result["final"]["adaptive"]-result["final"]["static"]
    assert result["difference_ci95"]["low"]<=difference<=result["difference_ci95"]["high"]
    changed=simulate(100,4,70,15,.8,runs=3,scenario=scenario,half_life=0)
    for name in ("static","random","oracle"):
        assert changed["final"][name]==result["final"][name]
    single=simulate(50,4,70,15,.22,runs=1)
    assert single["difference_ci95"] is None


@pytest.mark.parametrize("body",[{"runs":0},{"runs":11},{"scenario":"unknown"},{"half_life":-1},{"half_life":2001}])
def test_simulation_rejects_invalid_controls(client,auth_headers,body):
    assert client.post("/api/marketplace/learning/simulate",headers=auth_headers,json=body).status_code==422
