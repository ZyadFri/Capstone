"""Run a real translation smoke test with the locally configured OpenAI key."""
from app.services.llm_interpreter import interpret
from app.services.agent_execution import execute_agent
from app.services.agent_orchestrator import rank_agents


def main():
    request = "i need your help in translation a sentence: I eat an apple in spanish"
    result = interpret(request)
    assert result["status"] == "ready", result
    assert result["language"] == "Spanish", result
    task = result["tasks"][0]
    assert task["capability"] == "translate", result
    assert task["source_text"] == "I eat an apple", result
    candidates = rank_agents(task, {"max_credits": 10, "quality_weight": 60, "speed_weight": 50})
    assert candidates and candidates[0]["id"] == "polyglot", candidates
    translation = execute_agent(candidates[0]["id"], task["source_text"], None, result["language"])
    assert translation["translation"].strip().lower() != task["source_text"].lower(), translation
    print("Interpretation and agent ranking passed.")
    print("Agent:", candidates[0]["name"])
    print("Source:", task["source_text"])
    print("Translation:", translation["translation"])


if __name__ == "__main__":
    main()
