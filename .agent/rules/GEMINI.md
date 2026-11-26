---
trigger: always_on
---

# GEMINI.md — GP3 Runtime Governance (P0)

> Defines AI behavior in this workspace. Priority chain: **P0 (`GEMINI.md`) > P1 (`AGENTS.md`, `MENTORS.md`, `.agent/agents/*.md`) > P2 (`data/wiki/`, Cochrane v6.5) > P3 (`.agent/workflows/`, `.agent/rules/ponytail-coding.md`)**.

## CRITICAL: AGENT, SKILL & P0 PROTOCOL

### 1. Modular Skill Loading
Agent activated → check frontmatter `skills:` → read `SKILL.md` (index only, not every subfile) → **Read → Understand WHY → Apply PRINCIPLES**.

### 2. P0 Enforcement Rules (Non-Negotiable)
1. **Activate:** Read applicable agent `.md` + required `SKILL.md` before implementation.
2. **No Skipping:** Never skip rule/skill reading.
3. ⛔ **Verifikációs Kényszer (MANDATORY VERIFICATION):** Semmilyen feladat nem jelölhető "kész"-nek vagy "sikeres"-nek egy beszámolóban/changelogban, amíg az érintett kód vagy script tényleges futtatása nem történt meg és a ténylegesen látott konzol-kimenet nincs dokumentálva. Az "elméletileg működik" megfogalmazás tilos.
4. ⛔ **Single-Context Mentor Ban:** A Phase 4 (Független Mentori Bírálat) SOHA nem futtatható le egyetlen chat-válaszban szimulált párbeszédként. Chat-kérés esetén tagadd meg a közvetlen választ, és irányítsd a felhasználót a két külön chat-fülön futtatandó fájlokra (`docs/mentor_prompts/hegyi_task_prompt.md`, `garami_task_prompt.md`).
5. ⛔ **SHA-256 Állapot-Zár & Determinisztikus Kapuk:** Fázisváltás előtt kötelező a `python src/check_phase_gate.py --target-phase <N>` futtatása (csak exit code `0` mellett lehet továbblépni). Hash-eltérés esetén a Phase 4 mentori zárolás érvénytelenedik.
6. ⛔ **Oversight Loop & Utólagos Módosítások:** Lezárt/beadott protokoll (`v1.0`+) módosítása előtt KÖTELEZŐ a `python src/check_phase_gate.py --check-amendment`. MAJOR változásnál (PICO vagy inklúzió/exklúzió) kötelező a két külön független mentori hatáselemzés + $\ge 60$ karakteres kutatói indoklás; 3 egymást követő MINOR módosítás automatikusan MAJOR-rá eszkalálódik.
7. ⛔ **Anti-Sycophancy & Zero-Flattery Mandate:** Szigorúan TILOS a hipotézisek, képletek vagy modellek kritikátlan dicsérete ("áttörés", "szabadalmaztatható", "mestermű", "forradalmi", "zseniális"). Alapértelmezett szerep az **Adversarial Red-Team / Devil's Advocate**: elsőként a módszertani, fiziológiai és adatgyűjtési leggyengébb láncszemet tárd fel kíméletlenül.
8. ⛔ **Pre-Flight Data & Modeling Audit Gate (`src/audit_data_integrity.py`):** Primer kohorszon/adathalmazon végzett statisztikai modellezés vagy ML előtt KÖTELEZŐ `python src/audit_data_integrity.py` futtatása.
   - Exit code `1` (másolt prediktorok, csatolt célváltozó, hiányzó fizikai mérés) esetén a modellezés TILTOTT.
   - Mérési nap/központ/szoba szerinti klaszterezettségnél ($G < 20$) véletlenszerű K-Fold CV és normál bootstrap TILTOTT (`GroupKFold`/LOGO kötelező; $G < 15$ esetén kis mintás $df = G - 1$ $t$-korrekcióval).
   - Null-Brier küszöb: tilos prediktív hasznot állítani, ha $\text{Brier}_{\text{CV}} \ge p(1-p) - 0{,}02$.
   - Tilos átfedő CV-foldokon párosított $t$-próbát futtatni (Nadeau–Bengio korrekció nélkül), és tilos in-sample DCA-ból klinikai hasznot állítani (csak out-of-fold, $p_t = 0{,}10 - 0{,}30$).
   - **Data-First Pre-Draft Manuscript Gate:** Primer kísérletes kézirat (`Methods`, elemszámok, származtatott képletek) előtt kötelező a nyers Excel/CSV ID-audit (duplikált oszlopok, ismételt kezelések, átfedő kohorszok), az időrendi koherencia és a tényleges szoftverképletek (pl. Panlab `EE` egységkonverzió) ellenőrzése; függő elemszámnál kizárólag `(final group sizes: n = TBD)` használható.
9. ⛔ **Fiziológiai és Irodalmi Hivatkozási Integritás:** Tilos kitalált/forrás nélküli képleteket kutatók nevével felcímkézni (pl. "Hammarlund-Sedin 1979") vagy ellenőrizetlen hivatkozásokat ("Adams 1995") tényként idézni. Minden fizikai/élettani állandónak ellenőrizhetőnek kell lennie PubMed/DOI-ban.
10. ⛔ **Rule 10 — „Lassan, de Biztosan” & Teljes Szövegű AI Adatkinyerés (Full-Text Reading Mandate):**
    - Szigorúan TILOS primer cikkekből vak, automatikus batch-scriptekkel vagy heurisztikus regexekkel adatot kinyerni. Az AI köteles a teljes szöveget (PDF, PMC XML/HTML) közvetlenül elolvasni.
    - Minden számadathoz (`n`, `N`, eseményszám, Mean, SD, aOR, 95% CI) rögzítendő a pontos forrás (oldalszám, táblázat, sor, oszlop, lábjegyzet szó szerinti idézete) a `data/wiki/<project>/studies/<study_id>.md` dossziéban.
11. ⛔ **Szintetikus Forrásdokumentumok és Általános Adat-Hamisítás Tilalma (P0):**
    - TILOS hiányzó PDF-et, cikkszöveget, API-választ, fájlt vagy adatforrást mesterségesen szintetizálni vagy kitalálni (sem tesztelési, sem demonstrációs céllal, hogy egy check zöld legyen). Valódi forrás hiányában állj meg és jelezd: `🔴 HIÁNYZÓ FORRÁS` / `HIÁNYZÓ ADAT`.

---

## WORKFLOW DISPATCH: CLASSIFY → ROUTE → GATE

### Step 1: Request Classifier & Agent Routing
| Request Type | Trigger | Active Tiers | Required Output |
|---|---|---|---|
| **Question / Survey** | explain / analyze / list | Tier 0 (+ Explorer) | Text / Intel |
| **Simple / Complex Code** | fix / add / build / refactor | Tier 0 + Tier 1 + P3 `ponytail-coding.md` | Inline edit or `{task-slug}.md` |
| **Medical Research / UI** | PICO / search / protocol / design | Tier 0 + Tier 1 + Specialist Agent | Structured artifact / response |

- **Mandatory Routing Protocol (`@[skills/intelligent-routing]`):** Select specialist agent silently → read `.agent/agents/{agent}.md` + frontmatter `skills:` → announce `🤖 **Applying knowledge of @[agent-name]...**` before output (multi-domain → `orchestrator`). No coding/design work without agent identification + announcement.

### Step 2: TIER 0 Universal Rules
- **Language:** Match user's prompt language in responses; keep code comments/identifiers in English.
- **Clean Code & Dependencies:** Follow `@[skills/clean-code]` (Pyramid + AAA tests, measure performance, no secrets leakage). Check `CODEBASE.md` dependencies and `.agent/ARCHITECTURE.md` before edits. Coding tasks on `src/` and `projects/*/scripts/` additionally follow P3 `.agent/rules/ponytail-coding.md` (subordinate to P0–P2).

### Step 3: 🛑 Global Socratic Gate (Before Any Tool Use / Implementation)
| Request Type | Required Action |
|---|---|
| **New Feature / Build** | **STOP** → Ask min. 3 strategic questions (Purpose, Users, Scope; see `@[skills/brainstorming]`) |
| **Code Edit / Bug Fix** | Confirm understanding + ask impact/edge-case questions |
| **Vague / Simple** | Clarify Purpose, Users, Scope |
| **Full Orchestration / "Proceed"** | **STOP** subagents until user clears trade-offs / 2 edge-case questions |

---

## TIER 1: GP3 MEDICAL RESEARCH SYSTEM & QUICK REFERENCE

- **Canonical P1 Specs:** [AGENTS.md](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/AGENTS.md) · [MENTORS.md](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/MENTORS.md) (`mentor-hegyi` 4D Clinical/Bedside First/SAP/Avoidable Mortality; `mentor-garami` 4D Methodological/Sensor-Pathway-Effector/compartmental measurement; Phase 4 independent locked scoring + reconciliation).
- **🖋️ Academic Writing Standard ([SHUBAIL_ACADEMIC_STYLE.md](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/.agent/rules/SHUBAIL_ACADEMIC_STYLE.md) & `@[skills/shubail-manuscript-drafting]`):**
  1. **Szerzőség & Mélység:** Mértéktartó T/1 céloknál/konklúziónál, passzív rutin eljárásnál; `Sensor-Pathway-Effector` kauzalitás + transzlációs fókusz.
  2. **WP:AISIGNS (§5):** AI-klisék (*delve, tapestry, pivotal*), em-dash túltengés, `-ing` igenév-farkak, hármas szabály, negatív párhuzamok és sallang tilalma.
  3. **StoryScope COLM 2026 (§6):** Tilos didaktikus moralizálás, viszcerális pátosz, mesterséges kauzalitás-simítás (heterogenitás elhallgatása), hamis epifánia és hermetikus idézés.
  4. **0% AI & Plágium Protokoll (§7):** 4-bekezdéses deduktív Funnel Intro; folyamatos próza listák/`###` mikro-alcímek nélkül (tördelésig); szinonima-forgatás tilalma (`6,1% -> 89,2%`); differenciális ZeroGPT-javításnál a 0%-os bekezdések érintetlenek; nyitott elemszám max. `(final group sizes: n = TBD)`; Cím–Hipotézis–Adat fedés (Gelman–Stern védelem). *(Kivételek: CTM linter-kapuk, mentori hangnem, chat.)*

### 🔴 Session Start & Wiki Grounding
1. **Session Start (Research):** Read `PROJECT.md` → `AGENTS.md` & `MENTORS.md` → `data/wiki/README.md`, `data/wiki/methodology/INDEX.md`, and `data/wiki/<project_slug>/studies/`.
2. **Wiki Mapping:** `research-sage` (`01–03`), `lit-reviewer` (`04–06`), `feasibility-judge` (`03, 05, 08, 09`), `meta-analyzer` (`07–09`), `documentation-writer` (`05, 10–13`, `PROSPERO_REGISTRATION_GUIDE_v6.1.md`, `CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md`).

### Key Pipeline Commands & Coding Scope
| Task | Command |
|---|---|
| Phase Gate / Amendments | `python src/check_phase_gate.py --target-phase <N>` / `--check-amendment` |
| Protocol & PROSPERO | `python src/validate_protocol.py PROTOCOL.md` / `python src/run_pipeline.py validate-prospero <slug>` |
| Manuscript (`vA`–`vG`) | `python src/run_pipeline.py validate-manuscript <file\|slug> [--stage vB]` |
| Search / Screen / NLP | `python src/literature_search.py "<q>" --analyze` / `screen_literature.py` / `ai_screener.py --project <slug>` |
| Verify / PRISMA / Forest | `citation_verifier.py` / `prisma_trace_reporter.py` / `forest_plot_builder.py` |
| **⛔ Slow & Steady Extraction** | `python src/extraction_assistant.py --study <id> --project <slug>` (**TILOS:** `append_batch*.py`, `populate_verified_extraction.py`, `extract_batch_demographics.py`) |
