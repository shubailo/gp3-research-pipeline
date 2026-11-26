---
trigger: always_on
description: Consult the GP3 dual-scope Graphify knowledge graphs (System Architecture + Per-Project Study Dossiers) while enforcing P0 Rule #10 (strict PDF exclusion).
---

# GP3 Graphify Knowledge Graph Rule (Dual-Scope + P0 Rule #10 Guardrail)

This workspace maintains **two strictly isolated tiers** of deterministic Graphify knowledge graphs:

1. **System & Methodology Graph (`graphify-out/graph.json`, MCP: `graphify-gp3-system`):**
   - Covers `src/*.py`, `.agent/`, `AGENTS.md`, `MENTORS.md`, `PROJECT.md`, and the 13 CTM methodology chapters in `data/wiki/methodology/`.
   - Use for software architecture, linter blast-radius analysis, and CTM / Cochrane v6.5 methodology navigation.
2. **Per-Project Isolated Graphs (`projects/<slug>/graphify-out/graph.json`, MCP: `graphify-<slug>`):**
   - Covers verified Markdown study dossiers (`data/study_dossiers/*.md`), `PROTOCOL.md`, `PROSPERO_DRAFT.md`, `MANUSCRIPT_*.md`, and project scripts (`scripts/*.py`, `scripts/*.R`).
   - Strictly isolated per project so PICO definitions and endpoints never cross-pollinate across cohorts.

## Mandatory Operational Rules

- **Orientation First:** For codebase, methodology, or cross-dossier navigation questions, query the appropriate Graphify MCP server (`query_graph`, `get_node`, `shortest_path`, `get_section`) or run:
  - System scope: `python src/run_pipeline.py graph query "<question>"`
  - Project scope: `python src/run_pipeline.py graph query "<question>" --project <slug>`
- **⛔ P0 Rule #10 Hard Boundary (Full-Text Verbatim Reading Mandate):**
  - Raw primary study PDFs (`*.pdf`) are **strictly excluded** from all Graphify indexes via `.graphifyignore` and audited by `src/graphify_manager.py` (`0 PDF nodes` check).
  - **NEVER** attempt to extract primary quantitative study outcomes (`n`, `N`, `Mean`, `SD`, `Median`, `IQR`, `aOR`, `95% CI`) via Graphify or semantic PDF chunking. All primary data extraction MUST be performed by reading the full-text PDF/XML directly and recording verbatim provenance (page, table, row, column, footnote quote) in `projects/<slug>/data/study_dossiers/<study_id>.md`.
- **Keeping Graphs Current:** After modifying Python scripts, methodology docs, or verified study dossiers, run:
  - `python src/run_pipeline.py graph build` (System graph)
  - `python src/run_pipeline.py graph build --project <slug>` (Project graph)
  - `python src/run_pipeline.py graph build --all` (Rebuild all + sync active MCP config + run P0 PDF-exclusion audit)
- **Selective MCP Registration:** Only `graphify-gp3-system` and projects listed in `.agent/graphify_mcp_active.json` are registered as always-on MCP servers (`python src/run_pipeline.py graph sync-mcp --projects <slug1,slug2>` or `--all`). All other projects remain queryable via `graph query ... --project <slug>` at 0 MCP prompt tokens.
