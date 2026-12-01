"""Pure request interpretation and agent ranking. No execution or billing."""
from dataclasses import dataclass, asdict
import importlib.util
import os
import shutil
from pathlib import Path
from app.core.config import settings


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
    category: str = "documents"


REGISTRY = (
    AgentSpec("paper-dataset", "Paper to Dataset", "Extracts text, metadata, sections and page provenance from scientific PDFs.", ("extract_pdf",), ("pdf",), "document_text", 32, 0.85, 8, "violet"),
    AgentSpec("signal-summary", "Signal Summary", "Detailed extractive summary with up to five key sentences.", ("summarize",), ("text",), "summary", 18, 0.85, 4, "burgundy"),
    AgentSpec("compact-summary", "Compact Summary", "Budget-friendly extractive summary with up to two key sentences.", ("summarize",), ("text",), "summary", 11, 0.65, 2, "rose"),
    AgentSpec("polyglot", "Polyglot", "Translates complete sentences and documents into French, Spanish or Arabic using an OpenAI language model.", ("translate",), ("text",), "translated_text", 14, 0.85, 3, "blue"),
    AgentSpec("data-scout", "Data Scout", "CSV profiling, missing values, descriptive statistics and correlations.", ("analyze_csv",), ("csv",), "data_analysis", 26, 0.85, 5, "green", "data"),
    AgentSpec("vision-scan", "VisionScan", "Extract English text from an image with Tesseract OCR.", ("ocr",), ("image",), "document_text", 15, 0.78, 5, "burgundy", "vision"),
    AgentSpec("pdf-studio", "PDF Studio", "Split or compress a PDF; merge PDFs from a ZIP archive.", ("pdf_split", "pdf_compress", "pdf_merge",), ("pdf", "zip",), "file", 18, 0.9, 3, "burgundy", "documents"),
    AgentSpec("pixel-forge", "PixelForge", "Resize, compress and convert PNG, JPEG and WebP images.", ("image_resize", "image_compress", "image_convert",), ("image",), "file", 10, 0.9, 2, "burgundy", "vision"),
    AgentSpec("data-clean", "DataClean", "Remove duplicate rows and optionally remove or fill missing values in CSV files.", ("clean_csv",), ("csv",), "file", 15, 0.75, 2, "burgundy", "data"),
    AgentSpec("chart-craft", "ChartCraft", "Create a bar, line, scatter or histogram chart from CSV data.", ("chart_csv",), ("csv",), "file", 20, 0.85, 4, "burgundy", "data"),
    AgentSpec("file-convert", "FileConvert", "Convert CSV, JSON records and Excel workbooks between formats.", ("convert_table",), ("table", "csv",), "file", 12, 0.9, 2, "burgundy", "data"),
    AgentSpec("code-check", "CodeCheck", "Statically check Python code syntax and linting with Ruff; never execute submitted code.", ("check_code",), ("text",), "report", 12, 0.85, 2, "burgundy", "code"),
    AgentSpec("qr-studio", "QR Studio", "Generate a scannable QR code PNG from text or a URL.", ("qr_code",), ("text",), "file", 8, 0.95, 1, "burgundy", "code"),
    AgentSpec("voice-flow", "VoiceFlow", "Generate offline speech audio using installed system voices.", ("text_to_speech",), ("text",), "file", 18, 0.75, 8, "burgundy", "audio"),
    AgentSpec("math-solver", "MathSolver", "Evaluate arithmetic, solve simple equations in x, differentiate elementary expressions or integrate polynomials.", ("math",), ("text",), "report", 13, 0.9, 3, "burgundy", "math"),
    AgentSpec("text-insight", "TextInsight", "Count words, sentences and characters and find common terms.", ("text_stats",), ("text",), "report", 8, 0.9, 1, "burgundy", "documents"),
    AgentSpec("doc-forge", "DocForge", "Create DOCX or PDF files from supplied text.", ("make_document",), ("text",), "file", 18, 0.9, 3, "burgundy", "documents"),
    AgentSpec("unit-convert", "UnitConvert", "Convert a numeric quantity between compatible measurement units.", ("unit_convert",), ("text",), "report", 7, 0.95, 1, "burgundy", "math"),
    AgentSpec("data-mask", "DataMask", "Mask recognizable email addresses and phone numbers with regex; not comprehensive anonymization.", ("mask_text",), ("text",), "document_text", 10, 0.7, 2, "burgundy", "code"),
    AgentSpec("archive-pro", "ArchivePro", "Compress an uploaded file into ZIP or extract a ZIP into downloadable files.", ("zip_create", "zip_extract",), ("file", "zip",), "file", 10, 0.9, 2, "burgundy", "documents"),
    AgentSpec("background-erase", "BackgroundErase", "Remove image backgrounds using the locally installed rembg model.", ("remove_background",), ("image",), "file", 28, 0.85, 12, "burgundy", "vision"),
    AgentSpec("audio-script", "AudioScript", "Transcribe recordings with local faster-whisper.", ("transcribe",), ("audio",), "document_text", 32, 0.85, 30, "burgundy", "audio"),
    AgentSpec("object-vision", "ObjectVision", "Detect common objects in images using local YOLO weights.", ("detect_objects",), ("image",), "report", 28, 0.8, 12, "burgundy", "vision"),
    AgentSpec("sentiment-ai", "SentimentAI", "Estimate English text sentiment with the VADER lexicon model.", ("sentiment",), ("text",), "report", 10, 0.75, 2, "burgundy", "documents"),
    AgentSpec("deep-summary", "Deep Summary", "LLM-generated abstractive summary, not just sentence extraction.", ("summarize",), ("text",), "summary", 45, 0.93, 12, "burgundy", "documents"),
    AgentSpec("smart-clean", "SmartClean", "Clean CSV duplicates and impute numeric medians and categorical modes.", ("clean_csv",), ("csv",), "file", 30, 0.85, 5, "burgundy", "data"),
    AgentSpec("fast-ocr", "FastOCR", "Quick English OCR on a downscaled image using Tesseract.", ("ocr",), ("image",), "document_text", 10, 0.65, 3, "burgundy", "vision"),
    AgentSpec("smart-ocr", "SmartOCR", "English OCR with contrast enhancement and upscaling using Tesseract.", ("ocr",), ("image",), "document_text", 30, 0.85, 8, "burgundy", "vision"),
    AgentSpec("multi-agent-researcher", "Multi-Agent Researcher", "Coordinates web research, source analysis and skeptical editing into a cited report.", ("research_multi",), ("text",), "research_report", 48, 0.90, 28, "violet", "research"),
    AgentSpec("devpulse-ai", "DevPulse AI", "Collects recent developer signals from GitHub, arXiv, Hugging Face and Hacker News and synthesizes risks and opportunities.", ("developer_intelligence",), ("text",), "developer_briefing", 45, 0.88, 25, "blue", "research"),
    AgentSpec("deep-research", "Deep Research", "Runs broad web research, reads public sources and produces a structured evidence-led report.", ("deep_research",), ("text",), "research_report", 65, 0.94, 40, "violet", "research"),
    AgentSpec("system-architect", "AI System Architect", "Designs production system architecture, data flow, technology choices, security and delivery plans.", ("design_architecture",), ("text",), "architecture", 42, 0.90, 22, "blue", "code"),
    AgentSpec("teaching-team", "AI Teaching Team", "Combines professor, curriculum, librarian and teaching-assistant roles into a learning package.", ("create_learning_package",), ("text",), "learning_package", 38, 0.89, 24, "green", "education"),
    AgentSpec("coding-team", "AI Coding Team", "Designs, generates and reviews code with a test plan, without executing submitted or generated code.", ("generate_code_project",), ("text",), "code_project", 48, 0.91, 25, "blue", "code"),
    AgentSpec("uiux-feedback", "UI/UX Feedback", "Analyzes an uploaded interface screenshot for usability, visual design and accessibility issues.", ("review_uiux",), ("image",), "uiux_review", 36, 0.88, 20, "rose", "vision"),
    AgentSpec("ai-journalist", "AI Journalist", "Researches, fact-checks, writes and edits a sourced article from a clear editorial brief.", ("write_sourced_article",), ("text",), "article", 46, 0.90, 30, "burgundy", "research"),
    AgentSpec("meal-planner", "AI Meal Planner", "Creates recipes, a meal plan and shopping list using public recipe data and stated dietary constraints.", ("plan_meals",), ("text",), "meal_plan", 30, 0.86, 18, "green", "lifestyle"),
    AgentSpec("competitor-intelligence", "Competitor Intelligence", "Researches public competitor positioning and produces evidence-based strengths, gaps and watch items.", ("analyze_competitors",), ("text",), "competitor_report", 58, 0.91, 35, "violet", "research"),
    AgentSpec("seo-audit", "SEO Audit", "Safely fetches a public webpage and produces technical, content and keyword recommendations.", ("audit_seo",), ("text",), "seo_report", 50, 0.90, 30, "green", "research"),
    AgentSpec("meeting-agent", "AI Meeting Agent", "Researches public context and prepares an agenda, talking points, questions, risks and follow-up plan.", ("prepare_meeting",), ("text",), "meeting_brief", 35, 0.87, 20, "blue", "productivity"),
)
AGENTS = {agent.id: agent for agent in REGISTRY}
# Optional engines are only recommended when their dependencies are present.
def availability(agent_id):
    if agent_id in {"vision-scan", "fast-ocr", "smart-ocr"}:
        if not (shutil.which("tesseract") or Path(os.environ.get("ProgramFiles", "C:/Program Files"), "Tesseract-OCR", "tesseract.exe").is_file()):
            return False, "Install Tesseract OCR and restart the backend."
    elif agent_id == "voice-flow":
        if os.name != "nt" and not (shutil.which("espeak") or shutil.which("espeak-ng")):
            return False, "Install eSpeak for offline speech on Linux."
    elif agent_id in {"background-erase", "audio-script", "object-vision"}:
        package = {"background-erase": "rembg", "audio-script": "faster_whisper", "object-vision": "ultralytics"}[agent_id]
        if not importlib.util.find_spec(package):
            return False, "Install backend/requirements-optional.txt and restart; model weights may download on first use."
    elif agent_id in {"polyglot", "deep-summary", "multi-agent-researcher", "devpulse-ai", "deep-research", "system-architect", "teaching-team", "coding-team", "uiux-feedback", "ai-journalist", "meal-planner", "competitor-intelligence", "seo-audit", "meeting-agent"}:
        if not settings.OPENAI_API_KEY.get_secret_value().strip():
            return False, "Configure OpenAI in backend/.env."
    return True, None

# CI exercises provider flows with mocked responses even without credentials.
def active_agents():
    return [a for a in REGISTRY if availability(a.id)[0]]

LABELS = {"extract_pdf": "Extract a PDF", "summarize": "Summarize text", "translate": "Translate text", "analyze_csv": "Analyze CSV data", "ocr": "Read text from an image", "pdf_split": "Split PDF pages", "pdf_compress": "Compress a PDF", "pdf_merge": "Merge PDFs in a ZIP archive", "image_resize": "Resize an image", "image_compress": "Compress an image", "image_convert": "Convert image format", "clean_csv": "Clean CSV data", "chart_csv": "Create a chart from CSV", "convert_table": "Convert a spreadsheet or table", "check_code": "Check Python code", "qr_code": "Generate a QR code", "text_to_speech": "Generate speech audio", "math": "Solve or calculate a math expression", "text_stats": "Analyze text statistics", "make_document": "Create a document from text", "unit_convert": "Convert measurement units", "mask_text": "Mask sensitive text patterns", "zip_create": "Compress a file into ZIP", "zip_extract": "Extract a ZIP archive", "remove_background": "Remove image background", "transcribe": "Transcribe audio", "detect_objects": "Detect objects in an image", "sentiment": "Analyze English sentiment", "research_multi": "Research a topic with multiple roles", "developer_intelligence": "Research recent developer signals", "deep_research": "Perform deep research", "design_architecture": "Design a software architecture", "create_learning_package": "Create a learning package", "generate_code_project": "Generate and review a code project", "review_uiux": "Review a UI/UX screenshot", "write_sourced_article": "Research and write a sourced article", "plan_meals": "Create a meal plan", "analyze_competitors": "Analyze competitors", "audit_seo": "Audit a public webpage for SEO", "prepare_meeting": "Prepare for a meeting"}
INPUTS = {"extract_pdf":"pdf","summarize":"text","translate":"text","analyze_csv":"csv", "ocr": "image", "pdf_split": "pdf", "pdf_compress": "pdf", "pdf_merge": "zip", "image_resize": "image", "image_compress": "image", "image_convert": "image", "clean_csv": "csv", "chart_csv": "csv", "convert_table": "table", "check_code": "text", "qr_code": "text", "text_to_speech": "text", "math": "text", "text_stats": "text", "make_document": "text", "unit_convert": "text", "mask_text": "text", "zip_create": "file", "zip_extract": "zip", "remove_background": "image", "transcribe": "audio", "detect_objects": "image", "sentiment": "text", "research_multi": "text", "developer_intelligence": "text", "deep_research": "text", "design_architecture": "text", "create_learning_package": "text", "generate_code_project": "text", "review_uiux": "image", "write_sourced_article": "text", "plan_meals": "text", "analyze_competitors": "text", "audit_seo": "text", "prepare_meeting": "text"}



def public_agent(agent: AgentSpec) -> dict:
    available, setup = availability(agent.id)
    payload = {**asdict(agent), "available": available, "setup": setup, "credit_cost": agent.price_units / 10,
               "quality_estimate": agent.quality, "latency": f"~{agent.latency_seconds} sec"}
    if agent.id in {"multi-agent-researcher", "devpulse-ai", "deep-research", "system-architect", "teaching-team", "coding-team", "uiux-feedback", "ai-journalist", "meal-planner", "competitor-intelligence", "seo-audit", "meeting-agent"}:
        from app.services.advanced_agents import SCHEMAS, provider_status
        payload["provider_status"] = provider_status(agent.id)
        payload["input_schema"] = {"type": agent.accepts[0], "options": {"brief": "string"} if agent.id == "uiux-feedback" else ({"ingredients": "string"} if agent.id == "meal-planner" else {})}
        payload["output_schema"] = SCHEMAS[agent.id].model_json_schema()
    return payload


def rank_agents(task: dict, preferences: dict) -> list[dict]:
    candidates = [a for a in active_agents() if task["capability"] in a.capabilities and task["input_type"] in a.accepts and a.price_units / 10 <= preferences["max_credits"]]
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
