"""Pure request interpretation and agent ranking. No execution or billing."""
from dataclasses import dataclass, asdict
import re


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
    AgentSpec("polyglot", "Polyglot", "Experimental glossary-based translation; replaces known terms, not full fluent translation.", ("translate",), ("text",), "translated_text", 14, 0.35, 3, "blue"),
    AgentSpec("data-scout", "Data Scout", "CSV profiling, missing values, descriptive statistics and correlations.", ("analyze_csv",), ("csv",), "data_analysis", 26, 0.85, 5, "green"),
)
AGENTS = {agent.id: agent for agent in REGISTRY}
LABELS = {"extract_pdf": "Extract a PDF", "summarize": "Summarize text", "translate": "Translate text", "analyze_csv": "Analyze CSV data"}


def public_agent(agent: AgentSpec) -> dict:
    return {**asdict(agent), "credit_cost": agent.price_units / 10,
            "quality_estimate": agent.quality, "latency": f"~{agent.latency_seconds} sec"}


def interpret(request: str, input_type: str = "auto") -> dict:
    lower = request.lower()
    pdf = input_type == "pdf" or (input_type == "auto" and bool(re.search(r"\b(pdf|paper|article|document)\b", lower)))
    csv = input_type == "csv" or (input_type == "auto" and bool(re.search(r"\b(csv|spreadsheet|dataset)\b", lower)))
    summarize = bool(re.search(r"summar|résum|key findings|digest|brief|overview|synth[èe]se|condense", lower))
    translate = bool(re.search(r"translat|tradui|traduction|(?:in|into|to|en)\s+(?:french|spanish|arabic|français|español|العربية)", lower))
    extract = bool(re.search(r"extract|extraire|extraction|parse|read.*pdf", lower))
    analyze = bool(re.search(r"analy[sz]|analys|statistic|correlat|quality|profil|missing", lower))
    tasks = []
    def add(capability, source, dependency=None):
        item = {"id": f"task-{len(tasks)+1}", "capability": capability, "label": LABELS[capability], "input_type": source, "depends_on": dependency}
        tasks.append(item)
        return item["id"]

    pdf_task = add("extract_pdf", "pdf") if pdf and (extract or summarize or translate or not csv) else None
    if csv and (analyze or not pdf):
        add("analyze_csv", "csv")
    summary_task = add("summarize", "text", pdf_task) if summarize else None
    if translate:
        add("translate", "text", summary_task or pdf_task)
    if not tasks and extract and input_type == "auto":
        add("extract_pdf", "pdf")
    if not tasks and analyze and input_type == "auto" and re.search(r"\b(data|statistics|correlations|missing values)\b", lower):
        add("analyze_csv", "csv")
    language = next((label for label, words in [
        ("French", ("french", "français", "francais")),
        ("Spanish", ("spanish", "español", "espanol")),
        ("Arabic", ("arabic", "arabe", "العربية")),
    ] if any(w in lower for w in words)), None)
    assumptions = []
    if translate and not language:
        assumptions.append("Select a supported translation language when running the agent.")
    if not tasks:
        assumptions.append("No supported capability was recognized. Rephrase your request or choose a source format.")
    if pdf_task and (summarize or translate):
        assumptions.append("PDF extraction is recommended first; later text agents can use its output, but you choose and run each agent yourself.")
    return {"tasks": tasks, "language": language, "assumptions": assumptions, "method": "rule-based interpretation"}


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
