from uuid import uuid4
import pytest
from app.services import llm_interpreter as llm
from app.services.agent_orchestrator import rank_agents
from app.services.llm_interpreter import interpret


@pytest.fixture(autouse=True)
def mock_interpretation_model(monkeypatch):
    # Deterministic provider fixtures: no OpenAI calls or credentials in CI.
    def reply(request, input_type):
        responses = {
            "Summarize this text": ("ready", [("summarize", None)], None),
            "Summarize a text": ("ready", [("summarize", None)], None),
            "Summarize a French text": ("ready", [("summarize", None)], None),
            "Analyze this CSV": ("ready", [("analyze_csv", None)], None),
            "Extract this PDF, summarize and translate to French": ("ready", [("extract_pdf", None), ("summarize", 0), ("translate", 1)], "French"),
            "i need your help in translation a sentence: I eat an apple in spanish": ("ready", [("translate", None)], "Spanish"),
            "I need help": ("clarification", [], None),
            "Book a flight": ("unsupported", [], None),
            "Write a high quality novel": ("unsupported", [], None),
        }
        status, tasks, language = responses[request]
        return llm.Interpretation(status=status, summary=request,
            question="What would you like help with?" if status == "clarification" else None,
            tasks=[llm.Task(capability=c, objective=c, depends_on=d, source_text="I eat an apple" if c == "translate" and d is None and "I eat an apple" in request else None) for c,d in tasks],
            language=language, assumptions=[])
    monkeypatch.setattr(llm, "_request_model", reply)
    from app.services import agent_orchestrator
    from pydantic import SecretStr
    monkeypatch.setattr(agent_orchestrator.settings, "OPENAI_API_KEY", SecretStr(""))
    original = agent_orchestrator.availability
    monkeypatch.setattr(agent_orchestrator, "availability", lambda aid: (True, None) if aid == "polyglot" else original(aid))



def test_price_quality_tradeoff():
    task = interpret("Summarize this text", "text")["tasks"][0]
    prefs = {"max_credits": 10, "quality_weight": 0, "speed_weight": 0}
    assert rank_agents(task, prefs)[0]["id"] == "compact-summary"
    assert rank_agents(task, {**prefs, "quality_weight": 100})[0]["id"] == "signal-summary"
    assert [a["id"] for a in rank_agents(task, {**prefs, "max_credits": 1.2, "quality_weight": 100})] == ["compact-summary"]
    assert rank_agents(task, {**prefs, "max_credits": 0.5}) == []


def test_explicit_confirmation_and_execution(client, auth_headers):
    url = "/api/marketplace"
    assert client.get(url + "/wallet", headers=auth_headers).json()["balance"] == 200
    created = client.post(url + "/discoveries", headers=auth_headers, json={"request": "Summarize this text", "preferences": {"input_type": "text"}})
    assert created.status_code == 201
    data = created.json()
    assert not data["confirmed"] and data["groups"] == []
    endpoint = url + "/discoveries/" + data["id"]
    body = {"task_id": "task-1", "agent_id": "compact-summary", "mode": "trial", "request_key": str(uuid4()), "text": "This is a meaningful source sentence containing useful information about research."}
    assert client.post(endpoint + "/execute", headers=auth_headers, data=body).status_code == 409
    assert client.post(endpoint + "/confirm", headers=auth_headers).status_code == 200
    trial = client.post(endpoint + "/execute", headers=auth_headers, data=body)
    assert trial.status_code == 201, trial.text
    assert trial.json()["charged_credits"] == 0
    assert trial.json()["result"]["type"] == "summary"
    assert client.get(url + "/wallet", headers=auth_headers).json()["balance"] == 200
    assert client.post(endpoint + "/execute", headers=auth_headers, data=body).json()["id"] == trial.json()["id"]
    assert client.post(endpoint + "/execute", headers=auth_headers, data={**body, "request_key": str(uuid4())}).status_code == 409
    paid_body = {**body, "mode": "paid", "request_key": str(uuid4())}
    paid = client.post(endpoint + "/execute", headers=auth_headers, data=paid_body)
    assert paid.status_code == 201, paid.text
    assert paid.json()["charged_credits"] == 1.1
    assert client.get(url + "/wallet", headers=auth_headers).json()["balance"] == 198.9
    assert client.post(endpoint + "/execute", headers=auth_headers, data=paid_body).json()["id"] == paid.json()["id"]
    assert client.get(url + "/wallet", headers=auth_headers).json()["balance"] == 198.9
    assert client.get(url + "/executions/" + paid.json()["id"], headers=auth_headers).json()["result"]["type"] == "summary"


def test_unsupported_request_is_not_invented():
    assert interpret("Book a flight", "auto")["tasks"] == []


def test_pdf_to_summary_to_translation_requires_user_execution():
    tasks = interpret("Extract this PDF, summarize and translate to French", "pdf")["tasks"]
    assert [t["capability"] for t in tasks] == ["extract_pdf", "summarize", "translate"]
    assert tasks[1]["depends_on"] == tasks[0]["id"]
    assert tasks[2]["depends_on"] == tasks[1]["id"]

def test_failed_run_and_insufficient_balance_do_not_charge(client, db, test_user, auth_headers):
    from app.db.models import CreditWallet
    base = "/api/marketplace"
    created = client.post(base + "/discoveries", headers=auth_headers, json={"request": "Analyze this CSV", "preferences": {"input_type": "csv"}}).json()
    endpoint = base + "/discoveries/" + created["id"]
    assert client.post(endpoint + "/confirm", headers=auth_headers).status_code == 200
    body = {"task_id": "task-1", "agent_id": "data-scout", "mode": "paid", "request_key": str(uuid4())}
    assert client.post(endpoint + "/execute", headers=auth_headers, data=body).status_code == 422
    assert client.get(base + "/wallet", headers=auth_headers).json()["balance"] == 200
    db.get(CreditWallet, test_user.id).balance_units = 5
    db.commit()
    response = client.post(endpoint + "/execute", headers=auth_headers, data=body, files={"file": ("data.csv", b"a,b\n1,2\n3,4\n", "text/csv")})
    assert response.status_code == 402
    assert client.get(base + "/wallet", headers=auth_headers).json()["balance"] == 0.5


def test_discovery_is_private(client, db, auth_headers):
    from app.db.models import User
    from app.core.security import hash_password, create_access_token
    base = "/api/marketplace"
    original = client.post(base + "/discoveries", headers=auth_headers, json={"request": "Summarize this text"}).json()
    other = User(email="other@example.com", full_name="Other", hashed_password=hash_password("password123"))
    db.add(other)
    db.commit()
    headers = {"Authorization": "Bearer " + create_access_token({"sub": str(other.id)})}
    assert client.get(base + "/discoveries/" + original["id"], headers=headers).status_code == 404
    assert client.post(base + "/discoveries/" + original["id"] + "/confirm", headers=headers).status_code == 404
    assert client.get(base + "/wallet", headers=headers).json()["balance"] == 200


def test_budget_is_strict_and_speed_matters():
    task = interpret("Summarize a text", "text")["tasks"][0]
    assert [a["id"] for a in rank_agents(task, {"max_credits": 1.79, "quality_weight": 100, "speed_weight": 0})] == ["compact-summary"]
    assert rank_agents(task, {"max_credits": 10, "quality_weight": 100, "speed_weight": 100})[0]["id"] == "compact-summary"
    assert interpret("Write a high quality novel", "auto")["tasks"] == []
    assert [t["capability"] for t in interpret("Summarize a French text", "text")["tasks"]] == ["summarize"]

def test_vague_request_never_selects_agent(client, auth_headers):
    base = "/api/marketplace"
    result = client.post(base + "/discoveries", headers=auth_headers, json={"request": "I need help"}).json()
    assert result["interpretation"]["status"] == "clarification"
    assert result["interpretation"]["question"]
    assert not result["interpretation"]["tasks"] and not result["groups"]
    assert client.post(base + "/discoveries/" + result["id"] + "/confirm", headers=auth_headers).status_code == 422
    assert client.get(base + "/wallet", headers=auth_headers).json()["balance"] == 200

def test_translation_request_to_result(client, auth_headers, monkeypatch):
    from app.services import agent_execution
    from pydantic import SecretStr
    import httpx
    import json
    monkeypatch.setattr(agent_execution.settings, "OPENAI_API_KEY", SecretStr("test-only"))
    def translate(url, **kwargs):
        payload = json.loads(kwargs["json"]["messages"][1]["content"])
        assert payload == {"target_language": "Spanish", "source_text": "I eat an apple"}
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": "Como una manzana."}}]})
    monkeypatch.setattr(agent_execution.httpx, "post", translate)
    base = "/api/marketplace"
    request = "i need your help in translation a sentence: I eat an apple in spanish"
    created = client.post(base + "/discoveries", headers=auth_headers, json={"request": request})
    assert created.status_code == 201
    d = created.json()
    assert d["interpretation"]["status"] == "ready"
    assert d["interpretation"]["language"] == "Spanish"
    assert d["interpretation"]["tasks"][0]["source_text"] == "I eat an apple"
    endpoint = base + "/discoveries/" + d["id"]
    confirmed = client.post(endpoint + "/confirm", headers=auth_headers).json()
    assert confirmed["groups"][0]["agents"][0]["id"] == "polyglot"
    run = client.post(endpoint + "/execute", headers=auth_headers, data={"task_id": "task-1", "agent_id": "polyglot", "mode": "trial", "request_key": str(uuid4())})
    assert run.status_code == 201, run.text
    assert run.json()["result"]["translation"] == "Como una manzana."
    assert run.json()["charged_credits"] == 0
    assert client.get(base + "/wallet", headers=auth_headers).json()["balance"] == 200
    monkeypatch.setattr(agent_execution.httpx, "post", lambda *a, **kw: httpx.Response(429))
    failed = client.post(endpoint + "/execute", headers=auth_headers, data={"task_id": "task-1", "agent_id": "polyglot", "mode": "paid", "request_key": str(uuid4())})
    assert failed.status_code == 503
    assert client.get(base + "/wallet", headers=auth_headers).json()["balance"] == 200


def test_public_catalog_exposes_only_marketing_metadata(client):
    response = client.get("/api/marketplace/catalog")
    assert response.status_code == 200
    from app.services.agent_orchestrator import REGISTRY
    agents = response.json()
    assert len(agents) == len(REGISTRY)
    assert len({a["id"] for a in agents}) == len(agents)
    assert all(set(a) == {"id", "name", "description", "capabilities", "accepts", "produces", "credit_cost", "quality_estimate", "latency", "accent", "category"} for a in agents)
    assert client.get("/api/marketplace/agents").status_code in (401, 403)
    assert client.get("/api/marketplace/wallet").status_code in (401, 403)
