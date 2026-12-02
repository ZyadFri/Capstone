from datetime import datetime, timedelta
from uuid import uuid4
from app.db.models import DiscoveryRequest, AgentExecution

def test_workspace_legacy_and_studio_metadata(client, auth_headers, db, test_user):
    base = "/api/studio"
    nodes = [{"id":"a","agent_id":"signal-summary","capability":"summarize","parents":[]},
             {"id":"b","agent_id":"compact-summary","capability":"summarize","parents":[]}]
    p=client.post(base+"/plans/arena",headers=auth_headers,json={"title":"Arena comparison","text":"Private studio source text.","budget":10,"nodes":nodes})
    assert p.status_code==201,p.text
    arena=p.json()
    assert client.post(base+"/plans/"+arena["id"]+"/approve",headers=auth_headers,json={"approved":True,"expected_credits":2.9}).status_code==200
    assert client.post(base+"/plans/"+arena["id"]+"/nodes/a/run",headers=auth_headers).status_code==200
    assert client.post(base+"/plans/"+arena["id"]+"/nodes/b/run",headers=auth_headers).status_code==200
    p=client.post(base+"/plans/workflow",headers=auth_headers,json={"title":"Saved draft","text":"Private workflow source text.","budget":10,"nodes":nodes[:1]})
    assert p.status_code==201,p.text
    now=datetime.utcnow()-timedelta(days=1)
    old=DiscoveryRequest(id=str(uuid4()),user_id=test_user.id,request="Old summary request",preferences={},
        interpretation={"tasks":[{"id":"task-1"}]},confirmed=True,created_at=now)
    db.add(old);db.flush()
    run=AgentExecution(id=str(uuid4()),user_id=test_user.id,discovery_id=old.id,task_id="task-1",agent_id="compact-summary",
        mode="trial",charged_units=0,request_key=str(uuid4()),result={"files":[{"base64":"PRIVATE_BLOB"}]},created_at=now)
    db.add(run);db.commit()
    response=client.get("/api/workspace",headers=auth_headers)
    assert response.status_code==200,response.text
    data=response.json()
    assert data["stats"]=={"total_workflows":2,"completed":1,"in_progress":0,"not_started":1,"individual_runs":1,"credits_spent":2.9,"balance":197.1}
    assert [h["kind"] for h in data["history"]]==["workflow","arena","individual"]
    assert data["history"][0]["title"]=="Saved draft"
    assert data["history"][1]["href"]=="/arena?plan="+arena["id"]
    assert data["history"][2]["href"]=="/marketplace/results/"+run.id
    assert "PRIVATE_BLOB" not in response.text and "Private studio source" not in response.text
    assert all(h["updated_at"].endswith("+00:00") for h in data["history"])
