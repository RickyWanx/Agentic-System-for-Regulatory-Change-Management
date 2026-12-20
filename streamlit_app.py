"""Local review UI. All durable decisions go through Workflow."""

import json
import os
from pathlib import Path

import streamlit as st
from pydantic import ValidationError

from src.workflows.graph import Workflow
from src.workflows.state import GATES


st.set_page_config(page_title="Amendment review", page_icon="📑", layout="centered")

STAGES = ["Policy direction", "Document scope", "Amendment plan", "Draft approval"]
SAMPLE = "Require institutions to report material incidents within 24 hours of discovery."


def intake(service):
    st.title("Prepare an amendment")
    st.write("Review policy choices, evidence and wording before exporting a proposal.")
    st.info("Use only public or synthetic material. The sample corpus covers incident reporting.")
    mode = st.radio("Model", ["Offline mock", "OpenAI"], horizontal=True)
    with st.form("intake"):
        intent = st.text_area("Policy intent", value=SAMPLE)
        outcome = st.text_input("Preferred outcome (optional)")
        constraints = st.text_input("Constraints (optional)")
        consent = mode == "OpenAI" and st.checkbox(
            "I authorize sending this case and its public or synthetic excerpts to OpenAI, "
            "including revisions and retries after resuming. Charges may apply."
        )
        if st.form_submit_button("Start review", type="primary"):
            case = service.create_case(intent=intent, preferred=outcome, constraints=constraints,
                                       mode="mock" if mode == "Offline mock" else "openai", consent=consent)
            select_case(case["case_id"])


def select_case(case_id):
    st.session_state["selected_case"] = case_id
    st.rerun()


@st.cache_resource
def backend():
    database = Path(__file__).parent / "data" / "poc.sqlite3"
    return Workflow(database, attempts=int(os.getenv("POC_ATTEMPTS", "2")))


def sidebar(service):
    with st.sidebar:
        st.subheader("Amendment review", anchor=False)
        st.caption("Local workspace · Synthetic corpus")
        if st.button("New case", icon=":material/add:", width="stretch"):
            select_case(None)
        with st.form("resume"):
            saved = st.text_input("Saved case ID", placeholder="Paste the full ID")
            if st.form_submit_button("Resume case", width="stretch"):
                select_case(service.resume_case(saved.strip())["case_id"])
        st.divider()
        name = st.text_input("Reviewer label", value="Reviewer", max_chars=100)
        st.caption("This name is recorded with each decision.")
        return name


def source_text(source):
    st.text(f"{source['title']} · {source['provision']} · p. {source['page']}")
    st.text(source["text"])


def policy(proposal, token):
    st.write("Choose one or more options, or enter your own direction below.")
    for question in proposal["questions"]:
        st.text("Clarification requested — " + question)
    options = proposal["options"]
    for i, option in enumerate(options, 1):
        with st.container(border=True):
            st.markdown(f"**Option {i}**")
            st.text(option["direction"])
            for field in ("rationale", "assumptions", "scope", "outcome", "tradeoff"):
                st.text(f"{field.capitalize()} · {option[field]}")
    picks = st.multiselect("Options to combine", range(1, len(options) + 1),
                           default=[1] if options else [], format_func=lambda n: f"Option {n}", key=token)
    text = "\n".join(options[i - 1]["direction"] for i in picks)
    return {"direction": st.text_area("Direction to approve", text, key=f"{token}-direction-{picks}")}


def documents(proposal, token):
    st.write("Choose Amend for documents you want to change. References supply context. Excluded documents "
             "stay out of drafting.")
    sources = proposal["sources"]
    titles = {s["document"]: s["title"] for s in sources.values()}
    suggested = {d["document"]: d for d in proposal["documents"]}
    chosen = st.multiselect("Documents under review", list(titles), default=list(suggested),
                            format_func=lambda doc: f"{titles[doc]} ({doc})", key=token)
    result = []
    for doc in chosen:
        row = suggested.get(doc, {})
        refs = [key for key, s in sources.items() if s["document"] == doc]
        with st.container(border=True):
            st.text(f"{titles[doc]} · {doc}")
            choices = ["amend", "reference", "exclude"]
            role = st.radio("Classification", choices, horizontal=True, key=f"{token}-{doc}-role",
                            index=choices.index(row.get("role", "reference")))
            why = st.text_input("Reason", row.get("rationale", ""), key=f"{token}-{doc}-why")
            with st.expander("Source evidence", expanded=role == "amend"):
                for ref in refs:
                    source_text(sources[ref])
            evidence = st.multiselect("Supporting provisions", refs, default=row.get("evidence", refs),
                                      key=f"{token}-{doc}-refs")
            result.append(dict(document=doc, role=role, rationale=why, evidence=evidence))
    return {"documents": result}


def plan(proposal, token, case):
    st.write("Add or remove provisions within approved amendment documents. Return to G2 to change document roles.")
    sources = proposal["sources"]
    docs = case["approvals"]["G2"]["value"]["documents"]
    amend = {d["document"] for d in docs if d["role"] == "amend"}
    targets = [k for k, s in sources.items() if s["document"] in amend]
    suggested = {row["provision"]: row for row in proposal["entries"]}
    chosen = st.multiselect("Provisions to amend", targets, default=list(suggested), key=token)
    with st.expander("All approved source passages"):
        for source in sources.values():
            source_text(source)
    result = []
    for key in chosen:
        row = suggested.get(key, {})
        with st.container(border=True):
            st.markdown("**Original provision**")
            source_text(sources[key])
            change = st.text_area("Planned change", row.get("change", ""), key=f"{token}-{key}-change")
            why = st.text_input("Rationale", row.get("rationale", ""), key=f"{token}-{key}-why")
            evidence = st.multiselect("Evidence including original", list(sources), default=row.get("evidence", [key]),
                                      key=f"{token}-{key}-refs")
            result.append(dict(provision=key, change=change, rationale=why, evidence=evidence))
    return {"entries": result}


def draft(case, token, submit):
    current, validation = case["draft"], case["validation"]
    sources = case["approvals"]["G3"]["value"]["sources"]
    final = case["status"] == "approved"
    st.caption(f"Wording version {current['version']} · Structural checks passed")
    edits = {}
    for row in current["changes"]:
        key = row["provision"]
        with st.container(border=True):
            st.markdown("**Original provision**")
            source_text(sources[key])
            st.markdown("**Proposed wording**")
            st.text(row["wording"])
            st.code(validation["diffs"][key], language="diff", wrap_lines=True)
            st.text("Rationale · " + row["rationale"])
            with st.expander("Citations and drafting guidance"):
                for ref in row["evidence"]:
                    source_text(sources[ref])
                st.text(current["skill"])
            if not final:
                with st.expander("Edit wording"):
                    wording = st.text_area("Replacement wording", row["wording"], key=f"{token}-{key}-edit")
                    if wording != row["wording"]:
                        edits[key] = wording
    if edits:
        st.warning("Save these edits for fresh validation before approving, or restore the reviewed wording.")
        if st.button("Save edits and validate", key=token + "-save"):
            submit("edit", {"wording": edits})
    warnings = [f"{f['severity'].upper()} · {f['provision']} · {f['message']}" for f in validation["findings"]]
    st.subheader("Validation findings")
    for note in warnings + current["issues"]:
        st.text(note)
    if not warnings and not current["issues"]:
        st.write("No concerns flagged. Check the wording against the policy and original sources.")
    if final:
        return
    ack = False
    if warnings or current["issues"]:
        ack = st.checkbox("I have reviewed and accept these issues for this proposal.", key=token + "-ack")
    if st.button("Approve exact draft", type="primary", key=token + "-approve",
                 disabled=bool(edits or ((warnings or current["issues"]) and not ack))):
        submit("approve", {"acknowledge": ack})


def review_case(service, case, reviewer):
    case_id, gate, version = case["case_id"], case["gate"], case["version"]
    token = f"{case_id}-{gate}-{version}"
    ticket = dict(case_id=case_id, gate=gate, version=version, reviewer=reviewer)
    final = case["status"] == "approved"

    def submit(action, payload):
        service.submit_review(**ticket, action=action, payload=payload)
        st.rerun()

    with st.sidebar:
        st.caption("Copy this ID to resume after a restart")
        st.code(case_id, language=None, wrap_lines=True)
        for key, stage in zip(GATES, STAGES):
            marker = "✓" if key in case["approvals"] else "→" if key == gate else "·"
            st.write(f"{marker} {key} — {stage}")

    st.caption(f"{case['intake']['mode'].upper()} · SYNTHETIC SOURCES · REVIEW {version}")
    st.title("Approved proposal" if final else f"{gate} · {STAGES[GATES.index(gate)]}")
    st.progress(len(case["approvals"]) / len(GATES))
    if case["intake"]["mode"] == "mock":
        st.caption("Scripted incident-reporting example. Check every suggestion and edit as needed.")
    direction = case["approvals"].get("G1", {}).get("value", {}).get("direction")
    st.markdown("**Approved direction**" if direction else "**Policy intent**")
    st.text(direction or case["intake"]["intent"])
    if case["feedback"]:
        st.text("Reviewer feedback · " + case["feedback"])
    if len(case["history"]) >= 2 and case["history"][-2]["event"] == "reopen":
        retired = ", ".join(case["history"][-2]["invalidated"])
        st.info(f"Approvals to renew · {retired}. Previous decisions remain in history.")
    with st.expander("Case inputs and approved decisions"):
        st.json({"input": case["intake"], "approvals": case["approvals"]}, expanded=2)
    if final:
        st.success("All four decisions are recorded. The source documents remain unchanged.")
        st.download_button("Export approved proposal", json.dumps(service.export_case(case_id), indent=2,
                           ensure_ascii=False), f"proposed-amendment-{case_id}.json", "application/json", type="primary")
        draft(case, token, submit)
    elif "retry" in case["actions"]:
        st.error(case["error"])
        if st.button("Retry stage", key=token + "-retry"):
            submit("retry", {})
    elif "approve" in case["actions"]:
        proposal = case["proposal"]
        if gate == "G1":
            payload = policy(proposal, token)
        elif gate == "G2":
            payload = documents(proposal, token)
        elif gate == "G3":
            payload = plan(proposal, token, case)
        else:
            draft(case, token, submit)
        if gate != "G4" and st.button("Approve " + STAGES[GATES.index(gate)].lower(),
                                      type="primary", key=token + "-approve"):
            submit("approve", payload)
    else:
        st.info("Resume this case by ID to continue the interrupted step.")

    if "revise" in case["actions"]:
        with st.expander("Request revision or clarification"):
            if case["intake"]["mode"] == "mock":
                st.caption({"G1": "Suggest a different policy direction.",
                            "G2": "Try “amend OPS” or “exclude REC”. You can also edit classifications above.",
                            "G3": "Describe the new change for the selected provisions.",
                            "G4": "Try “use shall” or request a deadline such as “36 hours”."}[gate])
            feedback = st.text_area("Feedback for this stage", key=token + "-feedback")
            if st.button("Request revision", key=token + "-revise"):
                submit("revise", {"feedback": feedback})
    if "reopen" in case["actions"]:
        with st.expander("Return to an earlier gate"):
            target = st.selectbox("Return to", GATES[:GATES.index(gate)], key=token + "-target",
                                  format_func=lambda k: f"{k} · {STAGES[GATES.index(k)]}")
            st.warning(f"Returning to {target} retires its approval and all later decisions. History is retained.")
            note = st.text_input("Reason for returning (optional)", key=token + "-note")
            if st.button(f"Return to {target}", key=token + "-back"):
                service.reopen_gate(**ticket, target=target, feedback=note)
                st.rerun()
    with st.expander(f"Review and draft history ({len(case['history'])})"):
        for event in reversed(case["history"]):
            st.text(f"{event['gate']} · {event['event']} · v{event['version']} · {event['at'][:19]} UTC")
            st.json(event, expanded=False)


def main():
    service = backend()
    reviewer = sidebar(service)
    selected = st.session_state.get("selected_case")
    if selected:
        review_case(service, service.get_case(selected), reviewer)
    else:
        intake(service)


try:
    main()
except ValidationError as exc:
    for issue in exc.errors(include_input=False):
        st.error(f"{'.'.join(map(str, issue['loc']))} — {issue['msg']}")
except ValueError as exc:
    st.error(str(exc))
