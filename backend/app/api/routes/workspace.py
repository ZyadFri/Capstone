"""Private, lightweight history projections; never load output artifacts or saved input files."""
from collections import defaultdict
from datetime import timezone

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.api.routes.marketplace import wallet
from app.db.database import get_db
from app.db.models import AgentExecution, DiscoveryRequest, GuidedPlan, User
from app.services.agent_orchestrator import AGENTS

router = APIRouter(prefix="/workspace", tags=["Personal workspace"])


def stamp(value):
    return value.replace(tzinfo=timezone.utc).isoformat() if value.tzinfo is None else value.isoformat()


def name(agent_id):
    agent = AGENTS.get(agent_id)
    return agent.name if agent else agent_id


def entry(id, kind, title, agents, completed, total, units, created_at, updated_at, href):
    status = "completed" if total and completed >= total else "in_progress" if completed else "not_started"
    return {"id": id, "kind": kind, "title": title[:1000], "agents": agents, "completed": completed,
            "total": total, "status": status, "charged_credits": units/10,
            "created_at": stamp(created_at), "updated_at": stamp(updated_at), "href": href}


@router.get("")
def my_workspace(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    # Use only scalar metadata: neither AgentExecution.result nor GuidedPlan.inputs
    # is selected. There is no per-row lookup and no base64 payload in the response.
    d = DiscoveryRequest
    g = GuidedPlan
    e = AgentExecution
    discoveries = db.query(d.id, d.request, d.interpretation, d.created_at).filter(d.user_id == user.id).all()
    guided = {p.discovery_id: p for p in db.query(g.discovery_id, g.selections, g.created_at)
              .filter(g.user_id == user.id).all()}
    runs = db.query(e.id, e.discovery_id, e.task_id, e.agent_id, e.charged_units, e.created_at)        .filter(e.user_id == user.id).order_by(e.created_at.asc(), e.id.asc()).all()
    by_discovery = defaultdict(list)
    for run in runs:
        by_discovery[run.discovery_id].append(run)
    history = []
    for row in discoveries:
        related = by_discovery[row.id]
        plan = guided.get(row.id)
        kind = row.interpretation.get("studio_kind")
        if plan or kind in ("workflow", "arena"):
            choices = plan.selections if plan else row.interpretation.get("tasks", [])
            keys = {s["task_id"] if plan else s["id"] for s in choices}
            matching = [r for r in related if r.task_id in keys]
            count = len({r.task_id for r in matching})
            created = plan.created_at if plan else row.created_at
            updated = max([created] + [r.created_at for r in matching])
            href = ("/marketplace/guided/" + row.id if plan else
                    ("/arena" if kind == "arena" else "/workflow") + "?plan=" + row.id)
            title = row.request if plan else row.interpretation.get("summary") or "Untitled studio plan"
            history.append(entry(row.id, "guided" if plan else kind, title,
                           [s.get("agent_name") or name(s["agent_id"]) for s in choices],
                           count, len(choices), sum(r.charged_units for r in matching), created, updated, href))
        else:
            # Old individual runs remain directly accessible; unselected requests are not saved workflows.
            for run in related:
                history.append(entry(run.id, "individual", row.request, [name(run.agent_id)],
                               1, 1, run.charged_units, run.created_at, run.created_at,
                               "/marketplace/results/" + run.id))
    history.sort(key=lambda h: (h["updated_at"], h["id"]), reverse=True)
    workflows = [h for h in history if h["kind"] != "individual"]
    stats = {"total_workflows": len(workflows), "completed": sum(h["status"] == "completed" for h in workflows),
             "in_progress": sum(h["status"] == "in_progress" for h in workflows),
             "not_started": sum(h["status"] == "not_started" for h in workflows),
             "individual_runs": len(history)-len(workflows), "credits_spent": sum(r.charged_units for r in runs)/10,
             "balance": wallet(db, user.id).balance_units/10}
    return {"stats": stats, "history": history}
