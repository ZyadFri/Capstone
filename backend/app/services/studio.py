"""Typed workflow planning, execution input validation and Pareto analysis.

A studio plan is an immutable DiscoveryRequest with explicitly selected nodes.
Every successful node has a stable execution key and uses normal marketplace
billing and learning. Dependencies can fan out and join text outputs.
"""
import base64
import io
import json
from uuid import UUID, uuid5
from starlette.datastructures import Headers, UploadFile
from fastapi import HTTPException
from app.db.models import AgentExecution, StudioInput
from app.services.agent_orchestrator import AGENTS, LABELS, INPUTS, availability, rank_agents
from app.services.chain_types import TEXT_CAPABILITIES

# Start with text workflows whose default options are supported and whose
# input/output contracts are known. Binary artifacts can be terminal nodes.
STUDIO_CAPABILITIES = {"summarize", "translate", "mask_text", "text_stats", "sentiment",
                       "make_document", "qr_code"}
TEXT_OUTPUTS = {"summary", "translated_text", "document_text"}
MAX_TEXT = 100000


def topo(nodes):
    by_id = {n["id"]: n for n in nodes}
    if len(by_id) != len(nodes):
        raise HTTPException(422, "Node identifiers must be unique")
    for n in nodes:
        parents = n["parents"]
        if len(set(parents)) != len(parents) or any(p not in by_id or p == n["id"] for p in parents):
            raise HTTPException(422, "Invalid or duplicate dependency")
    pending = list(nodes)
    order = []
    completed = set()
    while pending:
        ready = [n for n in pending if set(n["parents"]) <= completed]
        if not ready:
            raise HTTPException(422, "The workflow contains a cycle")
        for n in ready:
            order.append(n)
            completed.add(n["id"])
        pending = [n for n in pending if n["id"] not in completed]
    return order


def plan_nodes(nodes, budget, kind):
    ordered = topo(nodes)
    if kind == "arena" and (len(ordered) != 2 or any(n["parents"] for n in ordered)
                           or len({n["agent_id"] for n in ordered}) != 2
                           or len({n["capability"] for n in ordered}) != 1
                           or len({n["language"] for n in ordered}) != 1):
        raise HTTPException(422, "Arena requires two distinct agents for the same root task")
    tasks = []
    for n in ordered:
        a = AGENTS.get(n["agent_id"])
        if not a or n["capability"] not in STUDIO_CAPABILITIES or n["capability"] not in a.capabilities or "text" not in a.accepts:
            raise HTTPException(422, "Choose a supported agent and capability for every node")
        if not availability(a.id)[0]:
            raise HTTPException(422, a.name + " is not available")
        if n["capability"] == "translate" and n["language"] not in ("French", "Spanish", "Arabic"):
            raise HTTPException(422, "Select a target language")
        tasks.append({"id":n["id"], "agent_id":a.id, "agent_name":a.name, "capability":n["capability"],
                      "label":LABELS[n["capability"]], "input_type":"text", "output_type":a.produces,
                      "parents":n["parents"], "depends_on":n["parents"][0] if len(n["parents"])==1 else None,
                      "language":n["language"], "options":{"format":"PDF"} if n["capability"]=="make_document" else {},
                      "price_units":a.price_units, "source_text":None})
    mapped = {n["id"]:n for n in tasks}
    for n in tasks:
        if any(mapped[p]["output_type"] not in TEXT_OUTPUTS for p in n["parents"]):
            raise HTTPException(422, "Only text-producing nodes can feed another node; reports and files must be terminal")
    total = sum(t["price_units"] for t in tasks)
    if total/10 > budget + 1e-9:
        raise HTTPException(422, "Total listed price exceeds your approved budget")
    return tasks, total


# The catalog is authoritative for capability-specific input types, including
# multi-capability agents. Structured reports are terminal unless an explicit
# text or single-file output contract exists.
FILE_TYPES={"pdf":(".pdf",),"csv":(".csv",),"table":(".csv",".json",".xlsx"),
            "image":(".png",".jpg",".jpeg",".webp"),"audio":(".wav",".mp3",".m4a",".flac",".ogg"),
            "zip":(".zip",),"file":(),"docx":(".docx",)}
OPENAI_IDS={"polyglot","deep-summary","multi-agent-researcher","devpulse-ai","deep-research","system-architect",
            "teaching-team","coding-team","uiux-feedback","ai-journalist","meal-planner",
            "competitor-intelligence","seo-audit","meeting-agent"}


def input_contract(cap,source):
    expected=INPUTS[cap]
    if expected==source:
        return source
    if expected=="file" and source in FILE_TYPES:
        return "file"
    if cap=="convert_table" and source=="csv":
        return "csv"
    return None


def output_contract(cap,opts):
    if cap in TEXT_CAPABILITIES:
        return "text"
    if cap in {"pdf_split","pdf_merge","pdf_compress"}:
        return "pdf"
    if cap in {"image_resize","image_compress","image_convert","chart_csv","qr_code","remove_background","detect_objects"}:
        return "image"
    if cap=="clean_csv":
        return "csv"
    if cap=="make_document":
        return "pdf" if opts.get("format","PDF")=="PDF" else "docx"
    if cap=="convert_table":
        return "csv" if opts.get("format","JSON")=="CSV" else "table"
    if cap=="text_to_speech":
        return "audio"
    if cap=="zip_create":
        return "zip"
    return "report" if cap!="zip_extract" else "multiple files"


def catalog():
    return [{"id":a.id,"name":a.name,"available":availability(a.id)[0],"reason":availability(a.id)[1],
             "engine":"OpenAI / tools" if a.id in OPENAI_IDS else "Local processing",
             "cost":a.price_units/10,"operations":[{"capability":c,"label":LABELS[c],"input_type":INPUTS[c],
               "output_type":output_contract(c,{})} for c in a.capabilities]}
            for a in AGENTS.values()]


def typed_plan(nodes,budget,source_type):
    ordered=topo(nodes); tasks=[]; mapped={}
    for n in ordered:
        a=AGENTS.get(n["agent_id"]); cap=n["capability"]; parents=n["parents"]
        if not a or cap not in a.capabilities or not availability(a.id)[0]:
            raise HTTPException(422,"Choose an available agent and supported operation")
        source_types=[mapped[p]["output_type"] for p in parents] if parents else [source_type]
        if len(source_types)>1 and any(t!="text" for t in source_types):
            raise HTTPException(422,"Only text outputs can be combined from multiple steps")
        accepted=input_contract(cap,source_types[0])
        if not accepted or accepted not in a.accepts:
            raise HTTPException(422,a.name+" cannot process "+source_types[0]+"; choose a compatible input or agent")
        options={k:v for k,v in n.get("options",{}).items() if v}
        if cap=="make_document":
            options.setdefault("format","PDF")
        if len(json.dumps(options))>4000:
            raise HTTPException(422,"Options are too large")
        task={"id":n["id"],"agent_id":a.id,"agent_name":a.name,"capability":cap,"label":LABELS[cap],
              "input_type":accepted,"output_type":output_contract(cap,options),"parents":parents,
              "depends_on":parents[0] if len(parents)==1 else None,"language":n["language"],
              "options":options,"price_units":a.price_units,"source_text":None}
        tasks.append(task);mapped[n["id"]]=task
    if sum(t["price_units"] for t in tasks)/10>budget+1e-9:
        raise HTTPException(422,"Total listed price exceeds your approved budget")
    return tasks


def upload_from(data,kind):
    try:
        filename=data["name"]; raw=base64.b64decode(data["base64"],validate=True)
    except (KeyError,ValueError,TypeError):
        raise HTTPException(422,"The saved file is invalid") from None
    extensions=FILE_TYPES[kind]
    if not raw or len(raw)>10*1024*1024 or (extensions and not filename.lower().endswith(extensions)):
        raise HTTPException(422,"The saved file does not match the required format or size")
    return UploadFile(io.BytesIO(raw),filename=filename,headers=Headers({"content-type":data.get("mime","application/octet-stream")}))


def typed_input(db,row,task):
    parents=task["parents"]; kind=task["input_type"]
    if not parents:
        if kind=="text":
            return row.request,None
        source=db.get(StudioInput,row.id)
        if not source:
            raise HTTPException(409,"Original file is missing")
        return "",upload_from(source.data,kind)
    if kind=="text":
        return node_input(db,row,task),None
    done=executions(db,row)
    if len(parents)!=1 or parents[0] not in done:
        raise HTTPException(409,"Complete the file-producing prerequisite first")
    ext=FILE_TYPES[kind]
    files=[a for a in done[parents[0]].result.get("files",[]) if not ext or a.get("name","").lower().endswith(ext)]
    if len(files)!=1:
        raise HTTPException(422,"The prerequisite must produce exactly one compatible file")
    return "",upload_from(files[0],kind)


def execution_key(plan_id, node_id):
    return uuid5(UUID(plan_id), node_id)


def executions(db, row):
    return {r.task_id:r for r in db.query(AgentExecution).filter_by(user_id=row.user_id,discovery_id=row.id).all()
            if r.request_key == str(execution_key(row.id,r.task_id))}


def node_input(db, row, task):
    if not task["parents"]:
        return row.request
    completed = executions(db,row)
    chunks = []
    for pid in task["parents"]:
        r = completed.get(pid)
        if not r:
            raise HTTPException(409, "Complete every prerequisite before running this node")
        output = next((r.result.get(k) for k in ("text","summary","translation")
                       if isinstance(r.result.get(k),str) and r.result[k].strip()), None)
        if not output:
            raise HTTPException(422, "A prerequisite did not return usable text")
        chunks.append(output)
    joined = chunks[0] if len(chunks)==1 else "\n\n".join(chunks)
    if len(joined)>MAX_TEXT:
        raise HTTPException(422, "Combined prerequisite text exceeds 100,000 characters")
    return joined


def enforce_node(db, row, task, agent_id, mode, request_key):
    if agent_id != task["agent_id"] or mode != "paid" or request_key != execution_key(row.id, task["id"]):
        raise HTTPException(409, "Studio executions must use the approved node and its fixed execution key")
    agent=AGENTS[agent_id]
    if agent.price_units != task["price_units"]:
        raise HTTPException(409, "Agent price changed. Create and approve a new plan")
    if row.interpretation.get("typed_studio"):
        text,file=typed_input(db,row,task)
    else:
        text,file=node_input(db,row,task),None
    return text, task["language"], task["options"], file


def dominates(a,b):
    better_or_equal = a["quality_estimate"]>=b["quality_estimate"] and a["credit_cost"]<=b["credit_cost"] and a["latency_seconds"]<=b["latency_seconds"]
    strictly_better = a["quality_estimate"]>b["quality_estimate"] or a["credit_cost"]<b["credit_cost"] or a["latency_seconds"]<b["latency_seconds"]
    return better_or_equal and strictly_better


def optimize(capability, input_type, budget, min_quality, max_latency, q, speed):
    if capability not in LABELS or input_type not in {"text","pdf","csv","table","image","audio","zip","file"}:
        raise HTTPException(422, "Invalid task or input type")
    # AgentSpec.accepts is shared across all its capabilities; use the actual
    # capability input contract to avoid treating (e.g.) a PDF as a ZIP merge.
    valid_inputs={INPUTS[capability]}
    if capability=="convert_table":
        valid_inputs.add("csv")
    if capability=="zip_create":
        valid_inputs.add("zip")
    prefs={"max_credits":budget,"quality_weight":q,"speed_weight":speed}
    ranked=rank_agents({"capability":capability,"input_type":input_type},prefs)
    if input_type not in valid_inputs:
        ranked=[]
    feasible=[a for a in ranked if a["quality_estimate"]*100>=min_quality and a["latency_seconds"]<=max_latency]
    for a in feasible:
        a["dominated_by"]=[b["id"] for b in feasible if b["id"]!=a["id"] and dominates(b,a)]
        a["pareto_optimal"]=not a["dominated_by"]
    frontier=[a for a in feasible if a["pareto_optimal"]]
    return {"candidates":feasible,"frontier_ids":[a["id"] for a in frontier],
            "recommended_id":frontier[0]["id"] if frontier else None,
            "eligible_count":len(ranked),"basis":"catalog_estimates"}
