import io
import json
from uuid import uuid4
import base64
import fitz
from app.services import llm_interpreter as llm


def fixture_interpret(request,input_type):
    return llm.Interpretation(status="ready",summary=request,question=None,language=None,assumptions=[],
        tasks=[llm.Task(capability=c,objective=c,source_text=None,depends_on=d)
               for c,d in [("extract_pdf",None),("summarize",0),("make_document",1)]])


def test_real_guided_pdf_chain(client,auth_headers,db,monkeypatch):
    monkeypatch.setattr(llm,"_request_model",fixture_interpret)
    root="/api/marketplace"
    d=client.post(root+"/discoveries",headers=auth_headers,json={"request":"Extract my PDF, summarize it and create a PDF report","preferences":{"input_type":"pdf"}})
    assert d.status_code==201,d.text
    did=d.json()["id"];path=root+"/discoveries/"+did
    assert client.post(path+"/confirm",headers=auth_headers).status_code==200
    choices=[{"task_id":"task-1","agent_id":"paper-dataset","mode":"trial"},
             {"task_id":"task-2","agent_id":"signal-summary","mode":"paid"},
             {"task_id":"task-3","agent_id":"doc-forge","mode":"paid"}]
    def post(s,body=None):return client.post(path+"/guided"+s,headers=auth_headers,json=body)
    def run(n):return post("/steps/task-"+str(n)+"/run")
    def balance():return client.get(root+"/wallet",headers=auth_headers).json()["balance"]
    assert post("",{"selections":choices[:1]}).status_code==422
    direct={"task_id":"task-2","agent_id":"signal-summary","mode":"paid","request_key":str(uuid4()),"text":"bypass"}
    assert client.post(path+"/execute",headers=auth_headers,data=direct).status_code==409
    r=post("",{"selections":choices});assert r.status_code==200,r.text
    assert r.json()["total_credits"]==3.6 and r.json()["listed_credits"]==6.8
    assert balance()==200
    history=client.get("/api/workspace",headers=auth_headers).json()
    assert history["stats"]["not_started"]==1 and history["history"][0]["status"]=="not_started"
    assert history["history"][0]["agents"]==["Paper to Dataset","Signal Summary","DocForge"]
    assert run(1).status_code==409
    doc=fitz.open();page=doc.new_page()
    source="Unique ALPHA research: the experiment measured water usage. Water usage fell by 25 percent. The control group had no change."
    page.insert_textbox(fitz.Rect(72,72,520,300),source,fontsize=10);pdf=doc.tobytes();doc.close()
    configs=[{"task_id":"task-1","file_index":0},{"task_id":"task-2"},{"task_id":"task-3","options":{"format":"PDF","title":"Research report"}}]
    response=client.post(path+"/guided/inputs",headers=auth_headers,data={"config":json.dumps(configs)},files=[("files",("research.pdf",pdf,"application/pdf"))])
    assert response.status_code==200,response.text
    assert balance()==200
    assert run(2).status_code==409
    r=run(1);assert r.status_code==200,r.text
    p=r.json();assert p["next_task_id"]=="task-2"
    extracted=p["steps"][0]["run"]["result"]["text"]
    assert "Unique ALPHA" in extracted and p["steps"][1]["run"] is None and balance()==200
    history=client.get("/api/workspace",headers=auth_headers).json()
    assert history["stats"]["in_progress"]==1 and history["history"][0]["completed"]==1
    assert history["history"][0]["href"]=="/marketplace/guided/"+did
    assert run(1).json()["steps"][0]["run"]["id"]==p["steps"][0]["run"]["id"]
    assert run(3).status_code==409
    p=client.get(path+"/guided",headers=auth_headers).json();assert p["next_task_id"]=="task-2"
    r=run(2);assert r.status_code==200,r.text
    p=r.json();summary=p["steps"][1]["run"]["result"]["summary"]
    assert p["steps"][1]["run"]["result"]["source_characters"]==len(extracted)
    assert "water usage" in summary.lower() and p["steps"][2]["run"] is None and balance()==198.2
    r=run(3);assert r.status_code==200,r.text
    p=r.json();assert p["next_task_id"] is None and p["charged_credits"]==3.6
    artifact=p["steps"][2]["run"]["result"]["files"][0]
    assert artifact["name"]=="document.pdf"
    out=fitz.open(stream=base64.b64decode(artifact["base64"]),filetype="pdf")
    text=" ".join(" ".join(page.get_text().split()) for page in out);out.close()
    assert "Research report" in text and " ".join(summary.split()) in text
    assert run(3).status_code==200 and balance()==196.4
    history=client.get("/api/workspace",headers=auth_headers).json()
    assert history["stats"]=={"total_workflows":1,"completed":1,"in_progress":0,"not_started":0,"individual_runs":0,"credits_spent":3.6,"balance":196.4}
    assert history["history"][0]["completed"]==3 and history["history"][0]["charged_credits"]==3.6
    assert "result" not in history["history"][0] and "base64" not in json.dumps(history)
    stats=client.get(root+"/learning",headers=auth_headers).json()
    assert stats["signal_updates"]=={"quality":0,"speed":3,"reliability":3}
    assert client.get(root+"/guided",headers=auth_headers).json()[0]["completed"]==3
    from app.db.models import User
    from app.core.security import hash_password,create_access_token
    other=User(email="guided-other@example.com",full_name="Other",hashed_password=hash_password("password123"))
    db.add(other);db.commit()
    h={"Authorization":"Bearer "+create_access_token({"sub":str(other.id)})}
    assert client.get(path+"/guided",headers=h).status_code==404
    assert client.get("/api/workspace",headers=h).json()["history"]==[]
    assert client.get("/api/workspace").status_code in (401,403)
    assert client.post(path+"/guided/steps/task-1/run",headers=h).status_code==404


def test_independent_roots_and_trial_validation(client,auth_headers,monkeypatch):
    monkeypatch.setattr(llm,"_request_model",lambda *a:llm.Interpretation(status="ready",summary="Two texts",question=None,language=None,assumptions=[],
        tasks=[llm.Task(capability="summarize",objective="summarize",source_text=None,depends_on=None) for _ in range(2)]))
    root="/api/marketplace"
    d=client.post(root+"/discoveries",headers=auth_headers,json={"request":"Summarize two independent texts"}).json()
    path=root+"/discoveries/"+d["id"]
    client.post(path+"/confirm",headers=auth_headers)
    choices=[{"task_id":"task-"+str(i),"agent_id":"compact-summary","mode":"trial"} for i in (1,2)]
    assert client.post(path+"/guided",headers=auth_headers,json={"selections":choices}).status_code==409
    choices[1]["mode"]="paid"
    assert client.post(path+"/guided",headers=auth_headers,json={"selections":choices}).status_code==200
    configs=[{"task_id":"task-1","text":"First independent source."},{"task_id":"task-2","text":"Second independent source."}]
    r=client.post(path+"/guided/inputs",headers=auth_headers,data={"config":json.dumps(configs)})
    assert r.status_code==200,r.text
    assert client.post(path+"/guided/steps/task-1/run",headers=auth_headers).status_code==200
    p=client.post(path+"/guided/steps/task-2/run",headers=auth_headers).json()
    assert p["steps"][1]["run"]["result"]["summary"]=="Second independent source."
    assert p["charged_credits"]==1.1


def test_real_file_to_file_chain(client,auth_headers,monkeypatch):
    monkeypatch.setattr(llm,"_request_model",lambda *a:llm.Interpretation(status="ready",summary="Clean and chart",question=None,language=None,assumptions=[],
        tasks=[llm.Task(capability=c,objective=c,source_text=None,depends_on=d) for c,d in [("clean_csv",None),("chart_csv",0)]]))
    root="/api/marketplace"
    d=client.post(root+"/discoveries",headers=auth_headers,json={"request":"Remove duplicate CSV rows and chart the cleaned data","preferences":{"input_type":"csv"}})
    assert d.status_code==201,d.text
    path=root+"/discoveries/"+d.json()["id"]
    assert client.post(path+"/confirm",headers=auth_headers).status_code==200
    choices=[{"task_id":"task-1","agent_id":"data-clean","mode":"paid"},{"task_id":"task-2","agent_id":"chart-craft","mode":"paid"}]
    r=client.post(path+"/guided",headers=auth_headers,json={"selections":choices});assert r.status_code==200,r.text
    configs=[{"task_id":"task-1","file_index":0},{"task_id":"task-2","options":{"chart":"bar","x":"category","y":"value"}}]
    r=client.post(path+"/guided/inputs",headers=auth_headers,data={"config":json.dumps(configs)},files=[("files",("raw.csv",b"category,value\nA,2\nA,2\nB,4\n","text/csv"))]);assert r.status_code==200,r.text
    p=client.post(path+"/guided/steps/task-1/run",headers=auth_headers);assert p.status_code==200,p.text
    clean=p.json()["steps"][0]["run"]["result"]
    assert clean["rows_before"]==3 and clean["rows_after"]==2
    assert p.json()["steps"][1]["run"] is None
    p=client.post(path+"/guided/steps/task-2/run",headers=auth_headers);assert p.status_code==200,p.text
    artifact=p.json()["steps"][1]["run"]["result"]["files"][0]
    assert base64.b64decode(artifact["base64"]).startswith(b"\x89PNG\r\n\x1a\n")
    assert p.json()["charged_credits"]==3.5
