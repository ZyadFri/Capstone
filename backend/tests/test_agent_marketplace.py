from uuid import uuid4
from app.services.agent_orchestrator import interpret, rank_agents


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
