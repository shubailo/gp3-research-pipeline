---
name: graphify
description: "Query, audit, build, and refresh GP3 dual-scope Graphify knowledge graphs (System Architecture + isolated Per-Project study dossiers) via local MCP tools, GRAPH_REPORT.md, or CLI while enforcing P0 Rule #10 (0 PDF nodes). Use first before reading raw source files for codebase architecture, methodology navigation, or cross-dossier lookup."
---

# GP3 Graphify Knowledge Graph Skill (Codex Token-Saving Workflow)

Use this skill **before** opening raw `.py`, `.R`, or `.md` files whenever exploring codebase architecture, CTM methodology rules, or cross-dossier project relationships.

## 1. Token-Saving Fast Path (Graph-First, Read-Last)

1. **System & CTM Methodology (`src/`, `.agent/`, `data/wiki/methodology/`):**
   - Inspect `graphify-out/GRAPH_REPORT.md` first for architectural hubs and community summaries.
   - Use the `graphify-gp3-system` MCP server (`query_graph`, `get_node`, `get_section`, `shortest_path`, `god_nodes`) or run `python src/run_pipeline.py graph query "<question>"`.
2. **Active MCP-Wired Projects (`meta_hyperglycaemia`, `neonatal_catheter_locks`, `teaching`):**
   - Query the corresponding isolated MCP server (`graphify-meta-hyperglycaemia`, `graphify-neonatal-catheter-locks`, `graphify-teaching`) or inspect `projects/<slug>/graphify-out/GRAPH_REPORT.md`.
3. **CLI-Only Projects (Zero MCP Token Overhead):**
   - Query any other built project graph directly via `python src/run_pipeline.py graph query "<question>" --project <slug>` or read `projects/<slug>/graphify-out/GRAPH_REPORT.md`.
4. **Raw Files Only When Necessary:**
   - Open raw source files only after graph lookup identifies the exact file, symbol, or section needed for editing or exact line verification.

## 2. CLI Commands (`src/run_pipeline.py graph ...`)

- **Check status & P0 Rule #10 PDF-exclusion audit across all scopes:**
  ```powershell
  python src/run_pipeline.py graph status
  ```
- **Query, explain, trace paths, or inspect architectural hubs:**
  ```powershell
  python src/run_pipeline.py graph query "<question>" [--project <slug>] [--depth 3] [--budget 3000]
  python src/run_pipeline.py graph explain "<node>" [--project <slug>]
  python src/run_pipeline.py graph path "<src>" "<dst>" [--project <slug>]
  python src/run_pipeline.py graph god-nodes [--project <slug>] [--top 15]
  ```
- **Build or refresh graphs after modifying code, methodology, or verified dossiers:**
  ```powershell
  python src/run_pipeline.py graph build [--project <slug>|--all]
  ```
- **Sync active MCP servers:**
  ```powershell
  python src/run_pipeline.py graph sync-mcp [--projects <slug1,slug2>|--all]
  ```
  *(Note: `sync-mcp` updates Antigravity's `mcp_config.json` from `.agent/graphify_mcp_active.json`; keep `.codex/config.toml` aligned when changing active MCP projects.)*

## 3. Hard Boundary — P0 Rule #10 (Zero PDF Nodes)

- Raw primary study PDFs (`*.pdf`) and spreadsheets (`*.xlsx`, `*.csv`) are strictly excluded from all Graphify indexes via `.graphifyignore` and deterministically audited (`0 PDF nodes` check).
- **NEVER** use Graphify or graph summaries to extract primary quantitative study outcomes (`n`, `N`, `Mean`, `SD`, `Median`, `IQR`, `aOR`, `95% CI`). Direct full-text reading with verbatim provenance (page, table, row, column, footnote quote) in `projects/<slug>/data/study_dossiers/<study_id>.md` is mandatory.
