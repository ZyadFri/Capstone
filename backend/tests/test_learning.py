from uuid import uuid4

import pytest
from app.services.learning import LinUCB, features, adaptive_rank, simulate, weights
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
    policy=LinUCB()
    cold=adaptive_rank([a.copy(),b.copy()],task,prefs,100,policy)
    assert [c["id"] for c in cold]==["a","b"] and not cold[0]["learning"]["active"]
    x=features(prefs,100)
    from app.services.learning import prior
    for _ in range(12):
        policy.update(("summarize","a"),x,0,prior(a,prefs))
        policy.update(("summarize","b"),x,1,prior(b,prefs))
    ranked=adaptive_rank([a.copy(),b.copy()],task,prefs,100,policy)
    assert [c["id"] for c in ranked]==["b","a"] and ranked[0]["learning"]["static_rank"]==2


def test_simulation_is_reproducible_and_bounded():
    a=simulate(100,42,70,20,.22)
    assert a==simulate(100,42,70,20,.22)
    assert a["synthetic"] and a["final"]["episode"]==100
    assert all(0<=a["final"][k]<=1 for k in ("adaptive","static","oracle"))
    assert sum(x["adaptive"] for x in a["agents"])==100
    assert sum(x["static"] for x in a["agents"])==100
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
    assert client.get(base+"/learning",headers=auth_headers).json()["pending_feedback"]==1
    endpoint=base+"/executions/"+runid+"/feedback"
    assert client.post(endpoint,headers=auth_headers,json={"rating":5}).status_code==200
    assert client.post(endpoint,headers=auth_headers,json={"rating":5}).status_code==200
    assert client.post(endpoint,headers=auth_headers,json={"rating":3}).status_code==409
    assert db.query(LearningObservation).count()==1
    dashboard=client.get(base+"/learning",headers=auth_headers).json()
    assert dashboard["updates"]==dashboard["ratings"]==1 and dashboard["pending_feedback"]==0
    assert dashboard["average_reward"]>0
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
    assert client.post(endpoint,headers=headers,json={"rating":5}).status_code==404
