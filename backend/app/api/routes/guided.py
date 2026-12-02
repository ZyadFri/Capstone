"""Human-approved execution of a frozen interpreted workflow.

No independent execution endpoint can bypass a multi-task plan. Every click
authorizes only the next node; stable keys and the existing atomic wallet
transaction make retries of a completed node idempotent.
"""
import base64
import io
import json
from threading import RLock
from typing import Literal
from uuid import UUID, uuid5

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.orm import Session
from starlette.datastructures import Headers

from app.api.deps import get_current_user
from app.api.routes.marketplace import owned_discovery, wallet, used_trials, execute_selected, run_payload, MAX_FILE, MAX_TEXT
from app.db.database import get_db
from app.db.models import GuidedPlan, DiscoveryRequest, AgentExecution, User
from app.services.agent_orchestrator import AGENTS, rank_agents
from app.services.chain_types import can_chain, configure_output

router = APIRouter(prefix="/marketplace", tags=["Guided orchestrator"])
# Fixed-size in-process locks avoid concurrent duplicate engine calls on our
# single-worker deployment. Database unique keys protect debits across workers.
LOCKS = [RLock() for _ in range(64)]
TEXT_OUTPUTS = {"document_text", "summary", "translated_text"}
EXTENSIONS = {"pdf":(".pdf",), "csv":(".csv",), "table":(".csv",".json",".xlsx"),
              "image":(".png",".jpg",".jpeg",".webp"), "audio":(".wav",".mp3",".m4a",".flac",".ogg"),
              "zip":(".zip",), "file":()}

class Choice(BaseModel):
    task_id: str
    agent_id: str
    mode: Literal["paid","trial"]

class Choices(BaseModel):
    selections: list[Choice] = Field(min_length=1,max_length=6)

class InputConfig(BaseModel):
    task_id: str
    text: str = Field(default="",max_length=MAX_TEXT)
    file_index: int | None = Field(default=None,ge=0,le=5)
    language: Literal["French","Spanish","Arabic"] | None = None
    options: dict[str,str] = Field(default_factory=dict)

def key_for(discovery_id, task_id):
    return uuid5(UUID(discovery_id), "guided:"+task_id)

def lock_for(discovery_id):
    return LOCKS[hash(discovery_id)%len(LOCKS)]

def get_plan(db,user_id,discovery_id):
    row=owned_discovery(db,user_id,discovery_id)
    plan=db.get(GuidedPlan,discovery_id)
    if plan is None or plan.user_id!=user_id:
        raise HTTPException(404,"No guided plan yet")
    return row,plan

def completed(db, plan):
    return {r.task_id:r for r in db.query(AgentExecution).filter_by(user_id=plan.user_id,discovery_id=plan.discovery_id).all()
            if r.request_key==str(key_for(plan.discovery_id,r.task_id))}

def payload(db,row,plan):
    done=completed(db,plan)
    tasks=row.interpretation["tasks"]
    next_id=next((t["id"] for t in tasks if t["id"] not in done),None)
    items=[]
    for task,sel in zip(tasks,plan.selections):
        tid=task["id"]
        items.append({"task":task,**sel,"status":"completed" if tid in done else "ready" if tid==next_id and plan.inputs is not None else "pending",
                      "run":run_payload(done[tid],db) if tid in done else None})
    return {"id":row.id,"request":row.request,"configured":plan.inputs is not None,
            "total_credits":sum(s["charge_units"] for s in plan.selections)/10,
            "listed_credits":sum(s["price_units"] for s in plan.selections)/10,
            "charged_credits":sum(r.charged_units for r in done.values())/10,
            "next_task_id":next_id,"steps":items}

@router.get("/guided")
def list_guided(user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    plans=db.query(GuidedPlan).filter_by(user_id=user.id).order_by(GuidedPlan.created_at.desc()).limit(30).all()
    return [{"id":p.discovery_id,"request":db.get(DiscoveryRequest,p.discovery_id).request,
             "completed":len(completed(db,p)),"total":len(p.selections)} for p in plans]

@router.get("/discoveries/{discovery_id}/guided")
def read_guided(discovery_id:str,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    return payload(db,*get_plan(db,user.id,discovery_id))

@router.post("/discoveries/{discovery_id}/guided")
def create_guided(discovery_id:str,body:Choices,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    with lock_for(discovery_id):
        row=owned_discovery(db,user.id,discovery_id)
        if not row.confirmed or row.interpretation.get("studio_kind"):
            raise HTTPException(409,"Confirm the interpreted request first")
        tasks=row.interpretation["tasks"]
        existing=db.get(GuidedPlan,row.id)
        if existing:
            old=[{k:s[k] for k in ("task_id","agent_id","mode")} for s in existing.selections]
            if {x["task_id"]:x for x in old}=={x.task_id:x.model_dump() for x in body.selections} and len(body.selections)==len(old):
                return payload(db,row,existing)
            raise HTTPException(409,"This workflow already has frozen selections; resume it or create a new request")
        if db.query(AgentExecution).filter_by(discovery_id=row.id).first():
            raise HTTPException(409,"This legacy request has existing runs. Create a new request for guided execution.")
        choices={c.task_id:c for c in body.selections}
        if len(choices)!=len(body.selections) or set(choices)!={t["id"] for t in tasks}:
            raise HTTPException(422,"Choose exactly one agent for every task")
        trials=used_trials(db,user.id)
        selected=[]
        seen={}
        for task in tasks:
            choice=choices[task["id"]]
            if choice.agent_id not in {a["id"] for a in rank_agents(task,row.preferences)}:
                raise HTTPException(422,"An agent is unavailable, incompatible or above the price cap")
            agent=AGENTS[choice.agent_id]
            if choice.mode=="trial":
                if agent.id in trials:
                    raise HTTPException(409,"A free trial is already used or selected for this agent")
                trials.add(agent.id)
            dep=task.get("depends_on")
            if dep and (dep not in seen or not can_chain(seen[dep],task["input_type"])):
                raise HTTPException(422,"Unsupported workflow dependency: incompatible predecessor output")
            seen[task["id"]]=task["capability"]
            selected.append({**choice.model_dump(),"agent_name":agent.name,"price_units":agent.price_units,
                             "charge_units":0 if choice.mode=="trial" else agent.price_units})
        if sum(s["charge_units"] for s in selected)>wallet(db,user.id).balance_units:
            raise HTTPException(402,"Not enough credits for the full selected workflow")
        plan=GuidedPlan(discovery_id=row.id,user_id=user.id,selections=selected)
        db.add(plan);db.commit()
        return payload(db,row,plan)

@router.post("/discoveries/{discovery_id}/guided/inputs")
def save_inputs(discovery_id:str,config:str=Form(...),files:list[UploadFile]=File(default=[]),
                user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    with lock_for(discovery_id):
        row,plan=get_plan(db,user.id,discovery_id)
        if plan.inputs is not None:
            raise HTTPException(409,"Inputs already saved; resume execution")
        try:
            configs=[InputConfig.model_validate(c) for c in json.loads(config)]
        except (ValueError,TypeError,ValidationError):
            raise HTTPException(422,"Invalid workflow inputs") from None
        tasks=row.interpretation["tasks"]
        by_id={c.task_id:c for c in configs}
        if len(by_id)!=len(configs) or set(by_id)!={t["id"] for t in tasks}:
            raise HTTPException(422,"Configure every selected step")
        stored={}
        used=set()
        for task in tasks:
            c=by_id[task["id"]]
            try:
                options=configure_output(task["capability"],c.options,{t["input_type"] for t in tasks if t.get("depends_on")==task["id"]})
            except ValueError as exc:
                raise HTTPException(422,str(exc)) from None
            entry={"options":options,"language":c.language or row.interpretation.get("language") or "French"}
            if len(json.dumps(options))>4000:
                raise HTTPException(422,"Options are too large")
            if task.get("depends_on"):
                if c.text or c.file_index is not None:
                    raise HTTPException(422,"Dependent steps must receive their predecessor output")
            elif task["input_type"]=="text":
                if c.file_index is not None or not c.text.strip():
                    raise HTTPException(422,"Provide source text for every independent text step")
                entry["text"]=c.text
            else:
                idx=c.file_index
                if idx is None or idx>=len(files) or idx in used:
                    raise HTTPException(422,"Provide a file for every independent file step")
                upload=files[idx]; ext=EXTENSIONS.get(task["input_type"],())
                if not upload.filename or (ext and not upload.filename.lower().endswith(ext)):
                    raise HTTPException(422,"File extension does not match the required input")
                raw=upload.file.read(MAX_FILE+1)
                if not raw or len(raw)>MAX_FILE:
                    raise HTTPException(413,"Each file must be nonempty and at most 10 MB")
                used.add(idx)
                entry["file"]={"name":upload.filename,"mime":upload.content_type or "application/octet-stream",
                               "base64":base64.b64encode(raw).decode("ascii")}
            stored[task["id"]]=entry
        if len(used)!=len(files):
            raise HTTPException(422,"Unexpected uploaded files")
        plan.inputs=stored;db.commit()
        return payload(db,row,plan)

@router.post("/discoveries/{discovery_id}/guided/steps/{task_id}/run")
def run_step(discovery_id:str,task_id:str,user:User=Depends(get_current_user),db:Session=Depends(get_db)):
    with lock_for(discovery_id):
        row,plan=get_plan(db,user.id,discovery_id)
        done=completed(db,plan)
        if task_id in done:
            return payload(db,row,plan)
        tasks=row.interpretation["tasks"]
        task=next((t for t in tasks if t["id"] not in done),None)
        if not plan.inputs or not task or task["id"]!=task_id:
            raise HTTPException(409,"Approve only the next pending step after saving all inputs")
        sel=next(s for s in plan.selections if s["task_id"]==task_id)
        if AGENTS[sel["agent_id"]].price_units!=sel["price_units"]:
            raise HTTPException(409,"Agent price changed. Create a new workflow to approve the new price.")
        cfg=plan.inputs[task_id]
        text=cfg.get("text","")
        upload=None
        dep=task.get("depends_on")
        if dep:
            source=done.get(dep)
            if not source:
                raise HTTPException(409,"Prerequisite is not complete")
            if task["input_type"]=="text":
                text=next((source.result[k] for k in ("text","summary","translation")
                           if isinstance(source.result.get(k),str) and source.result[k].strip()),"")
                if not text.strip() or len(text)>MAX_TEXT:
                    raise HTTPException(422,"Prerequisite output is empty or exceeds the supported text length; no next agent was run")
            else:
                ext=EXTENSIONS.get(task["input_type"],())
                artifacts=[a for a in source.result.get("files",[]) if isinstance(a.get("name"),str)
                           and (not ext or a["name"].lower().endswith(ext))]
                if len(artifacts)!=1:
                    raise HTTPException(422,"Prerequisite must produce exactly one compatible file; no next agent was run")
                a=artifacts[0]
                try:
                    raw=base64.b64decode(a["base64"],validate=True)
                except (ValueError,KeyError,TypeError):
                    raise HTTPException(422,"Prerequisite file cannot be decoded") from None
                if not raw or len(raw)>MAX_FILE:
                    raise HTTPException(413,"Prerequisite file exceeds the input limit or is empty")
                upload=UploadFile(io.BytesIO(raw),filename=a["name"],headers=Headers({"content-type":a.get("mime","application/octet-stream")}))
        elif "file" in cfg:
            file=cfg["file"]
            upload=UploadFile(io.BytesIO(base64.b64decode(file["base64"])),filename=file["name"],
                              headers=Headers({"content-type":file["mime"]}))
        try:
            execute_selected(row.id,task_id,sel["agent_id"],sel["mode"],key_for(row.id,task_id),
                             text,cfg["language"],"",json.dumps(cfg["options"]),upload,user,db)
        finally:
            if upload:
                upload.file.close()
        return payload(db,row,plan)
