"""Checkpointed LangGraph and the public in-process case operations."""

import sqlite3
from copy import deepcopy
from threading import RLock
from uuid import UUID, uuid4

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.checkpoint.sqlite import SqliteSaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt

from src.agents import roles
from src.retrieval.sources import Sources, SyntheticSources
from src.workflows import review
from src.workflows.review import require
from src.workflows.state import Case, Intake, Review, Source, now, record


def exact_sources(sources, results):
    require(isinstance(results, list) and 0 < len(results) <= 12, "Check the number of source passages.")
    originals = {}
    for item in results:
        hit = Source.model_validate(item)
        exact = Source.model_validate(sources.fetch_provision(hit.document, hit.edition, hit.provision))
        require(hit == exact and hit.provision not in originals, "Check source identity and edition.")
        originals[hit.provision] = exact.model_dump()
    return originals


def run_step(state, step, sources):
    gate = state["gate"]
    require(step == review.STEPS[gate] or (step == "validate" and gate == "G4"), "Unexpected stage.")
    depends = review.dependencies(state, gate)
    intake = state["intake"]
    approvals = state["approvals"]
    version = state["version"] + 1

    def propose(**inputs):
        return roles.propose(step, inputs, mode=intake["mode"], model=state["model"], consent=intake["consent"])

    feedback = state["feedback"]
    if step == "interpret":
        proposal = propose(intent=intake["intent"], preferred=intake["preferred"],
                           constraints=intake["constraints"], feedback=feedback)
        require(proposal["options"] or proposal["questions"], "Clarify the policy direction.")
    elif step == "discover":
        direction = approvals["G1"]["value"]["direction"]
        catalog = exact_sources(sources, sources.search_corpus(direction, 12))
        proposal = propose(direction=direction, sources=list(catalog.values()), feedback=feedback)
        review.check_scope(proposal["documents"], catalog)
        proposal["sources"] = catalog
    elif step == "plan":
        scope = approvals["G2"]["value"]
        direction = approvals["G1"]["value"]["direction"]
        amend = {d["document"] for d in scope["documents"] if d["role"] == "amend"}
        originals = exact_sources(sources, sources.search_documents(direction, amend, 12))
        require(all(s["document"] in amend and scope["sources"].get(k) == s for k, s in originals.items()),
                "Scoped results changed. Reopen G2.")
        references = {k: v for k, v in scope["sources"].items() if v["document"] not in amend}
        proposal = propose(direction=direction, originals=list(originals.values()),
                           references=list(references.values()), feedback=feedback)
        catalog = {**originals, **references}
        review.check_plan(proposal["entries"], catalog, scope["documents"])
        proposal["sources"] = catalog
    elif step == "draft":
        guidance, skill = roles.drafting_guidance()
        output = propose(**review.draft_context(state), guidance=guidance, feedback=feedback,
                         previous=state["draft"].get("changes", []))
        draft = dict(**output, depends=depends, skill=skill, version=version,
                     model=state["model"], mode=intake["mode"], author="drafting role")
        review.check_draft({**state, "draft": draft})
        return dict(step="validate", draft=draft, version=version)
    else:
        diffs = review.check_draft(state)
        draft = state["draft"]
        result = propose(**review.draft_context(state), draft={"changes": draft["changes"], "issues": draft["issues"]})
        require(all(item["provision"] in diffs for item in result["findings"]), "Unknown finding target.")
        validation = dict(**result, diffs=diffs, version=draft["version"])
        return dict(step="human", status="pending", validation=validation, version=state["version"])
    return dict(step="human", status="pending", proposal=proposal, version=version)


def build_graph(saver, sources: Sources, attempts):
    def stage(step):
        def execute(state: Case):
            for attempt in range(1, attempts + 1):
                try:
                    result = run_step(state, step, sources)
                except (ValueError, OSError, RuntimeError) as exc:
                    if isinstance(exc, review.ReviewError):
                        reason = str(exc)
                    elif isinstance(exc, ValueError):
                        reason = "Check the source, structured output and model configuration."
                    else:
                        reason = "Check provider access, the source adapter and drafting guidance."
                else:
                    event = {key: result[key] for key in ("proposal", "draft", "validation") if key in result}
                    return {**result, **record(state, step, version=result["version"], attempts=attempt, **event)}
            # Never put exception bodies, provider credentials or raw failed payloads in checkpoints.
            error = f"{step.capitalize()} failed after {attempts} attempt(s). {reason} Retry when ready."
            version = state["version"] + 1
            return dict(status="blocked", error=error, version=version, step=step,
                        **record(state, "blocked", version=version, step=step, attempts=attempts, error=error))
        return execute

    def human(state: Case):
        # This node restarts on resume. No model call or durable mutation precedes the pause.
        request = interrupt({key: state[key] for key in ("case_id", "gate", "version", "status")})
        return review.transition(state, Review.model_validate(request))

    graph = StateGraph(Case)
    graph.add_edge(START, "interpret")
    steps = [*review.STEPS.values(), "validate"]
    for step in steps:
        graph.add_node(step, stage(step))
        if step == "draft":
            graph.add_conditional_edges(step, lambda s: "human" if s["status"] == "blocked" else "validate",
                                        ["human", "validate"])
        else:
            graph.add_edge(step, "human")
    graph.add_node("human", human)
    graph.add_conditional_edges("human", lambda s: s["step"], {**{s: s for s in steps}, "end": END})
    return graph.compile(checkpointer=saver)


class Workflow:
    """Share one instance across Streamlit reruns. Serialize check-and-resume for the local operator."""

    def __init__(self, database=None, *, sources=None, attempts=2):
        require(1 <= attempts <= 3, "Choose one to three attempts per stage.")
        self._lock = RLock()
        self._connection = sqlite3.connect(database, check_same_thread=False) if database else None
        saver = SqliteSaver(self._connection) if self._connection else InMemorySaver()
        self._graph = build_graph(saver, sources or SyntheticSources(), attempts)

    def close(self):
        if self._connection:
            self._connection.close()

    @staticmethod
    def _config(case_id):
        try:
            valid = isinstance(case_id, str) and str(UUID(case_id)) == case_id
        except ValueError:
            valid = False
        require(valid, "Enter the full case ID shown in the sidebar.")
        return {"configurable": {"thread_id": case_id}, "recursion_limit": 10}

    def create_case(self, **fields):
        intake = Intake.model_validate(fields)
        model = roles.configured_model(intake.mode, intake.consent)
        case_id = str(uuid4())
        timestamp = now()
        state = Case(case_id=case_id, intake=intake.model_dump(), model=model, created=timestamp, updated=timestamp,
                     gate="G1", version=0, step="interpret", status="working", feedback="", error="",
                     approvals={}, proposal={}, draft={}, validation={}, history=[])
        with self._lock:
            self._graph.invoke(state, self._config(case_id), durability="sync")
            return self.get_case(case_id)

    def get_case(self, case_id):
        with self._lock:
            snapshot = self._graph.get_state(self._config(case_id))
            require(snapshot.values, "Case not found. Check the case ID and local database.")
            state = deepcopy(snapshot.values)
            state["actions"] = review.actions(state) if snapshot.interrupts else []
            return state

    def resume_case(self, case_id):
        """Loading a saved review must never submit a decision."""
        with self._lock:
            config = self._config(case_id)
            snapshot = self._graph.get_state(config)
            if snapshot.next and not snapshot.interrupts:
                self._graph.invoke(None, config, durability="sync")
            return self.get_case(case_id)

    def submit_review(self, **fields):
        decision = Review.model_validate(fields)
        with self._lock:
            state = self.get_case(decision.case_id)
            require(decision.action in state["actions"], "No matching review is pending.")
            # Validate before resuming. A malformed command must not consume the interrupt.
            review.transition(state, decision)
            self._graph.invoke(Command(resume=decision.model_dump()), self._config(decision.case_id),
                               durability="sync")
            return self.get_case(decision.case_id)

    def reopen_gate(self, *, target, feedback="", **review_fields):
        return self.submit_review(**review_fields, action="reopen", payload={"target": target, "feedback": feedback})

    def export_case(self, case_id):
        return review.export_approved(self.get_case(case_id))
