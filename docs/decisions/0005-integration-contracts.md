# 0005 — Independent Python interfaces

**Status** · Coordinator-approved direction, 20 December 2026. Confirm details with component owners.

Integration can proceed while retrieval, guidance and the future UI evolve independently. Use typed Python operations in one process. Waiting for final components would delay workflow testing. Directly coupling them would make substitutions expensive. Each interface requires coordination and mock behavior may diverge from real services.

- Daniel's source boundary provides corpus search, scoped search and exact provision retrieval. Keep edition, location, excerpt and source identity separate from case-specific classifications. A ranked excerpt cannot establish an exact editing baseline.
- Jasmine's drafting guidance comes from an explicitly trusted Markdown file. Record its version. Compute differences in code using trusted original wording.
- Frankie's UI uses create, inspect, review, reopen, resume and export operations. The backend checks expected case, gate and version. Provider calls use a separate configurable interface.
- Ricky owns the graph, case schema and review authority. Retain approved source references, decisions and proposals for later inspection.

These interfaces avoid a separate web service during the POC. Review the contracts when integrating the team components.
