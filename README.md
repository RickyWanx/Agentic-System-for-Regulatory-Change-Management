# Agentic System for Regulatory Change Management

A local proof of concept for reviewing proposed regulatory amendments. A reviewer decides policy direction, document roles, the provision plan and the exact wording. LangGraph pauses at each decision and saves the case in SQLite.

**Use public or synthetic material only.** The default demonstration uses a scripted incident-reporting example. It works offline after installation. It requires no API key, embedding model, PDF corpus or vector database.

## Run locally

Use Python 3.12 from the repository root. On macOS or Linux, run

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-poc.txt
python -m streamlit run streamlit_app.py --server.address 127.0.0.1 --server.port 8501 --server.headless true --browser.gatherUsageStats false
```

On Windows PowerShell, use `py -3.12 -m venv .venv` and `.\.venv\Scripts\Activate.ps1` for the first two commands. If the project environment already exists, activate it and continue with installation.

Open [the local review app](http://127.0.0.1:8501). Keep it on localhost. One process and a trusted reviewer are assumed. The reviewer label records attribution without authenticating anyone.

## Walk through a case

1. **Create.** Set the reviewer label. Keep **Offline mock**, use the prefilled 24-hour reporting example and choose **Start review**. Copy the full case ID from the sidebar. For multiple options, try “Improve incident reporting” instead.
2. **G1 · Policy direction.** Inspect assumptions and questions. Combine options or edit **Direction to approve**. Approve the direction to start discovery.
3. **G2 · Document scope.** Add or remove items in **Documents under review**, expand evidence and correct classifications and reasons. Keep Incident reporting as **amend** and Operational response as **reference** for the sample. Only amendment documents can be edited. Excluded documents stay out of drafting.
4. **G3 · Amendment plan.** Inspect the original, amend the plan or select other eligible provisions. Keep the target provision among its evidence. Approve the plan to generate wording and run validation.
5. **G4 · Draft approval.** Check the original, replacement, diff, rationale, citations and findings. The sample flags a 48-hour internal escalation deadline. Inspect that issue before deciding. Use **Edit wording**, leave the text field and choose **Save edits and validate**. Alternatively, open **Request revision or clarification**, enter “use shall” and choose **Request revision**. Each revision creates a new version.
6. **Return and resume.** Before final approval, open **Return to an earlier gate**, select G1 and confirm **Return to G1**. Reapprove the affected decisions. Expand **Review and draft history** to inspect earlier versions. To test recovery, stop the server with Ctrl+C, rerun the Streamlit command, paste the case ID and choose **Resume case**. Only submitted actions persist.
7. **Export.** Resolve or explicitly acknowledge findings, then choose **Approve exact draft** and **Export approved proposal**. The JSON contains the current approvals, source records, wording, diff and validation. Full review history stays local. Completed cases are read-only. No authoritative document is changed.

## Optional model execution

The OpenAI route uses the same synthetic sources. It sends role-specific inputs that may include intent, decisions, approved text, feedback and proposed wording. Use it only with authorization for all case material. Network access and API charges are possible.

Install the SDK with `python -m pip install "openai>=2,<3"`. Set `OPENAI_API_KEY` through your private environment and `OPENAI_MODEL` to an available model supporting structured Responses API outputs. Restart the app, choose **OpenAI** and consent for that case, including later retries and revisions. Never enter credentials in a case. The case records the model name and consent. Resuming requires the same model configuration to make further calls.

The default is two attempts per role including the initial call. Set `POC_ATTEMPTS` to 1–3 before launch. Each SDK request has a 30-second timeout and no automatic SDK retries. `POC_MAX_OUTPUT_TOKENS` defaults to 3500 and accepts 256–8000. Repeated human requests can incur additional costs. There is no billing cap. Failed stages pause with retry and applicable return actions.

## Verification and status

With the POC dependencies installed, run

```sh
python -m unittest src.evaluations.test_workflow -v
```

To include the existing retrieval prototype, install the original dependencies as well.

```sh
python -m pip install -r requirements.txt
python -m pip check
python -m unittest src.evaluations.test_workflow src.evaluations.test_rag -v
python -m src.workflows.rag --help
```

| Area | Evidence from this POC |
| --- | --- |
| Coordinator plan | [ADRs 0001–0007](docs/decisions/) and [workflow](docs/Architecture.md). Team integration contracts remain provisional. |
| Implemented | Five role projections, four LangGraph interrupts, human corrections, version checks, reversible approvals, history, SQLite restart, Streamlit and JSON export |
| Checked offline | 18 workflow and 20 existing RAG tests passed together on Python 3.12. The minimal install skips three checks requiring optional SDK or retrieval packages. |
| Checked in Chromium | Combined options, changed scope, revised and manually edited drafts, returned to G1/G2/G3, restarted the server, resumed by ID and verified the downloaded JSON against renewed approvals |
| Implemented with limited verification | OpenAI calls tested through a stubbed SDK. PDF excerpt mapping tested with stubbed retrieval. Live calls, real corpus integration and actual drafting guidance remain unverified. |

The synthetic corpus contains four documents and five provisions. The mock uses fixed rules and supports limited feedback. It cannot interpret arbitrary regulatory changes. The existing [retrieval CLI](src/workflows/rag.py) remains separate. Its PDF versions and inferred headings cannot establish an exact editing baseline. Indexing and search may download an embedding model, and `ask` requires `--send-to-openai`.

Case data lives in the Git-ignored `data/poc.sqlite3` and SQLite sidecar files. Protect these local files and downloaded exports. Storage has no tamper-proof audit or production access controls. Schema and scope checks cannot establish policy correctness, citation relevance or immunity to prompt injection. Formal AI evaluation and production deployment are deferred.

## Project documents

- [Proposal, milestones and responsibilities](docs/Proposal.md)
- [Workflow, interface contracts and safety boundaries](docs/Architecture.md)
- [Technical decisions](docs/decisions/)
- [Meeting agendas and minutes](docs/meetings/)
