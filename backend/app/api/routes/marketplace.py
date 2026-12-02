from uuid import UUID, uuid4
import math
import json
from time import perf_counter
from typing import Literal

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db.database import get_db
from app.db.models import AgentExecution, CreditWallet, DiscoveryRequest, User, LearningObservation, GuidedPlan
from app.services.agent_orchestrator import AGENTS, REGISTRY, public_agent, rank_agents
from app.services.llm_interpreter import InterpreterError, interpret
from app.services.agent_execution import Asset, AgentProviderError, execute_agent
from app.services.utility_agents import UtilityError
from app.services import learning, studio
from app.schemas.learning import RatingInput, SimulationInput, SimulationResult, LearningDashboard

router = APIRouter(prefix="/marketplace", tags=["AI agent marketplace"])
MAX_FILE = 10 * 1024 * 1024
MAX_TEXT = 100000


class Preferences(BaseModel):
    input_type: Literal["auto", "text", "pdf", "csv", "table", "image", "audio", "zip", "file"] = "auto"
    max_credits: float = Field(default=10, ge=0.1, le=200, allow_inf_nan=False)
    quality_weight: int = Field(default=50, ge=0, le=100)
    speed_weight: int = Field(default=30, ge=0, le=100)
    ranking_mode: Literal["static", "adaptive"] = "static"


class DiscoveryInput(BaseModel):
    request: str = Field(min_length=3, max_length=10000)
    preferences: Preferences = Field(default_factory=Preferences)

    @field_validator("request")
    @classmethod
    def clean(cls, value):
        value = value.strip()
        if len(value) < 3:
            raise ValueError("Describe your request")
        return value


def wallet(db: Session, user_id: int) -> CreditWallet:
    row = db.get(CreditWallet, user_id)
    if row is None:
        db.add(CreditWallet(user_id=user_id, balance_units=2000))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
        row = db.get(CreditWallet, user_id)
    return row


def owned_discovery(db, user_id, discovery_id):
    row = db.get(DiscoveryRequest, discovery_id)
    if not row or row.user_id != user_id:
        raise HTTPException(404, "Request not found")
    return row


def used_trials(db, user_id):
    return {row[0] for row in db.query(AgentExecution.agent_id).filter_by(user_id=user_id, mode="trial").all()}


def run_payload(row, db=None):
    telemetry = db.query(LearningObservation).filter_by(execution_id=row.id).first() if db is not None else None
    discovery = db.get(DiscoveryRequest,row.discovery_id) if db is not None else None
    studio_kind = discovery.interpretation.get("studio_kind") if discovery else None
    guided = db.get(GuidedPlan, row.discovery_id) is not None if db is not None else False
    return {"guided_plan":guided,"studio_kind":studio_kind,"learning": {"elapsed_ms":telemetry.elapsed_ms,"rating":telemetry.rating,"reward":learning.observed_reward(telemetry),"decision":telemetry.context.get("decision")} if telemetry else None,
            "id": row.id, "discovery_id": row.discovery_id, "task_id": row.task_id,
            "agent_id": row.agent_id, "mode": row.mode, "charged_credits": row.charged_units / 10,
            "result": row.result, "created_at": row.created_at.isoformat()}


def discovery_payload(db, row):
    trial_ids = used_trials(db, row.user_id) if row.confirmed else set()
    groups = []
    if row.confirmed:
        policy = learning.fit(learning.recent(db, row.user_id))
        for task in row.interpretation["tasks"]:
            matches = learning.adaptive_rank(rank_agents(task, row.preferences), task, row.preferences, len(row.request), policy)
            groups.append({"task": task, "agents": [{**a, "trial_available": a["id"] not in trial_ids} for a in matches]})
    runs = db.query(AgentExecution).filter_by(discovery_id=row.id, user_id=row.user_id).order_by(AgentExecution.created_at.desc()).all() if row.confirmed else []
    return {"guided_plan": db.get(GuidedPlan, row.id) is not None, "id": row.id, "request": row.request, "preferences": row.preferences,
            "interpretation": row.interpretation, "confirmed": row.confirmed,
            "groups": groups, "runs": [run_payload(run, db) for run in runs]}


@router.get("/catalog")
def public_catalog():
    # Public marketing metadata only: never account trials or server/provider setup.
    return [
        {"id": a.id, "name": a.name, "description": a.description, "capabilities": a.capabilities,
         "accepts": a.accepts, "produces": a.produces, "credit_cost": a.price_units / 10,
         "quality_estimate": a.quality, "latency": f"~{a.latency_seconds} sec",
         "accent": a.accent, "category": a.category}
        for a in REGISTRY
    ]


@router.get("/agents")
def list_agents(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    trials = used_trials(db, user.id)
    return [{**public_agent(agent), "trial_available": agent.id not in trials} for agent in REGISTRY]


@router.get("/wallet")
def read_wallet(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"balance": wallet(db, user.id).balance_units / 10, "initial_balance": 200}


@router.post("/discoveries", status_code=201)
def discover(body: DiscoveryInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    prefs = body.preferences.model_dump()
    try:
        interpretation = interpret(body.request, prefs["input_type"])
    except InterpreterError as exc:
        raise HTTPException(503, str(exc)) from None
    row = DiscoveryRequest(id=str(uuid4()), user_id=user.id, request=body.request, preferences=prefs,
                           interpretation=interpretation, confirmed=False)
    db.add(row)
    db.commit()
    return discovery_payload(db, row)


@router.get("/discoveries/{discovery_id}")
def get_discovery(discovery_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return discovery_payload(db, owned_discovery(db, user.id, discovery_id))


@router.post("/discoveries/{discovery_id}/confirm")
def confirm(discovery_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = owned_discovery(db, user.id, discovery_id)
    if row.interpretation.get("studio_kind"):
        raise HTTPException(409, "Approve the plan in the Studio")
    if row.interpretation.get("status") not in (None, "ready") or not row.interpretation["tasks"]:
        raise HTTPException(422, "No supported tasks were identified")
    row.confirmed = True
    db.commit()
    return discovery_payload(db, row)


def safe_json(value):
    if isinstance(value, dict):
        return {str(k): safe_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [safe_json(v) for v in value]
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


@router.post("/discoveries/{discovery_id}/execute", status_code=201)
def run_agent(
    discovery_id: str, task_id: str = Form(...), agent_id: str = Form(...),
    mode: Literal["trial", "paid"] = Form(...), request_key: UUID = Form(...),
    text: str = Form(default=""), language: Literal["French", "Spanish", "Arabic"] | None = Form(default=None),
    source_run_id: str = Form(default=""), options: str = Form(default="{}"), file: UploadFile | None = File(default=None),
    user: User = Depends(get_current_user), db: Session = Depends(get_db),
):
    row = owned_discovery(db, user.id, discovery_id)
    if not row.interpretation.get("studio_kind") and (db.get(GuidedPlan, discovery_id) is not None or len(row.interpretation["tasks"]) > 1):
        raise HTTPException(409, "Select all agents and use the guided workflow")
    return execute_selected(discovery_id, task_id, agent_id, mode, request_key, text, language,
                            source_run_id, options, file, user, db)


def execute_selected(discovery_id, task_id, agent_id, mode, request_key, text, language,
                     source_run_id, options, file, user, db):
    # Internal shared executor. Guided routes supply frozen selections and verified inputs.
    row = owned_discovery(db, user.id, discovery_id)
    if not row.confirmed:
        raise HTTPException(409, "Confirm your interpretation first")
    task = next((t for t in row.interpretation["tasks"] if t["id"] == task_id), None)
    if not task or agent_id not in {a["id"] for a in rank_agents(task, row.preferences)}:
        raise HTTPException(422, "Agent does not match this confirmed task or budget")
    key = str(request_key)
    previous = db.query(AgentExecution).filter_by(user_id=user.id, request_key=key).first()
    if previous:
        if (previous.discovery_id, previous.task_id, previous.agent_id, previous.mode) != (discovery_id, task_id, agent_id, mode):
            raise HTTPException(409, "Request key already used")
        return run_payload(previous, db)
    agent = AGENTS[agent_id]
    if row.interpretation.get("studio_kind"):
        text, language, approved_options, file = studio.enforce_node(db,row,task,agent_id,mode,request_key)
        options = json.dumps(approved_options)
        source_run_id = ""
    trial_key = f"{user.id}:{agent_id}" if mode == "trial" else None
    if trial_key and agent_id in used_trials(db, user.id):
        raise HTTPException(409, "Your free trial for this agent has already been used")
    charge = 0 if mode == "trial" else agent.price_units
    if wallet(db, user.id).balance_units < charge:
        raise HTTPException(402, "Not enough virtual credits")

    try:
        parsed_options = json.loads(options)
        if len(options) > 4000 or not isinstance(parsed_options, dict):
            raise ValueError()
    except (ValueError, TypeError):
        raise HTTPException(422, "Invalid execution options") from None
    asset = None
    file_types = {"pdf": (".pdf",), "csv": (".csv",), "table": (".csv",".json",".xlsx"), "image": (".png",".jpg",".jpeg",".webp"), "audio": (".wav",".mp3",".m4a",".flac",".ogg"), "zip": (".zip",), "file": ()}
    if task["input_type"] in file_types:
        extensions = file_types[task["input_type"]]
        if not file or not file.filename or (extensions and not file.filename.lower().endswith(extensions)):
            raise HTTPException(422, "Upload a compatible file: " + (", ".join(extensions) or "any file"))
        content = file.file.read(MAX_FILE + 1)
        if not content or len(content) > MAX_FILE:
            raise HTTPException(413, "File must be nonempty and at most 10 MB")
        asset = Asset(file.filename, file.content_type or "", content)
    else:
        if not text.strip() and not source_run_id:
            text = task.get("source_text") or ""
        if source_run_id:
            source = db.get(AgentExecution, source_run_id)
            if not source or source.user_id != user.id or source.discovery_id != discovery_id or source.task_id != task["depends_on"]:
                raise HTTPException(422, "Select a completed result from the prerequisite task")
            text = str(source.result.get("text") or source.result.get("summary") or source.result.get("translation") or "")
        if not text.strip() or len(text) > MAX_TEXT:
            raise HTTPException(422, "Provide 1–100,000 characters of source text")
    language = language or row.interpretation.get("language") or "French"
    candidates = learning.adaptive_rank(rank_agents(task, row.preferences), task, row.preferences,
                                       len(row.request), learning.fit(learning.recent(db, user.id)))
    decision = learning.decision_snapshot(candidates, agent_id, row.preferences)
    # Actual elapsed time covers the selected engine, not the discovery request.
    started = perf_counter()
    def failed_attempt():
        db.add(learning.observation(user.id, None, agent, task, row.preferences, len(row.request),
                                   (perf_counter()-started)*1000, 0, "failed", decision))
        db.commit()

    # The selector is not involved in execution. Only this explicitly requested agent runs.
    try:
        result = safe_json(execute_agent(agent_id, text, asset, language, task["capability"], parsed_options))
    except UtilityError as exc:
        raise HTTPException(422, f"{exc} No credits were charged.") from None
    except AgentProviderError as exc:
        failed_attempt()
        raise HTTPException(503, f"{exc} No credits were charged.") from None
    except Exception:
        failed_attempt()
        raise HTTPException(422, "The agent could not process this input. No credits were charged.") from None

    elapsed_ms = (perf_counter()-started)*1000
    if row.interpretation.get("studio_kind"):
        import hashlib
        source_bytes=content if asset else text.encode("utf-8")
        result["_execution"]={"engine":"OpenAI / tools" if agent_id in studio.OPENAI_IDS else "Local processing",
            "input_type":task["input_type"],"input_name":file.filename if asset else None,"input_bytes":len(source_bytes),
            "input_sha256":hashlib.sha256(source_bytes).hexdigest(),"elapsed_ms":round(elapsed_ms,3),
            "output_bytes":len(json.dumps(result,ensure_ascii=False).encode("utf-8")),
            "output_type":result.get("type","structured result")}
        if file:
            file.file.close()
    # Commit the debit and result together. Concurrent paid runs cannot overspend.
    # A unique trial key enforces one successful trial per account per agent.
    if charge:
        updated = db.execute(update(CreditWallet).where(
            CreditWallet.user_id == user.id, CreditWallet.balance_units >= charge
        ).values(balance_units=CreditWallet.balance_units - charge))
        if updated.rowcount != 1:
            db.rollback()
            raise HTTPException(402, "Not enough virtual credits")
    execution = AgentExecution(id=str(uuid4()), user_id=user.id, discovery_id=discovery_id,
        task_id=task_id, agent_id=agent_id, mode=mode, charged_units=charge,
        trial_key=trial_key, request_key=key, result=result)
    db.add(execution)
    try:
        db.flush()
        db.add(learning.observation(user.id, execution.id, agent, task, row.preferences, len(row.request),
                                    elapsed_ms, charge, "success", decision))
        db.commit()
    except IntegrityError:
        db.rollback()
        existing = db.query(AgentExecution).filter_by(user_id=user.id, request_key=key).first()
        if existing and (existing.discovery_id, existing.task_id, existing.agent_id, existing.mode) == (discovery_id, task_id, agent_id, mode):
            return run_payload(existing, db)
        raise HTTPException(409, "Trial or execution request already used") from None
    return run_payload(execution, db)


@router.get("/executions/{run_id}")
def get_execution(run_id: str, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.get(AgentExecution, run_id)
    if not row or row.user_id != user.id:
        raise HTTPException(404, "Execution not found")
    return run_payload(row, db)


@router.get("/learning", response_model=LearningDashboard)
def learning_dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    return learning.dashboard(learning.recent(db, user.id))


@router.post("/learning/simulate", response_model=SimulationResult)
def learning_simulate(body: SimulationInput, user: User = Depends(get_current_user)):
    return learning.simulate(**body.model_dump())


@router.post("/executions/{run_id}/feedback")
def learning_feedback(run_id: str, body: RatingInput, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    run = db.get(AgentExecution, run_id)
    if not run or run.user_id != user.id:
        raise HTTPException(404, "Execution not found")
    observation = db.query(LearningObservation).filter_by(execution_id=run_id, user_id=user.id).first()
    if not observation:
        raise HTTPException(409, "This run predates learning telemetry")
    # Atomic write: a repeated submission cannot add another learning event.
    if observation.rating is None:
        db.execute(update(LearningObservation).where(LearningObservation.id == observation.id,
            LearningObservation.rating.is_(None)).values(rating=body.rating))
        db.commit()
        db.refresh(observation)
    if observation.rating != body.rating:
        raise HTTPException(409, "Feedback is already recorded for this run")
    return run_payload(run, db)
