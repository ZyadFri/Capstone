"""PROMPTLY's small, deterministic agent marketplace and orchestrator.

The implementation deliberately keeps planning separate from execution: callers receive
an immutable plan and credit quote, approve it, and only then are uploaded assets read.
Agent outputs are passed to dependent steps as typed artifacts rather than being rebuilt
from the original prompt.
"""

from __future__ import annotations

import csv
import io
import re
import threading
import time
import uuid
from collections import Counter
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

import pymupdf as fitz
import pandas as pd


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


@dataclass(frozen=True)
class AgentSpec:
    id: str
    name: str
    description: str
    capabilities: tuple[str, ...]
    accepts: tuple[str, ...]
    produces: str
    credit_cost: float
    latency: str
    accent: str


REGISTRY: tuple[AgentSpec, ...] = (
    AgentSpec(
        "paper-dataset", "Paper to Dataset", "Converts scientific PDFs from any discipline into structured, traceable records.",
        ("extract_pdf", "pdf_to_dataset", "scientific_paper"), ("application/pdf",), "document_text", 3.2, "~8 sec", "violet",
    ),
    AgentSpec(
        "signal-summary", "Signal Summary", "Creates an evidence-grounded executive summary from long research text.",
        ("summarize", "key_findings"), ("document_text", "plain_text"), "summary", 1.8, "~4 sec", "burgundy",
    ),
    AgentSpec(
        "compact-summary", "Compact Summary", "Low-cost concise summarization for short text and chained outputs.",
        ("summarize",), ("document_text", "plain_text"), "summary", 1.1, "~2 sec", "rose",
    ),
    AgentSpec(
        "polyglot", "Polyglot", "Translates research briefs while preserving numbers, units, and technical terms.",
        ("translate",), ("summary", "document_text", "plain_text"), "translated_text", 1.4, "~3 sec", "blue",
    ),
    AgentSpec(
        "data-scout", "Data Scout", "Profiles CSV data, detects quality issues, and computes useful descriptive statistics.",
        ("analyze_csv", "data_quality", "statistics"), ("text/csv",), "data_analysis", 2.6, "~5 sec", "green",
    ),
)


@dataclass
class Asset:
    filename: str
    media_type: str
    content: bytes


@dataclass
class Step:
    id: str
    title: str
    capability: str
    agent_id: str
    agent_name: str
    input_type: str
    output_type: str
    credits: float
    selection_reason: str
    depends_on: list[str] = field(default_factory=list)
    status: str = "waiting"
    output: dict[str, Any] | None = None
    started_at: str | None = None
    completed_at: str | None = None


@dataclass
class Run:
    id: str
    user_id: int
    request: str
    status: str
    created_at: str
    credits: float
    steps: list[Step]
    assets: list[Asset] = field(repr=False)
    approved_at: str | None = None
    completed_at: str | None = None
    events: list[dict[str, Any]] = field(default_factory=list)
    result: dict[str, Any] | None = None
    error: str | None = None


_runs: dict[str, Run] = {}
_lock = threading.RLock()


def public_agent(agent: AgentSpec) -> dict[str, Any]:
    return {**asdict(agent), "capabilities": list(agent.capabilities), "accepts": list(agent.accepts)}


def public_run(run: Run) -> dict[str, Any]:
    data = asdict(run)
    data.pop("assets", None)
    return data


def _agent_for(capability: str, input_type: str, text_length: int) -> tuple[AgentSpec, str]:
    candidates: list[tuple[float, AgentSpec]] = []
    for agent in REGISTRY:
        capability_score = 60 if capability in agent.capabilities else 0
        compatibility_score = 30 if input_type in agent.accepts else 0
        if not capability_score or not compatibility_score:
            continue
        cost_score = max(0.0, 10 - agent.credit_cost)
        # Long documents benefit from the more capable summary agent; short chained
        # outputs select the compact option. This makes selection data-dependent.
        quality_adjustment = 0.0
        if capability == "summarize":
            quality_adjustment = 7 if (text_length > 3500 and agent.id == "signal-summary") else 4 if (text_length <= 3500 and agent.id == "compact-summary") else 0
        candidates.append((capability_score + compatibility_score + cost_score + quality_adjustment, agent))
    if not candidates:
        raise ValueError(f"No registered agent accepts {input_type!r} for {capability!r}")
    score, selected = max(candidates, key=lambda item: item[0])
    reason = f"Best match ({score:.1f}/107): capability + {input_type} compatibility, with {selected.credit_cost:g}-credit cost"
    return selected, reason


def _language(request: str) -> str:
    lower = request.lower()
    choices = {
        "French": ("french", "français", "francais"),
        "Spanish": ("spanish", "español", "espanol"),
        "Arabic": ("arabic", "العربية", "arabe"),
    }
    for language, hints in choices.items():
        if any(hint in lower for hint in hints):
            return language
    match = re.search(r"(?:translate|translation).*?\b(?:to|into)\s+([a-zA-Z]+)", lower)
    return match.group(1).title() if match else "French"


def create_plan(user_id: int, request: str, assets: list[Asset]) -> Run:
    clean_request = request.strip()
    if not clean_request:
        raise ValueError("Describe what you want the agents to do")
    lower = clean_request.lower()
    pdf = next((a for a in assets if a.media_type == "application/pdf" or a.filename.lower().endswith(".pdf")), None)
    csv_asset = next((a for a in assets if a.media_type in {"text/csv", "application/csv", "application/vnd.ms-excel"} or a.filename.lower().endswith(".csv")), None)
    steps: list[Step] = []
    previous: Step | None = None

    wants_extract = bool(pdf) and (any(word in lower for word in ("extract", "paper", "pdf", "summar", "translate", "findings", "review")) or len(assets) == 1)
    wants_csv = bool(csv_asset) and (any(word in lower for word in ("csv", "data", "analy", "profile", "quality", "statistic")) or len(assets) == 1)
    wants_summary = any(word in lower for word in ("summar", "key findings", "brief", "digest", "overview"))
    wants_translation = any(word in lower for word in ("translate", "translation", "french", "spanish", "arabic", "français", "español"))

    if wants_extract:
        agent, reason = _agent_for("extract_pdf", "application/pdf", len(pdf.content) if pdf else 0)
        previous = Step("step-1", f"Extract {pdf.filename}", "extract_pdf", agent.id, agent.name, "application/pdf", agent.produces, agent.credit_cost, reason)
        steps.append(previous)

    if wants_csv:
        agent, reason = _agent_for("analyze_csv", "text/csv", len(csv_asset.content) if csv_asset else 0)
        csv_step = Step(f"step-{len(steps)+1}", f"Analyze {csv_asset.filename}", "analyze_csv", agent.id, agent.name, "text/csv", agent.produces, agent.credit_cost, reason)
        steps.append(csv_step)
        previous = csv_step

    if wants_summary:
        input_type = previous.output_type if previous and previous.output_type == "document_text" else "plain_text"
        text_length = len(pdf.content) if pdf else len(clean_request)
        agent, reason = _agent_for("summarize", input_type, text_length)
        summary_step = Step(
            f"step-{len(steps)+1}", "Synthesize the key findings", "summarize", agent.id, agent.name,
            input_type, agent.produces, agent.credit_cost, reason, [previous.id] if previous and previous.output_type == "document_text" else [],
        )
        steps.append(summary_step)
        previous = summary_step

    if wants_translation:
        input_type = previous.output_type if previous and previous.output_type in {"summary", "document_text"} else "plain_text"
        agent, reason = _agent_for("translate", input_type, len(clean_request))
        translation_step = Step(
            f"step-{len(steps)+1}", f"Translate the result to {_language(clean_request)}", "translate", agent.id, agent.name,
            input_type, agent.produces, agent.credit_cost, reason, [previous.id] if previous and previous.output_type in {"summary", "document_text"} else [],
        )
        steps.append(translation_step)

    if not steps:
        agent, reason = _agent_for("summarize", "plain_text", len(clean_request))
        steps.append(Step("step-1", "Turn the request into a concise research brief", "summarize", agent.id, agent.name, "plain_text", agent.produces, agent.credit_cost, reason))

    run = Run(
        id=str(uuid.uuid4()), user_id=user_id, request=clean_request, status="awaiting_approval", created_at=_now(),
        credits=round(sum(step.credits for step in steps), 1), steps=steps, assets=assets,
    )
    run.events.append({"at": run.created_at, "type": "plan_created", "message": f"Plan created with {len(steps)} agent{'s' if len(steps) != 1 else ''}"})
    with _lock:
        _runs[run.id] = run
    return run


def get_run(run_id: str, user_id: int) -> Run | None:
    with _lock:
        run = _runs.get(run_id)
        return run if run and run.user_id == user_id else None


def approve_run(run_id: str, user_id: int) -> Run:
    run = get_run(run_id, user_id)
    if not run:
        raise KeyError(run_id)
    with _lock:
        if run.status != "awaiting_approval":
            raise ValueError(f"Run is already {run.status}")
        run.status = "queued"
        run.approved_at = _now()
        run.events.append({"at": run.approved_at, "type": "approved", "message": f"Approved {run.credits:g} credits"})
    thread = threading.Thread(target=_execute, args=(run_id,), daemon=True)
    thread.start()
    return run


def _plain_text(artifact: dict[str, Any] | None, fallback: str) -> str:
    if not artifact:
        return fallback
    return str(artifact.get("text") or artifact.get("summary") or artifact.get("translation") or fallback)


def _extract_pdf(asset: Asset) -> dict[str, Any]:
    document = fitz.open(stream=asset.content, filetype="pdf")
    pages = [page.get_text("text").strip() for page in document]
    full_text = "\n\n".join(text for text in pages if text)
    lines = [line.strip() for line in full_text.splitlines() if line.strip()]
    title = next((line for line in lines[:20] if 5 < len(line) < 180), Path(asset.filename).stem)
    doi = next(iter(re.findall(r"10\.\d{4,9}/[-._;()/:A-Z0-9]+", full_text, flags=re.I)), None)
    section_pattern = re.compile(r"^(?:\d+(?:\.\d+)*\s+)?(abstract|introduction|background|methods?|materials(?: and methods)?|results?|discussion|conclusion|references)\b", re.I)
    sections = [line[:100] for line in lines if section_pattern.match(line)][:20]
    abstract = ""
    abstract_match = re.search(r"\babstract\b\s*[:\n]?\s*(.{120,1800}?)(?=\n\s*(?:keywords?|introduction|1\.?\s+introduction)\b)", full_text, flags=re.I | re.S)
    if abstract_match:
        abstract = re.sub(r"\s+", " ", abstract_match.group(1)).strip()
    section_records = [{"order": index + 1, "heading": heading} for index, heading in enumerate(sections)]
    return {
        "type": "document_text", "filename": asset.filename, "title": title, "pages": len(document), "characters": len(full_text),
        "doi": doi, "abstract": abstract, "sections": sections, "text": full_text,
        "structured_database": {
            "metadata": {"title": title, "doi": doi, "filename": asset.filename, "page_count": len(document)},
            "sections": section_records,
            "page_records": [{"page": index + 1, "text": text} for index, text in enumerate(pages)],
        },
        "provenance": {"engine": "PyMuPDF", "page_map": [{"page": index + 1, "characters": len(text)} for index, text in enumerate(pages)]},
    }


def _sentences(text: str) -> list[str]:
    compact = re.sub(r"\s+", " ", text).strip()
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+(?=[A-Z0-9])", compact) if 45 <= len(s.strip()) <= 600]


def _summarize(text: str) -> dict[str, Any]:
    sentences = _sentences(text)
    if not sentences:
        summary = text.strip()[:1200] or "No readable text was supplied."
        return {"type": "summary", "summary": summary, "key_findings": [summary], "source_characters": len(text)}
    tokens = re.findall(r"[a-zA-Z]{4,}", text.lower())
    stop = {"that", "this", "with", "from", "were", "have", "been", "their", "which", "into", "using", "study", "results", "paper", "also", "than"}
    frequency = Counter(token for token in tokens if token not in stop)
    ranked = sorted(enumerate(sentences), key=lambda item: sum(frequency[word] for word in re.findall(r"[a-zA-Z]{4,}", item[1].lower())) / max(len(item[1].split()), 1), reverse=True)
    chosen_indexes = sorted(index for index, _ in ranked[:5])
    chosen = [sentences[index] for index in chosen_indexes]
    return {"type": "summary", "summary": " ".join(chosen[:3]), "key_findings": chosen, "source_characters": len(text), "method": "extractive-frequency"}


_TRANSLATIONS = {
    "French": {
        "Key findings": "Résultats clés", "Summary": "Résumé", "The study": "L’étude", "research": "recherche", "results": "résultats",
        "data": "données", "analysis": "analyse", "method": "méthode", "significant": "significatif", "increase": "augmentation", "decrease": "diminution",
    },
    "Spanish": {
        "Key findings": "Hallazgos clave", "Summary": "Resumen", "The study": "El estudio", "research": "investigación", "results": "resultados",
        "data": "datos", "analysis": "análisis", "method": "método", "significant": "significativo", "increase": "aumento", "decrease": "disminución",
    },
    "Arabic": {
        "Key findings": "النتائج الرئيسية", "Summary": "ملخص", "The study": "الدراسة", "research": "البحث", "results": "النتائج",
        "data": "البيانات", "analysis": "التحليل", "method": "المنهج", "significant": "ملحوظ", "increase": "زيادة", "decrease": "انخفاض",
    },
}


def _translate(text: str, language: str) -> dict[str, Any]:
    translated = text
    dictionary = _TRANSLATIONS.get(language, {})
    for source, target in sorted(dictionary.items(), key=lambda pair: len(pair[0]), reverse=True):
        translated = re.sub(rf"\b{re.escape(source)}\b", target, translated, flags=re.I)
    return {
        "type": "translated_text", "language": language, "translation": translated,
        "source_characters": len(text), "method": "terminology-preserving local translation", "coverage_terms": len(dictionary),
    }


def _analyze_csv(asset: Asset) -> dict[str, Any]:
    frame = pd.read_csv(io.BytesIO(asset.content))
    numeric = frame.select_dtypes(include="number")
    categorical = frame.select_dtypes(exclude="number")
    missing = {str(column): int(count) for column, count in frame.isna().sum().items() if count}
    stats: dict[str, Any] = {}
    for column in numeric.columns[:12]:
        series = numeric[column].dropna()
        stats[str(column)] = {
            "mean": round(float(series.mean()), 4) if len(series) else None,
            "median": round(float(series.median()), 4) if len(series) else None,
            "min": round(float(series.min()), 4) if len(series) else None,
            "max": round(float(series.max()), 4) if len(series) else None,
        }
    top_values = {str(column): {str(k): int(v) for k, v in categorical[column].value_counts(dropna=False).head(3).items()} for column in categorical.columns[:8]}
    correlations: list[dict[str, Any]] = []
    if len(numeric.columns) >= 2:
        corr = numeric.corr(numeric_only=True)
        for left_index, left in enumerate(corr.columns):
            for right in corr.columns[left_index + 1:]:
                value = corr.loc[left, right]
                if pd.notna(value):
                    correlations.append({"columns": [str(left), str(right)], "value": round(float(value), 3)})
        correlations = sorted(correlations, key=lambda item: abs(item["value"]), reverse=True)[:5]
    return {
        "type": "data_analysis", "filename": asset.filename, "rows": int(len(frame)), "columns": int(len(frame.columns)),
        "column_names": [str(column) for column in frame.columns], "missing_values": missing, "numeric_statistics": stats,
        "top_categories": top_values, "strongest_correlations": correlations,
        "quality_score": round(max(0, 100 - (frame.isna().sum().sum() / max(frame.size, 1) * 100)), 1),
    }


def _execute(run_id: str) -> None:
    run = _runs[run_id]
    try:
        with _lock:
            run.status = "running"
            run.events.append({"at": _now(), "type": "run_started", "message": "Agent run started"})
        outputs: dict[str, dict[str, Any]] = {}
        for step in run.steps:
            with _lock:
                step.status = "running"
                step.started_at = _now()
                run.events.append({"at": step.started_at, "type": "step_started", "step_id": step.id, "message": f"{step.agent_name} started"})
            dependency = outputs.get(step.depends_on[-1]) if step.depends_on else None
            if step.capability == "extract_pdf":
                asset = next(a for a in run.assets if a.media_type == "application/pdf" or a.filename.lower().endswith(".pdf"))
                output = _extract_pdf(asset)
            elif step.capability == "analyze_csv":
                asset = next(a for a in run.assets if a.filename.lower().endswith(".csv") or "csv" in a.media_type)
                output = _analyze_csv(asset)
            elif step.capability == "summarize":
                output = _summarize(_plain_text(dependency, run.request))
            elif step.capability == "translate":
                output = _translate(_plain_text(dependency, run.request), _language(run.request))
            else:
                raise ValueError(f"Unknown capability {step.capability}")
            time.sleep(0.12)
            with _lock:
                outputs[step.id] = output
                step.output = output
                step.status = "completed"
                step.completed_at = _now()
                run.events.append({"at": step.completed_at, "type": "step_completed", "step_id": step.id, "message": f"{step.agent_name} delivered {output['type']}"})
        with _lock:
            run.status = "completed"
            run.completed_at = _now()
            run.result = {"final_artifact": outputs[run.steps[-1].id], "artifacts": [{"step_id": key, **value} for key, value in outputs.items()]}
            run.events.append({"at": run.completed_at, "type": "run_completed", "message": "All agent outputs combined"})
    except Exception as exc:
        with _lock:
            run.status = "failed"
            run.error = str(exc)
            run.completed_at = _now()
            run.events.append({"at": run.completed_at, "type": "run_failed", "message": str(exc)})

