import json
import httpx
import pytest
from pydantic import SecretStr
from app.services import llm_interpreter as llm


def test_openai_request_and_structured_result(monkeypatch):
    monkeypatch.setattr(llm.settings, "OPENAI_API_KEY", SecretStr("test-only-not-a-real-key"))
    def post(url, **kwargs):
        assert url == "https://api.openai.com/v1/chat/completions"
        assert kwargs["headers"]["Authorization"] == "Bearer test-only-not-a-real-key"
        body = kwargs["json"]
        assert body["response_format"]["json_schema"]["strict"]
        assert body["store"] is False
        assert json.loads(body["messages"][1]["content"])["request"] == "I need help"
        data = {"status": "clarification", "summary": "Goal unclear", "question": "What do you need help with?", "tasks": [], "language": None, "assumptions": []}
        return httpx.Response(200, json={"choices": [{"finish_reason": "stop", "message": {"content": json.dumps(data)}}]})
    monkeypatch.setattr(llm.httpx, "post", post)
    result = llm.interpret("I need help")
    assert result["status"] == "clarification" and not result["tasks"]


@pytest.mark.parametrize("status", [401, 403, 429, 500])
def test_provider_error_never_falls_back(monkeypatch, status):
    monkeypatch.setattr(llm.settings, "OPENAI_API_KEY", SecretStr("test-only"))
    monkeypatch.setattr(llm.httpx, "post", lambda *a, **k: httpx.Response(status, text="sensitive provider error"))
    with pytest.raises(llm.InterpreterError) as exc:
        llm.interpret("Summarize a paper")
    assert "sensitive provider error" not in str(exc.value)


def test_no_key_fails_explicitly(monkeypatch):
    monkeypatch.setattr(llm.settings, "OPENAI_API_KEY", SecretStr(""))
    with pytest.raises(llm.InterpreterError, match="not configured"):
        llm.interpret("I need help")
