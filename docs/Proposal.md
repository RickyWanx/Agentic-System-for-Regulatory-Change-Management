# Agentic System for Regulatory Change Management

**First report draft · 31 December 2026 · For team review**

## 1. Problem statement

The financial regulatory environment is becoming increasingly complex due to technological innovation, evolving financial products and frequent policy developments across jurisdictions. Both regulated entities and regulatory bodies face significant burdens in monitoring regulatory developments, conducting gap analyses, maintaining policies and drafting consultation or governance documents.

## 2. Proposed solution

Develop a human-supervised system that uses retrieval-augmented generation (RAG) and an agent workflow to prepare a proposed update to an existing regulatory or compliance document. The primary deliverable is a traceable draft response to a policy change, such as an updated SPM document or its affected sections. Each proposed revision should be reviewable against the relevant policy intent and source passages. The reviewer retains approval authority.

Standalone impact analysis remains a possible extension. Identifying affected documents and sections is still required within the drafting workflow. A separate impact-analysis deliverable would require its own validation method and is deferred from the initial scope.

## 3. Product and system scope

1. **Policy input and retrieval.** Ingest a policy intent and retrieve candidate documents and passages from an approved corpus of earlier document versions. Preserve source, page and version information where available.
2. **Document review.** Present candidate documents with supporting evidence. Let the reviewer add or remove documents and approve the scope.
3. **Section review.** Identify affected sections in the approved documents. Let the reviewer correct and confirm the section scope before drafting.
4. **Draft review.** Generate proposed revisions using drafting guidance for regulatory terminology and house style. Let reviewers compare the proposed text with the original, inspect evidence, request revisions and approve the draft.
5. **Interface and orchestration.** Begin with a simple review interface and an integrated proof of concept. Use LangGraph as the working choice for coordinating the review stages and resuming after human input. Develop the fuller website and reviewer experience in subsequent milestones.

The December prototype should demonstrate the main path for one approved sample. Formal evaluation and a complete interface belong to later milestones.

## 4. Evaluation plan

Replay historical changes using the original policy intent and an approved corpus limited to document versions available before the actual revision. Keep the published revision outside the retrieval corpus and drafting inputs. Use it as the reference after the run.

- **Document retrieval.** Compare the retrieved documents with the known affected documents. Report recall and precision at the selected retrieval depth where reference labels support them.
- **Section selection.** Compare proposed sections with the sections actually amended. Record omissions and unnecessary changes. Preserve proposals before and after reviewer input so the contribution of each review stage is visible.
- **Draft quality.** Compare the AI draft with the published wording and amendment areas. Use wording similarity alongside domain review of policy fidelity, terminology, house style and unsupported changes. Record valid differences where the published text and draft express the same intent.
- **Reviewer interaction.** In later validation, ask representative reviewers to inspect evidence, change scope and request a revision. Record whether they can complete those tasks and where they encounter friction.

## 5. Milestones and expected learning hours

Hours are proposed learning estimates **per team member**, covering relevant research, experimentation and reflection. Confirm them against the course requirements and workload once the official schedule is available. The later windows are provisional.

| Milestone | Target | Evidence of completion | Estimated learning hours |
| --- | --- | --- | ---: |
| Integrated proof of concept and first report draft | Internal check-in on 27 Dec 2026, first report draft and initial POC target on 31 Dec 2026 | One sample work-through using the RAG pipeline, an initial LangGraph workflow and a basic review UI. Record integration gaps at the check-in. | 10–15 |
| Midterm progress report and evaluation design | Jan–Feb 2027 | Demonstrate the document, section and draft review stages. Prepare historical cases and references, define metrics and run a pilot evaluation if case access permits. | 18–25 |
| Product demonstration and presentation | Mar–Apr 2027 | Present a working reviewer interface, an integrated drafting workflow and evidence from the evaluation. Document limitations and reviewer feedback. | 20–30 |
| Refinement and final wrap-up | Approximately 1–2 months after the presentation, subject to the course schedule | Address priority findings, rerun affected checks and evaluation cases, and deliver the final report and handover documentation. | 10–15 |

## 6. Team responsibilities

- **Daniel** leads the RAG pipeline proof of concept and embedding-model investigation.
- **Frankie** investigates API choices and leads the design of the review UI and future website.
- **Jasmine** develops agent drafting skills that reflect regulator and compliance-officer expectations and make drafts easier for reviewers to assess and revise.
- **Ricky** leads repository agent workflows, LangGraph orchestration and workflow integration.

At the 27 December internal check-in, each owner will report progress and flag integration gaps ahead of the 31 December milestone.

## 7. Project records

The repository holds implementation, report drafts and technical decisions. The separate ChatGPT project supports academic research, discussion of approaches and second review. Record agreed decisions in the repository so they carry forward across tasks.

- [System architecture](Architecture.md)
- [LangGraph decision record](decisions/0001-langgraph-orchestration.md)
- [Supervisor consultation minutes](meetings/2026-12-17/minutes.pdf)
