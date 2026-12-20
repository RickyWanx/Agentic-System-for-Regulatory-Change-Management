# 0004 — Case state and persistence

**Status** · Coordinator-approved POC plan, 20 December 2026. Local single-reviewer scope.

Resumption requires the exact decisions, source editions and wording a reviewer saw. Use a serializable TypedDict per thread and Pydantic at boundaries. Separate proposals from approved values and keep an explicit history of reviews, corrections, invalidations, errors and drafts. Pass only relevant fields to each role.

SQLite checkpoints support local recovery. In-memory checkpoints simplify tests, with temporary SQLite for restart checks. Conversation memory can lose decisions or leak assumptions between cases. A distributed event store would add unnecessary infrastructure. Version checks cost effort and history increases storage. Local checkpoints provide no tamper resistance or production concurrency guarantee. Cross-case agent memory is deferred.
