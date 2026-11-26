# CTM Meta-Analysis Manuscript Working Template (`vA`–`vG`)

> **Standard:** Centre for Translational Medicine (CTM / Semmelweis University) · Cochrane Handbook v6.5 · PRISMA 2020 · `SHUBAIL_ACADEMIC_STYLE.md`  
> **Methodology Chapter:** [`13_manuscript_drafting_and_versioning.md`](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/data/wiki/methodology/13_manuscript_drafting_and_versioning.md)  
> **Archival Original CTM Template:** [`CTM_META_ANALYSIS_MANUSCRIPT_GUIDE_ORIGINAL.md`](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/data/wiki/resources/CTM_META_ANALYSIS_MANUSCRIPT_GUIDE_ORIGINAL.md)

<!--
GP3/CTM MANUSCRIPT BUDGET & HYBRID DRAFTING RULES:
1. Drafting Order (CTM Module 17): Methods -> Results -> Conclusion -> Discussion -> Introduction (only draft story sections after Group Meeting 6-sentence approval).
2. Dual-Tier Main Body Word Count (Introduction + Methods + Results + Discussion + Conclusion):
   - Stage vA: <= 5,000 words (content completion phase)
   - Stages vB-vG: <= 3,000 words GREEN target (CTM Moodle v22 strictest common journal limit); 3,001-3,500 words YELLOW warning (within CTM <3,500 ceiling); > 3,500 words RED error.
3. Visual Budget: Maximum 5-7 combined main Figures + Tables (move additional items to Supplementary Material).
4. Phase-Aware Hybrid PRISMA/ZeroGPT Rule:
   - During vA-vC prose drafting and ZeroGPT 0% AI checks, the 8 PRISMA ### subheadings under Methods may be temporarily HTML-commented (e.g., `<!-- ### Eligibility criteria -->`) to preserve continuous prose.
   - From vD (SMS & internal co-author review) through vG (submission), all 8 PRISMA Methods subheadings MUST be active.
5. Originality & Anti-AI Rule: Rephrase all narrative sentences into original PTE TMI / Shubail syntax without copying template wording verbatim and without AI cliches.
-->

## Manuscript Stage & Project Metadata

- **Project Slug:** `[INSERT PROJECT TITLE / SLUG]`
- **Date:** `[YYYY-MM-DD]`
- **Stage:** `vA-1`
- **Target Journal:** `[INSERT TARGET JOURNAL]`
- **PROSPERO ID:** `[INSERT CRD4202XXXXXXXX]`

---

# [INSERT PICO / RESULTS-ALIGNED MANUSCRIPT TITLE]: A Systematic Review and Meta-Analysis

**[INSERT FIRST AUTHOR, MD candidate]¹; [INSERT CO-AUTHOR 2]¹; [INSERT CO-AUTHOR 3]²; [INSERT METHODOLOGICAL SUPERVISOR / SMS]²; [INSERT SENIOR AUTHOR / PI]¹,²\***

¹ [INSERT DEPARTMENT / INSTITUTE, e.g., Institute for Translational Medicine, Medical School, University of Pécs, Pécs, Hungary]  
² Centre for Translational Medicine, Semmelweis University, Budapest, Hungary  
³ [INSERT CLINICAL / RESEARCH DEPARTMENT, UNIVERSITY, CITY, COUNTRY]

\*Corresponding author: [INSERT CORRESPONDING AUTHOR, MD, PhD]  
Postal address: [INSERT POSTAL ADDRESS, e.g., H-7624 Pécs, Ifjúság út 13, Hungary]  
Tel.: [INSERT PHONE NUMBER]  
E-mail address: [INSERT CORRESPONDING AUTHOR EMAIL]

**Full Word Count:** `[INSERT WORD COUNT]` words *(excluding abstract, references, tables, and figure legends; target `<= 3000` words, ceiling `< 3500` words)*

**Conflict of interest:** `[INSERT CONFLICTS OR "The authors declare no conflicts of interest."]`

**CRediT author contribution:**  
`[INSERT INITIALS]`: conceptualisation, project administration, methodology, formal analysis, writing – original draft; `[INSERT INITIALS]`: conceptualisation, data curation, writing – review & editing; `[INSERT INITIALS]`: conceptualisation, methodology, formal analysis, visualization, writing – review & editing; `[INSERT INITIALS]`: conceptualisation, funding acquisition, supervision, writing – review & editing.  
All authors certify that they have participated sufficiently in the work to take public responsibility for the content, including participation in the concept, design, analysis, writing, or revision of the manuscript.

**Funding:**  
[INSERT INSTITUTIONAL AND GRANT FUNDING DETAILS, e.g., Funding was provided by the Centre for Translational Medicine, Semmelweis University, and relevant national/institutional grants.]  
Sponsors had no role in the design, data collection, analysis, interpretation, and manuscript preparation.

**Ethical approval:**  
No ethical approval was required for this systematic review with meta-analysis, as all data were already published in peer-reviewed journals. No patients were involved in the design, conduct, or interpretation of our study. The datasets used in this study can be found in the full-text articles included in the systematic review and meta-analysis.

**Acknowledgement:** `[INSERT ACKNOWLEDGEMENTS OR "None to declare."]`

---

# Abstract

*(Target length: ~250–300 words, structured per PRISMA 2020 for Abstracts)*

### Introduction
[INSERT 2–3 SENTENCES: disease burden, pathophysiological/clinical gap, and review objective.]

### Methods
[INSERT 3–4 SENTENCES: PROSPERO ID, search date and databases (MEDLINE/PubMed, Embase, CENTRAL), eligibility criteria, RoB tool, and random-effects model estimator.]

### Results
[INSERT 4–5 SENTENCES: screened and included study counts, pooled sample size, primary efficacy and safety effect estimates with 95% CIs and I², and GRADE certainty.]

### Conclusion
[INSERT 1–2 SENTENCES: direct evidence-backed answer and primary clinical implication.]

**Keywords:** `[INSERT KEYWORD 1]`, `[INSERT KEYWORD 2]`, `[INSERT KEYWORD 3]`, `[INSERT KEYWORD 4]`, `meta-analysis`

---

# Key Points

1. [INSERT KEY POINT 1: core epidemiological or mechanistic premise.]
2. [INSERT KEY POINT 2: principal pooled efficacy and safety finding with exact effect direction.]
3. [INSERT KEY POINT 3: actionable bedside practice or guideline implication.]

---

# Introduction

*(Target length: ~350–400 words. Draft AFTER completing Methods, Results, Conclusion, and Discussion. Follow the 4-paragraph deductive funnel from `SHUBAIL_ACADEMIC_STYLE.md`: avoid generic textbook definitions and AI clichés.)*

[INSERT PARAGRAPH 1 — Direct disease burden and clinical context: exact global/regional incidence, baseline morbidity, and mortality rates of the target condition.]

[INSERT PARAGRAPH 2 — Physiological/mechanistic pathway: causal link connecting the target system, intervention or exposure, and organ/clinical injury without isolated quote stacking.]

[INSERT PARAGRAPH 3 — Conflicting clinical evidence and white spot: contrast discordant primary trials or cohorts and pinpoint why prior guidelines or reviews leave the specific question unresolved.]

[INSERT PARAGRAPH 4 — Review rationale and T/1 aim & hypothesis: state the clinical hope in concrete numbers and conclude with `"In our systematic review and meta-analysis, we aimed to..."` and `"We hypothesized that..."`.]

---

# Methods

*(Target length: ~750 words. Draft first or alongside protocol finalization. Note: During `vA`–`vC` ZeroGPT 0% checks, the 8 PRISMA subheadings below may be temporarily wrapped in `<!-- ... -->` comments to keep continuous prose; all 8 MUST be active headings from `vD` through `vG`.)*

This work was carried out as part of the Systems Education Program at Semmelweis University and conducted within the Translational Medicine (TM) Cycle Framework by the Academia Europaea. We report our systematic review and meta-analysis based on the recommendation of the PRISMA 2020 guideline (Page et al., 2021; see Supplementary Table 1), while we followed the Cochrane Handbook for Systematic Reviews of Interventions (Version 6.5; Higgins et al., 2024). The study protocol was prospectively registered on PROSPERO (registration number: `[INSERT CRD4202XXXXXXXX]`). [INSERT ADHERENCE STATEMENT OR PROTOCOL DEVIATION DISCLOSURE: specify whether any deviation followed a formal CTM board decision or was a minor operational adjustment with explicit rationale.]

<!-- Hybrid ZeroGPT note: keep these 8 ### subheadings active from stage vD onward -->
### Eligibility criteria
[INSERT PICO/PEO/CoCoPop/PIRD eligibility criteria: exact population definition, intervention/exposure parameters, comparator definitions, eligible study designs, minimum sample size, and explicit exclusion criteria.]

### Information sources
[INSERT SYSTEMATIC SEARCH EXECUTION DETAILS: exact search date (`YYYY-MM-DD`), core electronic databases searched (MEDLINE via PubMed, Embase, Cochrane CENTRAL, plus ClinicalTrials.gov if applicable), and backward/forward citation chasing using CitationChaser.]

### Search strategy
[INSERT THREE-DOMAIN SEARCH LOGIC: state conceptual domains, absence of Boolean `NOT` operators, language/date restriction rules, and cross-reference the full database-specific search strings in the Supplementary Material.]

### Selection process
[INSERT SCREENING WORKFLOW: deduplication method (e.g., Bramer method in EndNote), independent duplicate title/abstract and full-text screening in Rayyan by two reviewers (`[INITIALS 1]` and `[INITIALS 2]`), Cohen's kappa ($\kappa$) inter-rater agreement reporting, and adjudication by a third senior investigator (`[INITIALS 3]`).]

### Data collection process
[INSERT DATA EXTRACTION WORKFLOW: independent duplicate extraction directly from full-text articles and tables into the standardized CTM BoostR extraction workbook (`Data_extraction_template_v9`), handling of overlapping cohorts, and discrepancy resolution.]

### Data items
[INSERT EXTRACTED VARIABLES AND OUTCOME DEFINITIONS: baseline study/patient characteristics, pre-specified confounders, exact primary efficacy and primary safety outcome definitions with timepoints, and secondary outcomes.]

### Study risk of bias assessment
[INSERT ROB & CERTAINTY METHODS: independent dual appraisal using the design-appropriate tool (RoB 2 for RCTs, ROBINS-I for non-randomized interventional studies, QUIPS for prognostic studies, QUADAS-2 for diagnostic accuracy, or JBI for prevalence), visualization with `robvis`, and certainty of evidence assessment using GRADE (`GRADEpro GDT` or `CINeMA`).]

### Synthesis methods
[INSERT MODERN GP3/CTM BIOSTATISTICAL BLUEPRINT — verify exact parameters with your project biostatistician; legacy software boilerplate is preserved only in `data/wiki/resources/`]: Statistical analyses were performed in R (version `[INSERT 4.3+]` ; R Core Team) using the `meta`, `metafor`, `dmetar`, and `clubSandwich` packages. Random-effects meta-analyses were conducted using `[INSERT ESTIMATOR: restricted maximum likelihood (REML) or Paule–Mandel]` estimation for $\tau^2$ with Hartung–Knapp–Sidik–Jonkman (HKSJ) small-sample confidence interval adjustment. Dichotomous outcomes were pooled as `[INSERT Risk Ratios (RR) / Odds Ratios (OR) / Hazard Ratios (HR)]` with 95% confidence intervals (CIs), keeping unadjusted and multivariable-adjusted estimates in separate models, while continuous outcomes were pooled as mean differences (MD) or standardized mean differences (SMD) after converting medians and interquartile ranges to means and standard deviations via the method of Wan et al. (2014). When primary cohorts contributed multiple correlated thresholds or repeated timepoints, multilevel random-effects modeling with Robust Variance Estimation (RVE) was applied to prevent unit-of-analysis inflation. Statistical heterogeneity was evaluated using Cochran's $Q$ test ($p < 0.10$), the $I^2$ statistic, $\tau^2$, and 95% prediction intervals. Subgroup analyses, meta-regression (restricted to covariates reported in $\ge 70\%$ of studies and comparisons with $\ge 10$ studies), sensitivity analyses (including leave-one-out and risk-of-bias restriction), and publication bias assessment (contour-enhanced funnel plots and Egger's or Peters' regression test when $k \ge 10$) were performed as planned. Unless otherwise stated for heterogeneity, a two-sided $p < 0.05$ indicated statistical significance.

---

# Results

*(Target length: ~750 words. Keep prose strictly aligned with verified forest plots, tables, and BoostR outputs; do not repeat Methods text.)*

### Search and selection
Altogether `[INSERT TOTAL RECORDS]` records were identified across the queried databases. After removing `[INSERT DUPLICATES]` duplicates, `[INSERT SCREENED]` titles and abstracts were screened ($\kappa = $ `[INSERT KAPPA]`), and `[INSERT FULL_TEXTS]` full-text articles were assessed for eligibility, yielding `[INSERT INCLUDED_N]` studies included in the systematic review and `[INSERT POOLED_N]` in the quantitative meta-analysis (Figure 1).

### Basic characteristics of included studies
Baseline characteristics of the enrolled cohorts/trials are detailed in Table 1, and excluded full-text studies with reasons are listed in Supplementary Table 2. [INSERT SUMMARY OF GEOGRAPHIC SETTING, SAMPLE SIZES, AGE/BASELINE DISTRIBUTIONS, AND FOLLOW-UP WINDOWS.]

### [INSERT PRIMARY OUTCOME 1 — EFFICACY]
[INSERT POOLED EFFECT ESTIMATE, 95% CI, P-VALUE, I², TAU², PREDICTION INTERVAL, STUDY COUNT k, TOTAL PARTICIPANTS N, AND FIGURE/SUBGROUP CITATIONS.]

### [INSERT PRIMARY OUTCOME 2 — SAFETY]
[INSERT POOLED EFFECT ESTIMATE, 95% CI, P-VALUE, I², TAU², PREDICTION INTERVAL, STUDY COUNT k, TOTAL PARTICIPANTS N, AND FIGURE/SUBGROUP CITATIONS.]

### [INSERT SECONDARY OUTCOME(S)]
[INSERT QUANTITATIVE POOLED RESULTS (>=3 STUDIES) OR NARRATIVE SYNTHESIS (<3 STUDIES) AND SUBGROUP/META-REGRESSION FINDINGS.]

### Risk of bias assessment
Domain-level risk of bias judgements for each included study are presented in `[INSERT TABLE/SUPPLEMENTARY FIGURE REF]` (summary traffic-light plots in Supplementary Figure `[INSERT X]`). [INSERT PROPORTION OF LOW, MODERATE/SOME CONCERNS, AND HIGH/SERIOUS RISK STUDIES AND DOMINANT BIAS DRIVERS.]

### Publication bias, heterogeneity, and sensitivity analyses
[INSERT LEAVE-ONE-OUT STABILITY, ROB-RESTRICTED SENSITIVITY ESTIMATES, GRADE CERTAINTY SUMMARY (Supplementary Table X), AND FUNNEL PLOT / EGGER'S OR PETERS' TEST RESULTS WHEN k >= 10.]

---

# Discussion

*(Target length: ~1100–1200 words. Explain mechanisms via `Sensor-Pathway-Effector` causality, confront heterogeneity and discordant results transparently, and avoid repeating Introduction or Results verbatim.)*

[INSERT PARAGRAPH 1 — Concise synthesis of principal findings: state directly what the meta-analysis established across primary efficacy and safety endpoints without repeating raw table lists.]

[INSERT PARAGRAPH 2–3 — Mechanistic and clinical contextualization: connect pooled findings to physiological pathways and reconcile agreements or discrepancies with prior literature and international clinical guidelines.]

[INSERT PARAGRAPH 4 — Exploration of heterogeneity and secondary moderators: discuss population baseline severity, exposure timing/dosing thresholds, and multivariable adjustment patterns.]

### Strengths and limitations
With regard to strengths, our systematic review followed a prospectively registered PROSPERO protocol, adhered to PRISMA 2020 and Cochrane v6.5 standards, separated unadjusted and adjusted effect estimates, and applied `[INSERT ROB TOOL]` and GRADE certainty appraisal. [INSERT SPECIFIC METHODOLOGICAL STRENGTHS SUCH AS MULTILEVEL RVE OR SENSITIVITY VERIFICATION.]

Several limitations warrant consideration when interpreting our pooled estimates. [INSERT CONCRETE LIMITATIONS: study design mix, sample size/imprecision, heterogeneity in exposure definitions or follow-up durations, unmeasured confounding, and moderate/high risk of bias domains.]

### Implications for practice and research
Translating validated scientific findings into routine clinical practice directly advances patient care (Hegyi et al., 2021; PMID: 34312557). Based on our pooled findings, [INSERT CONCRETE CLINICAL / BED-TO-BENCH-TO-BED PRACTICE RECOMMENDATION CALIBRATED STRICTLY TO EFFECT SIZES AND CERTAINTY LEVEL].

Future prospective cohorts and adequately powered randomized trials should standardize `[INSERT STANDARDIZED OUTCOME DEFINITION, EXPOSURE WINDOW, OR REGISTRY TARGET]` with sufficient longitudinal follow-up to resolve remaining uncertainty in `[INSERT SUBGROUP OR MECHANISTIC GAP]`.

---

# Conclusion

[INSERT 2–4 CONCISE SENTENCES: direct answer to the PICO research question grounded strictly in the observed pooled estimates, certainty of evidence, and boundary conditions.]

---

# Figure Legends

*(Budget: keep main Figures + main Tables combined `<= 5–7` items; place additional plots and checklists in Supplementary Material. Inspect all exported figures to confirm Greek symbols such as $\tau^2$ and $\kappa$ render cleanly without `?` corruption.)*

- **Figure 1.** PRISMA 2020 flowchart representing the study selection process.
- **Figure 2.** Forest plot representing the pooled effect of `[INSERT INTERVENTION/EXPOSURE]` on `[INSERT PRIMARY OUTCOME]` compared with `[INSERT COMPARATOR]`.

---

# Tables

### Table 1. Basic characteristics of included studies

| Author (year) | Study design & site | Analyzed patients (female %) | Age ‡ | Intervention / Exposure (`n`, %) | Comparator (`n`, %) | Follow-up period ‡ | Primary outcome (`n`, %) | Key confounders adjusted |
|---|---|---|---|---|---|---|---|---|
| `[INSERT Author et al. YYYY]` | `[INSERT Design / Country]` | `[INSERT N (F%)]` | `[INSERT Mean ± SD / Median (range)]` | `[INSERT n (%)]` | `[INSERT n (%)]` | `[INSERT Duration]` | `[INSERT n (%)]` | `[INSERT Covariates / Unadjusted]` |
| `[INSERT Author et al. YYYY]` | `[INSERT Design / Country]` | `[INSERT N (F%)]` | `[INSERT Mean ± SD / Median (range)]` | `[INSERT n (%)]` | `[INSERT n (%)]` | `[INSERT Duration]` | `[INSERT n (%)]` | `[INSERT Covariates / Unadjusted]` |

‡ Parameters represented as mean ± standard deviation, or median with range (minimum–maximum) / interquartile range.  
† Study included only in qualitative systematic review.  
Abbreviations: `[INSERT ABBREVIATIONS IN ALPHABETICAL ORDER, e.g., CI: confidence interval; HR: hazard ratio; ND: not defined; OR: odds ratio; RCT: randomized controlled trial; RR: risk ratio; SD: standard deviation.]`

---

# References

- Hegyi P, Erőss B, Izbéki F, Párniczky A, Szentesi A. Accelerating the translational medicine cycle: the Academia Europaea pilot. *Nat Med*. 2021;27(8):1317-1319. doi:10.1038/s41591-021-01458-8 (PMID: 34312557)
- Higgins JPT, Thomas J, Chandler J, Cumpston M, Li T, Page MJ, Welch VA (editors). *Cochrane Handbook for Systematic Reviews of Interventions* version 6.5 (updated August 2024). Cochrane, 2024.
- Page MJ, McKenzie JE, Bossuyt PM, Boutron I, Hoffmann TC, Mulrow CD, et al. The PRISMA 2020 statement: an updated guideline for reporting systematic reviews. *BMJ*. 2021;372:n71. doi:10.1136/bmj.n71
- Wan X, Wang W, Liu J, Tong T. Estimating the sample mean and standard deviation from the sample size, median, range and/or interquartile range. *BMC Med Res Methodol*. 2014;14:135. doi:10.1186/1471-2288-14-135
- `[INSERT ADDITIONAL STUDY AND BACKGROUND REFERENCES]`

---

<!--
┌────────────────────────────────────────────────────────────────────────────────────────┐
│ CTM MANUSCRIPT STAGING & PRE-SUBMISSION SIGN-OFF GATE (vA -> vG)                       │
├────────────────────────────────────────────────────────────────────────────────────────┤
│ [ ] vA-1,2,3: All data/methods/results complete (body <= 5,000 words)                  │
│ [ ] vB-1,2,3: Condensed sentence-by-sentence (target <= 3,000; ceiling < 3,500 words)  │
│ [ ] vC-1,2:   Zero section duplication across Intro/Methods/Results/Discussion         │
│ [ ] vD:       All 8 PRISMA Methods subheadings active; Supervisor & SMS approved       │
│ [ ] vE:       Co-author comments resolved (1-week internal review) -> Language & Plag. │
│ [ ] vF:       Cover letter dispatched to 4-5 target journals for scope check           │
│ [ ] vG:       Formatted to accepted target journal + PRISMA 2020 checklist submitted   │
└────────────────────────────────────────────────────────────────────────────────────────┘
-->
