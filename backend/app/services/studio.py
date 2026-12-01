"""Typed workflow planning, execution input validation and Pareto analysis.

A studio plan is an immutable DiscoveryRequest with explicitly selected nodes.
Every successful node has a stable execution key and uses normal marketplace
billing and learning. Dependencies can fan out and join text outputs.
"""
from uuid import UUID, uuid5
from fastapi import HTTPException
from app.db.models import AgentExecution
from app.services.agent_orchestrator import AGENTS, LABELS, INPUTS, availability, rank_agents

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
    return node_input(db,row,task), task["language"], task["options"]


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
