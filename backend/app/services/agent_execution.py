"""Agent execution only. Discovery never imports or calls this module."""
import io
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pymupdf as fitz
import pandas as pd


@dataclass
class Asset:
    filename: str
    media_type: str
    content: bytes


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


def _summarize(text: str, max_sentences: int = 5) -> dict[str, Any]:
    sentences = _sentences(text)
    if not sentences:
        summary = text.strip()[:1200] or "No readable text was supplied."
        return {"type": "summary", "summary": summary, "key_findings": [summary], "source_characters": len(text)}
    tokens = re.findall(r"[a-zA-Z]{4,}", text.lower())
    stop = {"that", "this", "with", "from", "were", "have", "been", "their", "which", "into", "using", "study", "results", "paper", "also", "than"}
    frequency = Counter(token for token in tokens if token not in stop)
    ranked = sorted(enumerate(sentences), key=lambda item: sum(frequency[word] for word in re.findall(r"[a-zA-Z]{4,}", item[1].lower())) / max(len(item[1].split()), 1), reverse=True)
    chosen_indexes = sorted(index for index, _ in ranked[:max_sentences])
    chosen = [sentences[index] for index in chosen_indexes]
    return {"type": "summary", "summary": " ".join(chosen[:min(3, max_sentences)]), "key_findings": chosen, "source_characters": len(text), "method": "extractive-frequency"}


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



def execute_agent(agent_id: str, text: str, asset: Asset | None, language: str) -> dict[str, Any]:
    if agent_id == "paper-dataset" and asset:
        return _extract_pdf(asset)
    if agent_id == "data-scout" and asset:
        return _analyze_csv(asset)
    if agent_id == "signal-summary" and text:
        return _summarize(text, 5)
    if agent_id == "compact-summary" and text:
        return _summarize(text, 2)
    if agent_id == "polyglot" and text:
        return _translate(text, language)
    raise ValueError("The selected agent needs a compatible input")
