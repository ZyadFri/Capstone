from uuid import uuid4
import pytest
from app.services.studio import dominates, topo
from fastapi import HTTPException


def node(id,agent,cap,parents=None):
    return {"id":id,"agent_id":agent,"capability":cap,"parents":parents or []}


def make(client,headers,kind,nodes,budget=10,text=None):
    return client.post("/api/studio/plans/"+kind,headers=headers,json={
        "title":"Experiment","text":text or "Research on adaptive agents improves task selection and offers valuable evidence. This second sentence discusses latency and budget constraints. The project also investigates robust workflow planning and execution.",
        "budget":budget,"nodes":nodes})


def approve(client,headers,p):
    return client.post("/api/studio/plans/"+p["id"]+"/approve",headers=headers,json={"approved":True,"expected_credits":p["total_credits"]})


def execute(client,headers,p,id):
    return client.post("/api/studio/plans/"+p["id"]+"/nodes/"+id+"/run",headers=headers)


def test_topo_and_pareto():
    assert [n["id"] for n in topo([{"id":"z","parents":["a","b"]},{"id":"b","parents":[]},{"id":"a","parents":[]}])]==["b","a","z"]
    with pytest.raises(HTTPException):
        topo([{"id":"a","parents":["b"]},{"id":"b","parents":["a"]}])
    a={"quality_estimate":.9,"credit_cost":1,"latency_seconds":2}
    b={"quality_estimate":.8,"credit_cost":1,"latency_seconds":3}
    assert dominates(a,b) and not dominates(b,a) and not dominates(a,a)


def test_workflow_real_join_and_billing(client,auth_headers):
    nodes=[node("end","text-insight","text_stats",["left","right"]),
           node("left","compact-summary","summarize",["mask"]),
           node("right","signal-summary","summarize",["mask"]),
           node("mask","data-mask","mask_text")]
    r=make(client,auth_headers,"workflow",nodes,text="Contact test@example.com for a detailed report on adaptive learning. The project compares agents for speed and quality.")
    assert r.status_code==201,r.text
    p=r.json()
    assert [n["id"] for n in p["nodes"]]==["mask","left","right","end"]
    assert p["total_credits"]==4.7 and not p["approved"]
    assert execute(client,auth_headers,p,"mask").status_code==409
    assert client.post("/api/marketplace/discoveries/"+p["id"]+"/confirm",headers=auth_headers).status_code==409
    assert approve(client,auth_headers,p).status_code==200
    assert execute(client,auth_headers,p,"end").status_code==409
    for n in ("mask","left","right","end"):
        r=execute(client,auth_headers,p,n);assert r.status_code==200,r.text;p=r.json()
    assert all(n["status"]=="completed" for n in p["nodes"])
    assert p["charged_credits"]==4.7
    assert "test@example.com" not in p["nodes"][0]["run"]["result"]["text"]
    assert p["nodes"][-1]["run"]["result"]["type"]=="report"
    again=execute(client,auth_headers,p,"end")
    assert again.status_code==200 and again.json()["charged_credits"]==4.7
    assert client.get("/api/marketplace/wallet",headers=auth_headers).json()["balance"]==195.3
    assert client.get("/api/marketplace/learning",headers=auth_headers).json()["attempts"]==4


def test_invalid_graphs_and_budget(client,auth_headers):
    for nodes in (
        [node("a","compact-summary","summarize",["b"]),node("b","signal-summary","summarize",["a"])],
        [node("a","text-insight","text_stats"),node("b","signal-summary","summarize",["a"])],
        [node("a","compact-summary","summarize"),node("a","signal-summary","summarize")],
        [node("a","compact-summary","summarize",["missing"])],
        [node("a","compact-summary","translate")]):
        assert make(client,auth_headers,"workflow",nodes).status_code==422
    assert make(client,auth_headers,"workflow",[node("a","signal-summary","summarize")],budget=1).status_code==422
    assert make(client,auth_headers,"arena",[node("a","signal-summary","summarize"),node("b","signal-summary","summarize")]).status_code==422


def test_arena_same_input_feedback_and_private(client,auth_headers,db):
    p=make(client,auth_headers,"arena",[node("a","signal-summary","summarize"),node("b","compact-summary","summarize")]).json()
    assert approve(client,auth_headers,p).status_code==200
    assert execute(client,auth_headers,p,"a").status_code==200
    p=execute(client,auth_headers,p,"b").json()
    a,b=[n["run"] for n in p["nodes"]]
    assert a["result"]["source_characters"]==b["result"]["source_characters"]
    assert a["learning"]["elapsed_ms"]>=0 and b["learning"]["elapsed_ms"]>=0
    for run,rating in [(a,5),(b,3)]:
        assert client.post("/api/marketplace/executions/"+run["id"]+"/feedback",headers=auth_headers,json={"rating":rating}).status_code==200
    assert client.get("/api/marketplace/learning",headers=auth_headers).json()["updates"]==2
    from app.db.models import User
    from app.core.security import create_access_token,hash_password
    other=User(email="studio-other@example.com",full_name="Other",hashed_password=hash_password("password123"))
    db.add(other);db.commit()
    h={"Authorization":"Bearer "+create_access_token({"sub":str(other.id)})}
    assert client.get("/api/studio/plans/"+p["id"],headers=h).status_code==404
    assert execute(client,h,p,"a").status_code==404
    assert client.get("/api/studio/plans",headers=h).json()==[]


def test_optimization_real_constraints(client,auth_headers):
    r=client.get("/api/studio/optimization?capability=summarize&budget=1.2",headers=auth_headers)
    assert r.status_code==200,r.text
    data=r.json()
    assert data["basis"]=="catalog_estimates" and data["frontier_ids"]==["compact-summary"]
    assert data["recommended_id"]=="compact-summary"
    assert client.get("/api/studio/optimization?capability=summarize&budget=.1",headers=auth_headers).json()["candidates"]==[]


def test_studio_generic_execution_cannot_override_node_or_input(client,auth_headers):
    p=make(client,auth_headers,"workflow",[node("x","compact-summary","summarize")],
           text="The approved source contains the original research context and an important explanation of adaptive learning.").json()
    assert approve(client,auth_headers,p).status_code==200
    route="/api/marketplace/discoveries/"+p["id"]+"/execute"
    body={"task_id":"x","agent_id":"signal-summary","mode":"paid","request_key":str(uuid4()),"text":"Unapproved source."}
    assert client.post(route,headers=auth_headers,data=body).status_code==409
    from app.services.studio import execution_key
    body.update(agent_id="compact-summary",request_key=str(execution_key(p["id"],"x")))
    r=client.post(route,headers=auth_headers,data=body)
    assert r.status_code==201,r.text
    assert "approved source" in r.json()["result"]["summary"]
    assert "Unapproved source" not in r.json()["result"]["summary"]
    assert execute(client,auth_headers,p,"x").json()["charged_credits"]==1.1
    assert make(client,auth_headers,"workflow",[node("a","compact-summary","summarize")],budget=1.09).status_code==422
    assert client.get("/api/studio/optimization?capability=pdf_merge&input_type=pdf",headers=auth_headers).json()["candidates"]==[]
