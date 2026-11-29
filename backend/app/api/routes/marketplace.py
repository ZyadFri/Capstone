from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status

from app.api.deps import get_current_user
from app.db.models import User
from app.services.agent_orchestrator import (
    Asset,
    REGISTRY,
    approve_run,
    create_plan,
    get_run,
    public_agent,
    public_run,
)

router = APIRouter(prefix="/marketplace", tags=["AI agent marketplace"])


@router.get("/agents")
def list_agents(_: User = Depends(get_current_user)):
    return [public_agent(agent) for agent in REGISTRY]


@router.post("/plans", status_code=status.HTTP_201_CREATED)
async def plan_request(
    request: str = Form(...),
    files: list[UploadFile] = File(default=[]),
    user: User = Depends(get_current_user),
):
    if len(files) > 5:
        raise HTTPException(status_code=400, detail="Attach at most five files")
    assets: list[Asset] = []
    for upload in files:
        content = await upload.read()
        if len(content) > 50 * 1024 * 1024:
            raise HTTPException(status_code=413, detail=f"{upload.filename} exceeds 50 MB")
        assets.append(Asset(upload.filename or "attachment", upload.content_type or "application/octet-stream", content))
    try:
        return public_run(create_plan(user.id, request, assets))
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/runs/{run_id}")
def read_run(run_id: str, user: User = Depends(get_current_user)):
    run = get_run(run_id, user.id)
    if not run:
        raise HTTPException(status_code=404, detail="Run not found")
    return public_run(run)


@router.post("/runs/{run_id}/approve", status_code=status.HTTP_202_ACCEPTED)
def approve(run_id: str, user: User = Depends(get_current_user)):
    try:
        return public_run(approve_run(run_id, user.id))
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="Run not found") from exc
    except ValueError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc

