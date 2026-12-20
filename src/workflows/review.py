"""Trusted review transitions and deterministic checks. No model or UI dependencies."""

from difflib import unified_diff

from src.workflows.state import (
    GATES, Case, Direction, Edit, Feedback, Final, Plan, Reopen, Review, Scope, now, record,
)

STEPS = dict(zip(GATES, ("interpret", "discover", "plan", "draft")))


class ReviewError(ValueError):
    """Application messages that can safely be shown after a failed stage."""


def require(condition, message):
    if not condition:
        raise ReviewError(message)


def dependencies(state: Case, gate: str):
    """Require an unbroken chain of active approvals for this stage."""
    versions = {}
    for key in GATES[:GATES.index(gate)]:
        approval = state["approvals"].get(key)
        require(approval and approval["depends"] == versions, f"Renew approval at {key}.")
        versions[key] = approval["version"]
    return versions


def check_scope(documents, sources, *, approving=False):
    seen = set()
    for row in documents:
        doc = row["document"]
        require(doc not in seen, "Each document can have only one role.")
        seen.add(doc)
        require(all(ref in sources and sources[ref]["document"] == doc for ref in row["evidence"]),
                "Cite evidence from the selected document edition.")
    if approving:
        require(any(row["role"] == "amend" for row in documents),
                "Select a document to amend or return to policy review.")


def check_plan(entries, sources, documents):
    roles = {d["document"]: d["role"] for d in documents}
    seen = set()
    for row in entries:
        key = row["provision"]
        require(key not in seen, "A provision can appear only once.")
        seen.add(key)
        require(key in sources and roles.get(sources[key]["document"]) == "amend",
                "Only approved amendment provisions can be changed. Return to G2 for new documents.")
        require(key in row["evidence"] and all(
            ref in sources and roles.get(sources[ref]["document"]) in ("amend", "reference")
            for ref in row["evidence"]), "Cite the original provision and only approved sources.")


def draft_context(state):
    approvals = state["approvals"]
    plan = approvals["G3"]["value"]
    return dict(direction=approvals["G1"]["value"]["direction"], entries=plan["entries"],
                originals=plan["sources"])


def check_draft(state):
    draft = state["draft"]
    require(draft["depends"] == dependencies(state, "G4"), "Draft approvals are outdated.")
    context = draft_context(state)
    entries = {item["provision"]: item for item in context["entries"]}
    changes = draft["changes"]
    require(len(changes) == len(entries) and {c["provision"] for c in changes} == entries.keys(),
            "The draft must change each approved provision exactly once.")
    diffs = {}
    for change in changes:
        key = change["provision"]
        original = context["originals"][key]["text"]
        refs = change["evidence"]
        require(key in refs and set(refs) <= context["originals"].keys(),
                "Citations must include the target provision and resolve to approved evidence.")
        require(change["wording"].splitlines() != original.splitlines(),
                "Replacement text must differ from the original.")
        diffs[key] = "\n".join(unified_diff(original.splitlines(), change["wording"].splitlines(),
                                            fromfile=f"{key} original", tofile=f"{key} proposed", lineterm=""))
    return diffs


def check_final(state):
    validation = state["validation"]
    require(validation and validation["version"] == state["draft"]["version"]
            and validation["diffs"] == check_draft(state), "Validate this exact draft before approval.")
    return bool(validation["findings"] or state["draft"]["issues"])


def approved_value(state, payload):
    gate = state["gate"]
    if gate == "G1":
        return Direction.model_validate(payload).model_dump()
    if gate == "G4":
        final = Final.model_validate(payload)
        require(not check_final(state) or final.acknowledge, "Acknowledge or resolve all policy findings.")
        return {"draft_version": state["draft"]["version"], "acknowledged": final.acknowledge}

    sources = state["proposal"]["sources"]
    if gate == "G2":
        scope = Scope.model_validate(payload).model_dump()
        check_scope(scope["documents"], sources, approving=True)
        allowed = {d["document"] for d in scope["documents"] if d["role"] != "exclude"}
        return {**scope, "sources": {k: v for k, v in sources.items() if v["document"] in allowed}}

    plan = Plan.model_validate(payload).model_dump()
    documents = state["approvals"]["G2"]["value"]["documents"]
    check_plan(plan["entries"], sources, documents)
    references = {d["document"] for d in documents if d["role"] == "reference"}
    used = {ref for entry in plan["entries"] for ref in entry["evidence"]}
    return {**plan, "sources": {k: v for k, v in sources.items() if k in used or v["document"] in references}}


def actions(state):
    if state["status"] == "blocked":
        result = ["retry"]
    elif state["status"] == "pending":
        result = ["approve", "revise"]
        if state["gate"] == "G4":
            result.append("edit")
    else:
        return []
    if state["gate"] != "G1":
        result.append("reopen")
    return result


def transition(state: Case, request: Review):
    """Check before resume. Only this handler constructs approvals and routing updates."""
    gate, version = state["gate"], state["version"]
    require((request.case_id, request.gate, request.version) == (state["case_id"], gate, version),
            "Stale review. Reload the current case, gate and version.")
    action, payload = request.action, request.payload
    require(action in actions(state), "This action is unavailable at the current review.")
    depends = dependencies(state, gate)
    changes = dict(status="working", error="", feedback="", proposal={}, validation={})
    details = {"reviewer": request.reviewer, "payload": payload}
    if action == "approve":
        value = approved_value(state, payload)
        approval = dict(value=value, version=version, depends=depends, reviewer=request.reviewer, at=now())
        changes["approvals"] = {**state["approvals"], gate: approval}
        details = {"reviewer": request.reviewer, "approval": approval}
        if gate == "G4":
            changes.update(status="approved", step="end", validation=state["validation"])
        else:
            target = GATES[GATES.index(gate) + 1]
            changes.update(gate=target, step=STEPS[target])
    elif action == "reopen":
        reopen = Reopen.model_validate(payload)
        require(reopen.target in depends, "Return to an earlier gate.")
        invalidated = GATES[GATES.index(reopen.target):]
        details["invalidated"] = [key for key in invalidated if key in state["approvals"]]
        changes.update(gate=reopen.target, step=STEPS[reopen.target], draft={}, feedback=reopen.feedback,
                       approvals={k: v for k, v in state["approvals"].items() if k not in invalidated})
    elif action == "revise":
        changes.update(step=STEPS[gate], feedback=Feedback.model_validate(payload).feedback)
    elif action == "edit":
        edits = Edit.model_validate(payload).wording
        old = state["draft"]
        current = {c["provision"]: c["wording"] for c in old["changes"]}
        require(edits.keys() <= current.keys(), "Reopen G3 to change amendment scope.")
        require(any(current[k] != text for k, text in edits.items()), "Edit the wording before saving.")
        rows = [{**c, "wording": edits.get(c["provision"], c["wording"])} for c in old["changes"]]
        draft = {**old, "changes": rows, "version": version + 1, "author": request.reviewer}
        check_draft({**state, "draft": draft})
        changes.update(draft=draft, step="validate", version=version + 1)
        details["draft"] = draft
    else:
        require(not payload, "Retry takes no additional data.")
        changes.update(step=state["step"], feedback=state["feedback"])
    return {**changes, **record(state, action, **details)}


def export_approved(state):
    require(state["status"] == "approved", "Complete G4 before exporting.")
    final = state["approvals"]["G4"]
    require(not check_final(state) or final["value"]["acknowledged"], "Review the policy findings.")
    require(final["depends"] == dependencies(state, "G4") and final["version"] == state["version"]
            and final["value"]["draft_version"] == state["draft"]["version"], "Approval has expired.")
    return {"title": "Proposed regulatory amendment", **{key: state[key] for key in
            ("case_id", "created", "updated", "approvals", "draft", "validation")}}
