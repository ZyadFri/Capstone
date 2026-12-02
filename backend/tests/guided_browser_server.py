"""Test-only provider fixture. All downstream engines and HTTP routes are real."""
from app.main import app
from app.services import llm_interpreter as llm

_original = llm._request_model

def interpret_for_browser(request, input_type):
    if request != "Extract my PDF, summarize it and create a PDF report":
        return _original(request,input_type)
    return llm.Interpretation(status="ready",summary=request,question=None,language=None,assumptions=[],
        tasks=[llm.Task(capability=c,objective=c,source_text=None,depends_on=d)
               for c,d in [("extract_pdf",None),("summarize",0),("make_document",1)]])

llm._request_model = interpret_for_browser
