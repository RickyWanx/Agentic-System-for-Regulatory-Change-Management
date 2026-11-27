# Multi-Agent RAG System for Regulatory Policy Change Management

A planned human-in-the-loop prototype to help review regulatory changes, find supporting evidence, and prepare policy drafts. It will assist reviewers, not make regulatory or policy decisions for them.

> **Retrieve broadly; read precisely; draft conservatively; verify explicitly.**

## Status

Planning stage: the repository contains documentation and placeholder folders; the application is not yet implemented.

## Roadmap

1. Build a simple retrieval-augmented generation (RAG) pipeline: load PDFs, chunk and embed text, retrieve relevant passages, and summarise them with citations.
2. Add controlled drafting, with human approval of document scope and review of drafts.
3. Add specialized agents for tasks such as comparison, assessment, and evidence checking.
4. Expand evaluation; perform basic retrieval and citation checks from the start.
5. Add a chat interface and plan deployment.

## Repository

- [docs/](docs/) — project documentation, including the [blueprint](docs/Blueprint.md) and [architecture](docs/Architecture.md).
- [src/](src/) — planned ingestion, retrieval, agent, workflow, and evaluation modules.
- [data/](data/) — source data for the RAG prototype.
- [AGENTS.md](AGENTS.md) — coding instructions for development assistants.

Use only authorized data. Do not commit credentials or confidential documents.

