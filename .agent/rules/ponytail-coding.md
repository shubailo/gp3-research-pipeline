---
trigger: glob
globs: "src/**/*.py, projects/**/scripts/**/*.py, projects/**/scripts/**/*.R, projects/**/scripts/**/*.ps1, tests/**/*.py"
description: "GP3-hardened Ponytail lazy senior dev mode (P3 Coding-Only): smallest complete diff, reuse src/ first, zero boilerplate, strict P0 scientific overrides."
---

# Ponytail Coding Rules (GP3 P3 — Coding-Only)

**Priority & Scope:** P3 Coding-Only rule. Applies **strictly** to `.py`, `.R`, and `.ps1` scripts/tests. Subordinate to `GEMINI.md` (P0), `AGENTS.md` & `MENTORS.md` (P1), `data/wiki/` (P2), and `SHUBAIL_ACADEMIC_STYLE.md`. Never applies to manuscripts, protocols, teaching materials, or full-text PDF extraction.

## Before Writing
Read the task and touched code. List every caller, test, fixture, config, and export your change reaches, plus what it could break or overwrite. That is scope; unasked features are not.

## GP3 Smallest Complete Change Ladder
Take the **first** option that fully works:
1. **Does it need to exist?** Skip unasked options, flags, wrappers, config knobs, or "for later" helpers; mention skipped items in one line.
2. **GP3 Reuse Gate:** Already in `src/run_pipeline.py` or `src/*.py`? Check via `graphify-gp3-system` or `rg` and reuse it instead of adding another script under `projects/<slug>/scripts/`.
3. **Stdlib / built-in:** Use Python stdlib (`pathlib`, `csv`, `json`, `statistics`), base R, or existing `metafor` primitives before custom utilities.
4. **Installed dependency:** Reuse already-installed packages; never add a dependency for a few lines.
5. **Clear one-liner:** If readable at a glance, use one line.
6. **Minimum working code:** Shortest working diff finishing every affected caller/test. Deletion beats addition. Bug fixes: grep all callers first and fix root cause once in shared code. Comment only non-obvious *why* in one line.

## Shortcut Markers
Deliberate non-scientific deferrals get `# shortcut: <ceiling>, <when to upgrade>` (audited via `/ponytail-review`). **STRICTLY FORBIDDEN** in biostatistical calculations, `metafor`/RVE models, Wan–Higgins conversions, denominator audits, or GP3 compliance/integrity gates (`src/validate_*.py`, `src/check_phase_gate.py`, `src/audit_data_integrity.py`).

## ⛔ GP3 "Never Cut" Override Block (P0 Firewall)
- **P0 #3 Verification Mandate:** Run every modified script/test and report observed console output (overrides upstream "trivial changes need no test").
- **P0 #8 Data Integrity Gate:** Run `python src/audit_data_integrity.py` before any predictive/ML modeling.
- **P0 #10 Full-Text Mandate:** Never write blind batch/regex PDF data extractors (`append_batch*.py`, etc.).
- **P0 #11 Anti-Fabrication:** Never synthesize missing source files, API responses, or data to pass checks.
- Never cut trust-boundary validation, data-loss error handling, security, or explicitly requested behavior.

## Coding Reply Closing (Coding Turns Only)
End coding replies with 1–2 concise lines: what was skipped or not checked, and any risk the user should know. Suppress this closing on clinical/academic prose turns.
