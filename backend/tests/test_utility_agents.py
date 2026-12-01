import base64
import io
import json
import zipfile
import pytest

from app.services.agent_execution import Asset, execute_agent
from app.services.agent_orchestrator import AGENTS, INPUTS, LABELS, rank_agents
from app.services.utility_agents import UtilityError


def run(agent, capability, text="", asset=None, **options):
    return execute_agent(agent,text,asset,"French",capability,options)


def data(result):
    return base64.b64decode(result["files"][0]["base64"])


def csv_asset():
    return Asset("table.csv","text/csv",b"name,x,y\na,1,2\na,1,2\nb,3,4\nc,,6\n")


def test_registry_is_connected():
    assert len(AGENTS)==40
    for cap in LABELS:
        assert any(cap in a.capabilities and INPUTS[cap] in a.accepts for a in AGENTS.values())


def test_text_utilities():
    assert run("text-insight","text_stats","hello hello world")["words"]==3
    assert "[EMAIL]" in run("data-mask","mask_text","Contact me at a@example.com")["text"]
    assert run("math-solver","math","x^2=4",operation="solve")["text"]=="[-2, 2]"
    assert run("math-solver","math","x^3",operation="derivative")["text"]=="3*x**2"
    assert run("unit-convert","unit_convert","100 cm to m")["value"]==pytest.approx(1)
    assert run("sentiment-ai","sentiment","I absolutely love this!")["text"]=="Positive"
    assert "Syntax error" in run("code-check","check_code","def broken(")["text"]
    assert "lint" in run("code-check","check_code","import os\n")["text"]
    assert data(run("qr-studio","qr_code","https://example.com")).startswith(b"\x89PNG")


def test_math_never_evaluates_python():
    with pytest.raises(UtilityError):
        run("math-solver","math","__import__('os')")


def test_tabular_and_chart():
    asset=csv_asset()
    cleaned=run("data-clean","clean_csv",asset=asset)
    assert cleaned["rows_after"]==3
    imputed=run("smart-clean","clean_csv",asset=asset)
    assert b"c,2.0,6" in data(imputed) or b"c,2,6" in data(imputed)
    assert len(json.loads(data(run("file-convert","convert_table",asset=asset))))==4
    assert data(run("file-convert","convert_table",asset=asset,format="XLSX")).startswith(b"PK")
    assert data(run("chart-craft","chart_csv",asset=asset,chart="scatter",x="x",y="y")).startswith(b"\x89PNG")


def test_image_document_archive():
    from PIL import Image
    import pymupdf as fitz
    im=io.BytesIO()
    Image.new("RGB",(100,50),"white").save(im,format="PNG")
    image=Asset("image.png","image/png",im.getvalue())
    output=run("pixel-forge","image_resize",asset=image,width=20,height=20)
    assert output["width"]==20 and output["height"]==10
    assert data(run("pixel-forge","image_convert",asset=image,format="JPEG")).startswith(b"\xff\xd8")
    pdf=run("doc-forge","make_document","hello world",format="PDF")
    assert data(pdf).startswith(b"%PDF")
    assert data(run("doc-forge","make_document","hello",format="DOCX")).startswith(b"PK")
    asset=Asset("doc.pdf","application/pdf",data(pdf))
    assert data(run("pdf-studio","pdf_split",asset=asset,start=1,end=1)).startswith(b"%PDF")
    assert data(run("pdf-studio","pdf_compress",asset=asset)).startswith(b"%PDF")
    archive=run("archive-pro","zip_create",asset=asset)
    zipasset=Asset("archive.zip","application/zip",data(archive))
    assert data(run("archive-pro","zip_extract",asset=zipasset))==asset.content
    assert data(run("pdf-studio","pdf_merge",asset=zipasset)).startswith(b"%PDF")
