import base64
import json
from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, File, Form, UploadFile
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import DiscoveryRequest, User, StudioInput
from app.services import studio
from app.services.agent_orchestrator import AGENTS, availability
from app.api.routes.marketplace import owned_discovery, run_agent, run_payload, wallet

router=APIRouter(prefix="/studio",tags=["Workflow Studio, Optimization Lab and Agent Arena"])


class Node(BaseModel):
    id: str = Field(min_length=1,max_length=24,pattern=r"^[A-Za-z0-9_-]+$")
    agent_id: str = Field(min_length=1,max_length=80)
    capability: str = Field(min_length=1,max_length=80)
    parents: list[str] = Field(default_factory=list,max_length=7)
    options: dict[str,str] = Field(default_factory=dict)
    language: Literal["French","Spanish","Arabic"] = "French"


class Plan(BaseModel):
    title: str = Field(min_length=1,max_length=100)
    text: str = Field(default="",max_length=100000)
    input_type: Literal["text","pdf","csv","table","image","audio","zip","file"] = "text"
    budget: float = Field(ge=.1,le=200,allow_inf_nan=False)
    quality_weight: int = Field(default=50,ge=0,le=100)
    speed_weight: int = Field(default=30,ge=0,le=100)
    nodes: list[Node] = Field(min_length=1,max_length=8)


class Approve(BaseModel):
    approved: Literal[True]
    expected_credits: float = Field(ge=0,le=200,allow_inf_nan=False)


def get_plan(db,user_id,plan_id):
    row=owned_discovery(db,user_id,plan_id)
    if not row.interpretation.get("studio_kind"):
        raise HTTPException(404,"Studio plan not found")
    return row


def payload(db,row):
    done=studio.executions(db,row)
    tasks=row.interpretation["tasks"]
    return {"input_type":row.preferences.get("input_type","text"),"input_name":row.interpretation.get("input_name"),"id":row.id,"kind":row.interpretation["studio_kind"],"title":row.interpretation["summary"],
            "approved":row.confirmed,"budget":row.preferences["max_credits"],
            "total_credits":sum(n["price_units"] for n in tasks)/10,
            "charged_credits":sum(r.charged_units for r in done.values())/10,
            "nodes":[{**n,"status":"completed" if n["id"] in done else
                     "ready" if set(n["parents"])<=done.keys() else "waiting",
                     "run":run_payload(done[n["id"]],db) if n["id"] in done else None}
                     for n in tasks]}


@router.get("/plans")
def list_plans(user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    # Return summaries rather than all output artifacts.
    rows=db.query(DiscoveryRequest).filter_by(user_id=user.id).order_by(DiscoveryRequest.created_at.desc()).all()
    return [{"id":r.id,"kind":r.interpretation["studio_kind"],"title":r.interpretation["summary"],"approved":r.confirmed}
            for r in rows if r.interpretation.get("studio_kind")][:50]


@router.get("/catalog")
def studio_catalog(user:User=Depends(get_current_user)):
    return studio.catalog()


@router.post("/workflow-input",status_code=201)
def create_typed_workflow(config:str=Form(...),file:UploadFile|None=File(None),
                          user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    try:
        body=Plan.model_validate_json(config)
    except (ValueError,ValidationError):
        raise HTTPException(422,"Invalid workflow configuration") from None
    if not body.title.strip():
        raise HTTPException(422,"Name your workflow")
    text=body.text.strip()
    stored=None
    if body.input_type=="text":
        if not text or file:
            raise HTTPException(422,"Provide original text only")
    else:
        if not file or not file.filename or text:
            raise HTTPException(422,"Upload the original file")
        ext=studio.FILE_TYPES[body.input_type]
        if ext and not file.filename.lower().endswith(ext):
            raise HTTPException(422,"File extension does not match the selected input type")
        raw=file.file.read(10*1024*1024+1)
        if not raw or len(raw)>10*1024*1024:
            raise HTTPException(413,"Upload a nonempty file up to 10 MB")
        stored={"name":file.filename,"mime":file.content_type or "application/octet-stream",
                "base64":base64.b64encode(raw).decode("ascii")}
        text=file.filename
    tasks=studio.typed_plan([n.model_dump() for n in body.nodes],body.budget,body.input_type)
    row=DiscoveryRequest(id=str(uuid4()),user_id=user.id,request=text,
        preferences={"input_type":body.input_type,"max_credits":body.budget,"quality_weight":body.quality_weight,
                     "speed_weight":body.speed_weight,"ranking_mode":"static"},
        interpretation={"studio_kind":"workflow","typed_studio":True,"input_name":stored["name"] if stored else None,
                        "status":"ready","summary":body.title,"tasks":tasks,"language":None,"assumptions":[],"method":"validated typed DAG"},
        confirmed=False)
    db.add(row);db.flush()
    if stored:
        db.add(StudioInput(discovery_id=row.id,data=stored))
    db.commit()
    return payload(db,row)


@router.post("/plans/{kind}",status_code=201)
def create_plan(kind:Literal["workflow","arena"],body:Plan,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    text=body.text.strip()
    if not text:
        raise HTTPException(422,"Provide non-empty source text")
    tasks,total=studio.plan_nodes([n.model_dump() for n in body.nodes],body.budget,kind)
    row=DiscoveryRequest(id=str(uuid4()),user_id=user.id,request=text,
        preferences={"input_type":"text","max_credits":body.budget,"quality_weight":body.quality_weight,
                     "speed_weight":body.speed_weight,"ranking_mode":"static"},
        interpretation={"studio_kind":kind,"status":"ready","summary":body.title,"tasks":tasks,
                        "language":None,"assumptions":[],"method":"validated DAG"},confirmed=False)
    db.add(row);db.commit()
    return payload(db,row)


@router.get("/plans/{plan_id}")
def read_plan(plan_id:str,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    return payload(db,get_plan(db,user.id,plan_id))


@router.post("/plans/{plan_id}/approve")
def approve_plan(plan_id:str,body:Approve,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    row=get_plan(db,user.id,plan_id)
    done=studio.executions(db,row)
    tasks=row.interpretation["tasks"]
    total=sum(n["price_units"] for n in tasks)
    if abs(body.expected_credits*10-total)>1e-6:
        raise HTTPException(409,"Review the exact total before approving")
    for n in tasks:
        if n["id"] not in done and (not availability(n["agent_id"])[0] or AGENTS[n["agent_id"]].price_units!=n["price_units"]):
            raise HTTPException(409,"Agent availability or price changed; create a new plan")
    remaining=sum(n["price_units"] for n in tasks if n["id"] not in done)
    if wallet(db,user.id).balance_units<remaining:
        raise HTTPException(402,"Not enough credits for remaining nodes")
    row.confirmed=True;db.commit()
    return payload(db,row)


@router.post("/plans/{plan_id}/nodes/{node_id}/run")
def execute_node(plan_id:str,node_id:str,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    row=get_plan(db,user.id,plan_id)
    if not row.confirmed:
        raise HTTPException(409,"Approve total credits before running nodes")
    task=next((n for n in row.interpretation["tasks"] if n["id"]==node_id),None)
    if not task:
        raise HTTPException(404,"Node not found")
    existing=studio.executions(db,row).get(node_id)
    if existing:
        return payload(db,row)
    run_agent(discovery_id=row.id,task_id=node_id,agent_id=task["agent_id"],mode="paid",
        request_key=studio.execution_key(row.id,node_id),text="",language=None,source_run_id="",options="{}",file=None,user=user,db=db)
    return payload(db,row)


@router.get("/optimization")
def optimization(capability:str="summarize",input_type:str="text",
                 budget:float=Query(10,ge=.1,le=200),min_quality:int=Query(0,ge=0,le=100),
                 max_latency:int=Query(120,ge=1,le=600),quality_weight:int=Query(50,ge=0,le=100),
                 speed_weight:int=Query(30,ge=0,le=100),user:User=Depends(get_current_user)):
    return studio.optimize(capability,input_type,budget,min_quality,max_latency,quality_weight,speed_weight)
