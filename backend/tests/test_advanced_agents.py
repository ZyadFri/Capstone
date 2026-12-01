import io
import socket
from uuid import uuid4

import pytest
from PIL import Image

from app.services import advanced_agents as advanced
from app.services.agent_execution import Asset
from app.services.agent_orchestrator import AGENTS, public_agent

ADVANCED_IDS = {
    "multi-agent-researcher", "devpulse-ai", "deep-research", "system-architect",
    "teaching-team", "coding-team", "uiux-feedback", "ai-journalist",
    "meal-planner", "competitor-intelligence", "seo-audit", "meeting-agent",
}


def test_all_advanced_agents_have_typed_contracts():
    assert ADVANCED_IDS <= AGENTS.keys()
    for agent_id in ADVANCED_IDS:
        payload = public_agent(AGENTS[agent_id])
        assert payload["input_schema"]["type"] in {"text", "image"}
        assert payload["output_schema"]["type"] == "object"
        assert payload["provider_status"][0]["provider"] == "OpenAI"
        assert payload["provider_status"][0]["required"] is True


def test_safe_url_rejects_private_network(monkeypatch):
    monkeypatch.setattr(socket, "getaddrinfo", lambda *args, **kwargs: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("127.0.0.1", 80))])
    with pytest.raises(advanced.AdvancedAgentError, match="private"):
        advanced._validate_public_url("http://example.test/admin")
    with pytest.raises(advanced.AdvancedAgentError):
        advanced._validate_public_url("file:///etc/passwd")


def test_all_advanced_workflows_route_real_evidence(monkeypatch):
    calls = []

    def fake_openai(agent_id, request, evidence, image_data=None):
        calls.append((agent_id, request, evidence, image_data))
        return {"type": agent_id.replace("-", "_"), "tool_evidence_count": len(evidence)}

    monkeypatch.setattr(advanced, "_openai", fake_openai)
    monkeypatch.setattr(advanced, "_search", lambda query, limit=5: [{"title": "Public result", "url": "https://example.com/source", "snippet": query}])
    monkeypatch.setattr(advanced, "_page_text", lambda url: {"title": "Fetched page", "url": url, "text": "Public page evidence"})
    monkeypatch.setattr(advanced, "_devpulse", lambda topic: [{"title": "Signal", "url": "https://github.com/example/repo", "snippet": topic}])
    monkeypatch.setattr(advanced, "_meal_sources", lambda query: [{"title": "Recipe", "url": "https://www.themealdb.com/meal/1", "snippet": query}])

    text_requests = {
        "multi-agent-researcher": "Research secure agent design",
        "devpulse-ai": "open source agents",
        "deep-research": "Research small language models",
        "system-architect": "Design a multi-tenant SaaS",
        "teaching-team": "Teach retrieval augmented generation",
        "coding-team": "Create a TypeScript API",
        "ai-journalist": "Write about open source AI",
        "meal-planner": "Plan vegetarian meals",
        "competitor-intelligence": "Compare ExampleCo https://example.com",
        "seo-audit": "Audit https://example.com",
        "meeting-agent": "Prepare a partner meeting",
    }
    for agent_id, request in text_requests.items():
        result = advanced.execute_advanced(agent_id, request, None, {})
        assert result["type"] == agent_id.replace("-", "_")
        assert result["tool_evidence_count"] >= 1

    image = Image.new("RGB", (80, 60), "white")
    buffer = io.BytesIO(); image.save(buffer, "PNG")
    result = advanced.execute_advanced("uiux-feedback", "", Asset("screen.png", "image/png", buffer.getvalue()), {"brief": "Review checkout"})
    assert result["type"] == "uiux_feedback"
    assert calls[-1][3].startswith("data:image/jpeg;base64,")
    assert {call[0] for call in calls} == ADVANCED_IDS


def test_coding_agent_never_executes_code(monkeypatch):
    monkeypatch.setattr(advanced, "_search", lambda *args, **kwargs: [])
    monkeypatch.setattr(advanced, "_openai", lambda agent_id, request, evidence, image_data=None: {"type": "coding_team", "safety_note": "Generated code was not executed."})
    output = advanced.execute_advanced("coding-team", "Write a Python function", None, {})
    assert "not executed" in output["safety_note"]


def test_advanced_agent_approval_billing_and_persistence_smoke(client, auth_headers, monkeypatch):
    from app.api.routes import marketplace
    from app.services import agent_orchestrator

    monkeypatch.setattr(marketplace, "interpret", lambda request, input_type: {
        "status": "ready", "summary": request, "question": None, "language": None,
        "assumptions": [], "method": "test fixture",
        "tasks": [{"id": "task-1", "capability": "research_multi", "label": "Research a topic with multiple roles",
                   "objective": request, "source_text": request, "input_type": "text", "depends_on": None}],
    })
    original_availability = agent_orchestrator.availability
    monkeypatch.setattr(agent_orchestrator, "availability", lambda agent_id: (True, None) if agent_id == "multi-agent-researcher" else original_availability(agent_id))
    monkeypatch.setattr(advanced, "execute_advanced", lambda *args, **kwargs: {
        "type": "multi_agent_researcher", "title": "Verified report", "executed": True,
        "sources": [{"title": "Source", "url": "https://example.com", "note": "Public evidence"}],
    })

    base = "/api/marketplace"
    created = client.post(base + "/discoveries", headers=auth_headers,
                          json={"request": "Research secure agent design", "preferences": {"input_type": "text"}})
    assert created.status_code == 201
    endpoint = base + "/discoveries/" + created.json()["id"]
    trial_body = {"task_id": "task-1", "agent_id": "multi-agent-researcher", "mode": "trial",
                  "request_key": str(uuid4()), "text": "Research secure agent design"}
    assert client.post(endpoint + "/execute", headers=auth_headers, data=trial_body).status_code == 409
    confirmed = client.post(endpoint + "/confirm", headers=auth_headers)
    assert confirmed.status_code == 200
    assert confirmed.json()["groups"][0]["agents"][0]["id"] == "multi-agent-researcher"
    trial = client.post(endpoint + "/execute", headers=auth_headers, data=trial_body)
    assert trial.status_code == 201 and trial.json()["charged_credits"] == 0
    assert trial.json()["result"]["title"] == "Verified report"
    assert client.get(base + "/wallet", headers=auth_headers).json()["balance"] == 200
    paid = client.post(endpoint + "/execute", headers=auth_headers, data={**trial_body, "mode": "paid", "request_key": str(uuid4())})
    assert paid.status_code == 201 and paid.json()["charged_credits"] == 4.8
    assert client.get(base + "/wallet", headers=auth_headers).json()["balance"] == 195.2
    stored = client.get(base + "/executions/" + paid.json()["id"], headers=auth_headers)
    assert stored.status_code == 200 and stored.json()["result"]["type"] == "multi_agent_researcher"
