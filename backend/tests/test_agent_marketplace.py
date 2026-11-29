import time

import pymupdf as fitz

from app.services.agent_orchestrator import Asset, approve_run, create_plan, public_run


def _pdf_asset() -> Asset:
    document = fitz.open()
    page = document.new_page()
    page.insert_textbox(
        fitz.Rect(50, 50, 545, 760),
        "Cross-disciplinary climate adaptation\n\nAbstract\nThis study evaluates urban heat adaptation across energy, public health, and material science. "
        "We compare reflective roofs with tree canopy interventions using a controlled longitudinal design. The results show a significant decrease in daytime temperature and energy demand. "
        "The combined intervention produced the strongest improvement across all measured districts.\n\nIntroduction\nCities face increasing heat exposure.\n\nMethods\nSensors recorded temperature and energy demand.\n\nResults\nReflective roofs reduced peak temperature while trees improved nighttime cooling.\n\nConclusion\nCombined interventions were the most effective strategy.",
        fontsize=11,
    )
    return Asset("climate-paper.pdf", "application/pdf", document.tobytes())


def _wait(run):
    deadline = time.time() + 5
    while run.status in {"queued", "running"} and time.time() < deadline:
        time.sleep(0.03)
    return run


def test_different_requests_select_different_agents():
    pdf_run = create_plan(1, "Extract this scientific PDF", [_pdf_asset()])
    csv_run = create_plan(1, "Analyze this CSV and report data quality", [Asset("trial.csv", "text/csv", b"dose,response\n1,4\n2,8\n")])

    assert [step.agent_id for step in pdf_run.steps] == ["paper-dataset"]
    assert [step.agent_id for step in csv_run.steps] == ["data-scout"]
    assert pdf_run.credits != csv_run.credits


def test_multistep_run_passes_real_outputs_between_agents():
    run = create_plan(2, "Extract the paper, summarize the key findings, then translate the summary to French", [_pdf_asset()])

    assert [step.agent_id for step in run.steps] == ["paper-dataset", "compact-summary", "polyglot"]
    assert run.steps[1].depends_on == [run.steps[0].id]
    assert run.steps[2].depends_on == [run.steps[1].id]

    _wait(approve_run(run.id, 2))

    assert run.status == "completed"
    assert run.steps[0].output["pages"] == 1
    assert run.steps[1].output["source_characters"] == run.steps[0].output["characters"]
    assert run.steps[2].output["source_characters"] == len(run.steps[1].output["summary"])
    assert run.result["final_artifact"]["language"] == "French"
    assert public_run(run)["result"]["artifacts"][0]["type"] == "document_text"


def test_approval_is_required_before_execution():
    run = create_plan(3, "Summarize this note about a significant increase in research results", [])
    assert run.status == "awaiting_approval"
    assert run.steps[0].output is None

