---
name: ponytail-review
description: "GP3-hardened Ponytail code review & shortcut debt ledger. Audits diffs or scripts for bugs, GP3 P0 compliance (#3/#8/#10/#11), broken callers, missing tests, over-engineering/src-reuse opportunities, and `# shortcut:` markers. Use on /ponytail-review, code review, or shortcut debt requests."
---

# GP3 Ponytail Review & Debt Ledger

Read-only audit skill (`P3`). Explains every finding concisely and verifies callers, not just diffs.

## Mode A — Code & Diff Review (Default)
Target what the user specifies (uncommitted/staged diff, branch, PR, or named script); default to uncommitted changes or last commit. Read touched code, callers (`rg`), and related tests first.

Report findings ordered by severity:
1. **Bug & Statistical Accuracy:** Wrong logic, edge cases (empty, zero, rounding, NaNs, timezones), Wan–Higgins / denominator errors, or a fix applied in one caller while shared code remains broken.
2. **GP3 P0 & Safety Violations:** Blind batch PDF extraction (`P0 #10`), missing `audit_data_integrity.py` gate (`P0 #8`), fabricated/fallback test data (`P0 #11`), missing run verification (`P0 #3`), path/injection/secrets risks, swallowed errors, or data loss.
3. **Broken Callers & Contracts:** Signature/return/CLI changes breaking `src/run_pipeline.py` or `tests/*.py`.
4. **Missing Verification / Test:** Non-trivial branches, parsers, or stats code lacking a small test or runnable self-check.
5. **Lean & GP3 Reuse:** Dead code, speculative abstractions/configs, or a `projects/<slug>/scripts/` helper duplicating `src/*.py` (name the reusable path).

## Mode B — Shortcut Debt Ledger
Trigger when the user asks for `debt`, `shortcuts`, or `shortcut:` markers.
1. Scan with: `git grep --no-index --exclude-standard -nE '(#|//|/[*]) ?(shortcut|ponytail):'` (or a user-named marker).
2. Output one line per match grouped by file:
   `<file>:<line>, <what was simplified>. ceiling: <limit>. upgrade: <trigger>.`
3. Tag any marker missing an upgrade trigger as `no-trigger`.
4. Flag any `shortcut:` inside statistical, conversion, extraction, or `src/validate_*.py` / `src/check_phase_gate.py` / `src/audit_data_integrity.py` files as a **P0/P3 VIOLATION**.
5. End with `<N> markers, <M> with no trigger.` (or `No shortcut debt. Clean ledger.`).

## Boundaries
Read-only report: modifies nothing unless the user explicitly asks to apply fixes or write a ledger file.
