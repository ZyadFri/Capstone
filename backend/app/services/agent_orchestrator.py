"""Pure request interpretation and agent ranking. No execution or billing."""
from dataclasses import dataclass, asdict


@dataclass(frozen=True)
class AgentSpec:
    id: str
    name: str
    description: str
    capabilities: tuple[str, ...]
    accepts: tuple[str, ...]
    produces: str
    price_units: int
    quality: float
    latency_seconds: int
    accent: str


REGISTRY = (
    AgentSpec("paper-dataset", "Paper to Dataset", "Extracts text, metadata, sections and page provenance from scientific PDFs.", ("extract_pdf",), ("pdf",), "document_text", 32, 0.85, 8, "violet"),
    AgentSpec("signal-summary", "Signal Summary", "Detailed extractive summary with up to five key sentences.", ("summarize",), ("text",), "summary", 18, 0.85, 4, "burgundy"),
    AgentSpec("compact-summary", "Compact Summary", "Budget-friendly extractive summary with up to two key sentences.", ("summarize",), ("text",), "summary", 11, 0.65, 2, "rose"),
    AgentSpec("polyglot", "Polyglot", "Translates complete sentences and documents into French, Spanish or Arabic using an OpenAI language model.", ("translate",), ("text",), "translated_text", 14, 0.85, 3, "blue"),
    AgentSpec("data-scout", "Data Scout", "CSV profiling, missing values, descriptive statistics and correlations.", ("analyze_csv",), ("csv",), "data_analysis", 26, 0.85, 5, "green"),
)
AGENTS = {agent.id: agent for agent in REGISTRY}
LABELS = {"extract_pdf": "Extract a PDF", "summarize": "Summarize text", "translate": "Translate text", "analyze_csv": "Analyze CSV data"}


def public_agent(agent: AgentSpec) -> dict:
    return {**asdict(agent), "credit_cost": agent.price_units / 10,
            "quality_estimate": agent.quality, "latency": f"~{agent.latency_seconds} sec"}


def rank_agents(task: dict, preferences: dict) -> list[dict]:
    candidates = [a for a in REGISTRY if task["capability"] in a.capabilities and task["input_type"] in a.accepts and a.price_units / 10 <= preferences["max_credits"]]
    if not candidates:
        return []
    def scale(value, values, inverse=False):
        lo, hi = min(values), max(values)
        if lo == hi:
            return 1.0
        norm = (value - lo) / (hi - lo)
        return 1 - norm if inverse else norm
    q = preferences["quality_weight"] / 100
    speed = preferences["speed_weight"] / 100
    output = []
    for agent in candidates:
        quality = scale(agent.quality, [a.quality for a in candidates])
        affordability = scale(agent.price_units, [a.price_units for a in candidates], True)
        fast = scale(agent.latency_seconds, [a.latency_seconds for a in candidates], True)
        score = (1-speed)*(q*quality+(1-q)*affordability)+speed*fast
        output.append({**public_agent(agent), "match_score": round(score*100, 1),
                       "selection_reason": "Matches the required capability and input, within your price cap. Ranked using your quality, price and speed preferences."})
    return sorted(output, key=lambda a: (-a["match_score"], a["price_units"], a["id"]))
