---
name: shubail-manuscript-drafting
description: >-
  Use this skill whenever preparing, drafting, revising, or formatting biomedical and
  translational manuscripts (Introduction, Materials and methods, Results, Discussion) in
  Shubail Abdulrahman's deductive PTE TMI style while maintaining 0% AI detection, raw data
  and formula fidelity, and journal-ready Word (.docx) output.
---

# Shubail Manuscript Drafting Workflow (Data-First, 0% AI, Dékáni Style)

Follow this 5-step sequence before and during every manuscript draft or revision. Read [references/shubail_style_dna.md](./references/shubail_style_dna.md) when drafting prose or patching AI-flagged sentences.

## Step 0: Data-First Pre-Draft Forensic Audit (Before Writing Methods or Claims)

Before drafting Methods, sample sizes (`n`), or quantitative claims from primary datasets:
1. Run a read-only Excel/CSV ID audit checking unique `Animal_ID` counts, repeated testing across treatments/dates, exact duplicate columns, and cross-cohort overlap (simultaneous recording vs. separate cohorts).
2. Reverse-engineer derived variables directly from raw workbook values and Excel cell formulas (e.g., Panlab OxyletPro `EE = (3.815 + 1.232 * RER) * VO2 * 1.44` in `kcal/day/kg` vs. assumed textbook Weir constants `16.3 * VO2 + 4.57 * VCO2` in `J/min/kg`). Never report unverified textbook constants or unit normalizations (`kg` vs. `kg^0.75`).
3. Verify the exact chronological chain (age at allocation, intervention duration, last exercise session relative to surgery, recovery window, functional `PGE₁` test, and peptide recordings).
4. Whenever audit discrepancies exist or counts are unconfirmed, use only compact `(final group sizes: n = TBD)` inline markers in prose and deliver a separate forensic report to the co-authors.

## Step 1: Title–Hypothesis–Data Triangulation

- Verify 1:1 alignment between Title, Aim, Hypothesis, and planned/actual statistical contrasts.
- Avoid strong directional verbs (`restore`) unless baseline impairment in the control group (`NF12`) and rescue in intervention groups are established.
- Never claim `"differentially improve"` across interventions solely from one group showing `p < 0.05` and the other `p >= 0.05` (Gelman–Stern fallacy); confirm or explicitly plan the direct between-intervention interaction/comparison.

## Step 2: Deductive "Dékáni Pályamunka" Prose + Skeleton-Preserving Methods

- Consult [references/shubail_style_dna.md](./references/shubail_style_dna.md) for the Introduction, Results, and Discussion blueprints and the paired `0% vs. 89.2% AI` contrast catalog.
- **Deductive Funnel Introduction (4 paragraphs):** Open directly with the target physiological system (never a generic textbook sentence). Ensure each paragraph follows causally from the mechanism of the preceding paragraph rather than stacking disconnected literature claims. Close Paragraph 4 with T/1 study aims and continuous-prose T/1 hypotheses.
- **Skeleton-Preserving Methods (4 continuous paragraphs):** Write `Animals & interventions`, `Surgery, cannula & histology`, `Thermoregulatory recordings`, and `Indirect calorimetry, ICV treatments & statistics` as 4 continuous paragraphs with zero bullet/numbered lists and zero `###` micro-subheadings during drafting and ZeroGPT testing. Inject missing reproducibility details into proven 0%-white PTE TMI sentence skeletons rather than rewriting clean paragraphs from scratch. Defer numbered `2.1.–2.5.` subheadings until final post-ZeroGPT journal formatting.

## Step 3: External LLM Review Filter & Differential ZeroGPT Patching

When receiving feedback from ChatGPT or external reviewers alongside ZeroGPT paragraph screenshots:
1. **Never touch already 0%-white paragraphs** unless a real factual, citation, or grammatical bug sits inside them.
2. **Adopt logic, reject prose:** Accept scientific, statistical, or chronological critiques, but never paste external AI smooth transition bridges (`"These effects are mediated, in part, by..."`), tacked-on `-ing` participle tails (`, showing/indicating...`), or Rule-of-Three triplets (`to A, B, and C`). Rewrite flagged spans inside direct PTE TMI syntax using concise relative clauses (`", which indicates..."`).
3. **Zero AI meta-chatter:** Never insert bracketed editorial sentences (`[... pending verification]`) into manuscript prose; keep unresolved blanks strictly as `(n = TBD)`.
4. **Split statistical/calorimetry mega-sentences:** Split `>30`-word compound sentences using active T/1 transitions (`"From these gas values, we calculated..."`) and group ANOVA factors cleanly without stacked parentheticals.

## Step 4: Journal-Ready `.docx` Compilation & Deterministic Verification

Compile verified Markdown to Word `.docx` using [scripts/compile_manuscript_docx.py](./scripts/compile_manuscript_docx.py):

```bash
python ".agent/skills/shubail-manuscript-drafting/scripts/compile_manuscript_docx.py" --input "<MANUSCRIPT.md>" --output "<MANUSCRIPT.docx>" --require-corr-star "¹*"
```

Confirm in stdout that paragraph structure checks pass, `has_double_star=False`, `corr_star=True`, `leaked_star=False`, and native Word XML subscript runs (`c, s, a, 1, 2`) are verified. Use `--mirror` if maintaining a secondary `.docx` copy; locked Word files are reported as `SKIPPED (locked by Word)` without losing primary output.

## Meta-Analysis Manuscripts (CTM Template & `vA`–`vG` Hybrid)

While primary experimental manuscripts strictly preserve the 4-paragraph continuous Methods structure above, systematic review and meta-analysis manuscripts MUST load [`CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md`](../../../data/wiki/templates/CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md) and [`13_manuscript_drafting_and_versioning.md`](../../../data/wiki/methodology/13_manuscript_drafting_and_versioning.md):
1. **CTM Drafting Sequence & Budgets:** Draft in order `Methods -> Results -> Conclusion -> Discussion -> Introduction` after 6-sentence Group Meeting approval; track versions `vA`–`vG` (`vA <= 5000` words; `vB`–`vG` Green `<= 3000`, ceiling `< 3500`; combined main Figures + Tables `<= 5–7`; Abstract `250–300` words).
2. **Phase-Aware Hybrid PRISMA Subheadings:** During `vA`–`vC` drafting and ZeroGPT 0% AI checks, the 8 PRISMA `Methods` subheadings may remain HTML-commented (`<!-- ### Eligibility criteria -->`) to maintain continuous prose; from `vD` (SMS & internal review) through `vG` (submission), all 8 PRISMA `Methods` subheadings MUST be active.
3. **Original PTE TMI Prose & Modern Statistics:** Never copy CTM archival example sentences or AI clichés (`crucial`, `pivotal`, `furthermore`) verbatim; rewrite all prose in original PTE TMI syntax grounded in R (`meta`/`metafor`/`clubSandwich`), REML/Paule–Mandel + HKSJ, and Multilevel RVE, include Hegyi et al. 2021 (PMID: `34312557`), and validate every stage via `python src/run_pipeline.py validate-manuscript <target> --stage <vA..vG>`.
