import base64
import hashlib
import json
import fitz


def node(id, agent, cap, parents=None, options=None):
    return {"id":id,"agent_id":agent,"capability":cap,"parents":parents or [],"options":options or {}}


def create(client,headers,kind,filename,raw,nodes,budget=15):
    config={"title":"File pipeline","text":"","input_type":kind,"budget":budget,"nodes":nodes}
    return client.post("/api/studio/workflow-input",headers=headers,data={"config":json.dumps(config)},
                       files={"file":(filename,raw,"application/octet-stream")})


def execute(client,headers,p):
    path="/api/studio/plans/"+p["id"]
    assert client.post(path+"/nodes/"+p["nodes"][0]["id"]+"/run",headers=headers).status_code==409
    assert client.post(path+"/approve",headers=headers,json={"approved":True,"expected_credits":p["total_credits"]}).status_code==200
    if len(p["nodes"])>1:
        assert client.post(path+"/nodes/"+p["nodes"][-1]["id"]+"/run",headers=headers).status_code==409
    for n in p["nodes"]:
        r=client.post(path+"/nodes/"+n["id"]+"/run",headers=headers)
        assert r.status_code==200,r.text
        p=r.json()
    return p


def test_full_catalog_and_real_pdf(client,auth_headers):
    c=client.get("/api/studio/catalog",headers=auth_headers)
    assert c.status_code==200
    assert len(c.json())==40 and any(a["id"]=="deep-research" for a in c.json())
    d=fitz.open();page=d.new_page();page.insert_text((72,72),"Unique ORCHID data: water use fell by 25 percent.",fontsize=10)
    raw=d.tobytes();d.close()
    nodes=[node("a","paper-dataset","extract_pdf"),node("b","signal-summary","summarize",["a"]),
           node("c","doc-forge","make_document",["b"],{"format":"PDF","title":"Orchid Report"})]
    r=create(client,auth_headers,"pdf","source.pdf",raw,nodes)
    assert r.status_code==201,r.text
    p=execute(client,auth_headers,r.json())
    a,b,c=[n["run"]["result"] for n in p["nodes"]]
    assert "Unique ORCHID" in a["text"]
    assert a["_execution"]["input_sha256"]==hashlib.sha256(raw).hexdigest()
    assert b["_execution"]["input_sha256"]==hashlib.sha256(a["text"].encode()).hexdigest()
    assert c["_execution"]["input_sha256"]==hashlib.sha256(b["summary"].encode()).hexdigest()
    assert a["_execution"]["elapsed_ms"]>=0 and a["_execution"]["engine"]=="Local processing"
    doc=fitz.open(stream=base64.b64decode(c["files"][0]["base64"]),filetype="pdf")
    result=" ".join(" ".join(page.get_text().split()) for page in doc);doc.close()
    assert "Orchid Report" in result and " ".join(b["summary"].split()) in result
    assert p["charged_credits"]==6.8
    again=client.post("/api/studio/plans/"+p["id"]+"/nodes/c/run",headers=auth_headers)
    assert again.status_code==200 and again.json()["charged_credits"]==6.8
    assert client.get("/api/marketplace/wallet",headers=auth_headers).json()["balance"]==193.2
    assert create(client,auth_headers,"pdf","source.pdf",raw,[node("bad","signal-summary","summarize")]).status_code==422


def test_real_csv_and_incompatible_file(client,auth_headers):
    raw=b"category,value\nA,2\nA,2\nB,4\n"
    nodes=[node("clean","data-clean","clean_csv"),node("chart","chart-craft","chart_csv",["clean"],{"chart":"bar","x":"category","y":"value"})]
    r=create(client,auth_headers,"csv","source.csv",raw,nodes);assert r.status_code==201,r.text
    p=execute(client,auth_headers,r.json())
    clean,chart=[n["run"]["result"] for n in p["nodes"]]
    assert clean["rows_before"]==3 and clean["rows_after"]==2
    output=base64.b64decode(clean["files"][0]["base64"])
    assert chart["_execution"]["input_sha256"]==hashlib.sha256(output).hexdigest()
    assert base64.b64decode(chart["files"][0]["base64"]).startswith(b"\x89PNG\r\n\x1a\n")
    assert p["charged_credits"]==3.5
    assert create(client,auth_headers,"pdf","source.csv",raw,nodes).status_code==422
