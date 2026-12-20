"""Only JSON-compatible data crosses a checkpoint. Boundary models reject extra keys."""

from datetime import datetime, timezone
from typing import Annotated, Literal, TypedDict

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

GATES = ("G1", "G2", "G3", "G4")
Gate = Literal["G1", "G2", "G3", "G4"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=3000)]
Identifier = Annotated[str, StringConstraints(pattern=r"^[a-zA-Z0-9@.:_-]{1,100}$")]
References = Annotated[list[Identifier], Field(min_length=1, max_length=12)]


def now():
    return datetime.now(timezone.utc).isoformat()


class Record(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_max_length=3000, revalidate_instances="always")


class Intake(Record):
    intent: Text
    preferred: str = ""
    constraints: str = ""
    mode: Literal["mock", "openai"] = "mock"
    consent: bool = False


class Source(Record):
    document: Identifier
    edition: Identifier
    title: Text
    provision: Identifier
    section: Text
    page: int = Field(gt=0)
    source: Text
    text: Text


class Option(Record):
    direction: Text
    rationale: Text
    assumptions: Text
    outcome: Text
    scope: Text
    tradeoff: Text


class Options(Record):
    options: list[Option] = Field(max_length=4)
    questions: list[Text] = Field(max_length=5)


class Direction(Record):
    direction: Text


class Document(Record):
    document: Identifier
    role: Literal["amend", "reference", "exclude"]
    rationale: Text
    evidence: References


class Scope(Record):
    documents: list[Document] = Field(min_length=1, max_length=12)


class Amendment(Record):
    provision: Identifier
    change: Text
    rationale: Text
    evidence: References


class Plan(Record):
    entries: list[Amendment] = Field(min_length=1, max_length=12)


class Change(Record):
    provision: Identifier
    wording: Text
    rationale: Text
    evidence: References


class Draft(Record):
    changes: list[Change] = Field(min_length=1, max_length=12)
    issues: list[Text] = Field(max_length=8)


class Finding(Record):
    severity: Literal["warning", "concern"]
    provision: Identifier
    message: Text


class Findings(Record):
    findings: list[Finding] = Field(max_length=12)


class Feedback(Record):
    feedback: Text


class Reopen(Record):
    target: Gate
    feedback: str = ""


class Edit(Record):
    wording: dict[Identifier, Text] = Field(min_length=1, max_length=12)


class Final(Record):
    acknowledge: bool = False


class Review(Record):
    case_id: Identifier
    gate: Gate
    version: int = Field(gt=0)
    reviewer: Text = Field(max_length=100)
    action: Literal["approve", "revise", "edit", "reopen", "retry"]
    payload: dict


class Case(TypedDict):
    case_id: str
    created: str
    updated: str
    intake: dict
    model: str
    gate: Gate
    status: str
    version: int
    proposal: dict
    approvals: dict
    draft: dict
    validation: dict
    feedback: str
    error: str
    step: str
    history: list[dict]


def record(state: Case, event: str, **details):
    timestamp = now()
    entry = {"event": event, "at": timestamp, "gate": state["gate"],
             "version": state["version"], **details}
    return {"updated": timestamp, "history": [*state["history"], entry]}
