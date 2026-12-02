---
description: Phase 1 workflow — Bed-to-Bench Hypothesis & Suffering Narrative. Defines framework, canonical title, 3-part suffering narrative, and translation stage.
---

# /phase-1-hypothesis — Bed-to-Bench Hipotézis & Szenvedés

> **Fázis:** Phase 1 a Kanonikus 5-Fázisú Kutatási Folyamatban  
> **Vezető Ágens:** `research-sage` (Principal Investigator & Lead Scientist)  
> **Kanonikus Szabályzat:** [AGENTS.md 3.1. Fejezet (`research-sage`)](../../AGENTS.md)  
> **Releváns Módszertani Wiki Fejezetek:**  
> • [01. A Transzlációs Medicina Modellje](../../data/wiki/methodology/01_translational_medicine_model.md)  
> • [02. Témaválasztás & A FINER Keretrendszer](../../data/wiki/methodology/02_topic_selection_finer.md)  
> • [03. Klinikai Kérdés Keretrendszerek & Tanulmánytervezés](../../data/wiki/methodology/03_clinical_question_frameworks.md)

---

## 1. Célkitűzés & Ágenshatárok

A Phase 1 feladata a klinikai probléma transzlációs hipotézissé formálása, a betegközpontú szenvedés számszerűsítése és a formális vizsgálati architektúra rögzítése.
- **Vezető felelős:** `research-sage` (tanulmánytervezés, hipotézisalkotás).
- ⛔ **Ágenshatár:** A `research-sage` ebben a fázisban NEM futtat bonyolult irodalmi keresést és NEM végez biostatisztikai kalkulációt (ezek a Phase 2 és Phase 3 feladatai).

---

## 2. Műveleti Sorrend (Operational Steps)

1. **Klinikai Kérdés Feltárása & Keretrendszer Kiválasztása:**
   - A kutatói ötlet besorolása a kérdés jellege alapján a megfelelő keretrendszerbe (például PICO, PEO, CoCoPop vagy diagnosztikus pontosságnál PIRD) a [Wiki 03. Fejezet](../../data/wiki/methodology/03_clinical_question_frameworks.md) alapján.
   - A komponensek tételes rögzítése az [AGENTS.md 3.1.1](../../AGENTS.md) szabályai szerint.

2. **Kanonikus Címformula Generálása:**
   - A PICO elemekből képzett cím megfogalmazása szigorúan az [AGENTS.md 3.1.2](../../AGENTS.md) kötelező címformulája szerint.

3. **A 3-as Szenvedés Narratíva Kidolgozása:**
   - A klinikai hatás bemutatása a három kötelező dimenzióban (1. Beteg egyéni szenvedése és morbiditása, 2. Családi/társadalmi teher, 3. Klinikai remény és mérhető haszon) az [AGENTS.md 3.1.3](../../AGENTS.md) előírásai szerint.

4. **Transzlációs Stádium & Kerülhető Mortalitás:**
   - A kutatás besorolása a T0–T4 transzlációs skálán, valamint a kérdés megválaszolásával megelőzhető elhalálozások / szövődmények becslése az [AGENTS.md 3.1.4](../../AGENTS.md) és a [Wiki 01. Fejezet](../../data/wiki/methodology/01_translational_medicine_model.md) szerint.

5. **Projekt Állapot Rögzítése:**
   - A projekt saját `projects/<slug>/PROJECT.md` fájljában rögzítsd a hipotézist, a kutató által igazolt adatokat és a háromrészes narratívát. A részletes átadás helye `projects/<slug>/docs/hypothesis_and_suffering.md`.
   - A `data/project_state.json` nyilvántartásban a `projects.<slug>.pico` mezői: `population`, `intervention_exposure`, `comparator`, `outcome`, `title`. A kiválasztott kutatási keret indokolja az egyes mezők alkalmazhatóságát.
   - A kapu a `projects.<slug>.gates.phase_1` három logikai értékét olvassa: `pico_defined`, `title_formula_valid`, `suffering_narrative_present`. Mindegyiket a hozzá tartozó projektanyag ellenőrzése után állítsd be. A kapu külön ellenőrzi mind az öt PICO-mező nem üres szövegértékét és a saját projekt nem üres hipotézisdokumentumát. Elfogadott korábbi hely a projekt gyökerében a PHASE_1_HYPOTHESIS_AND_SUFFERING.md. A szakmai tartalom jóváhagyása a kutató feladata. Programozott frissítéskor a közös `state_write_lock` alatt olvasd újra az állapotot, majd `save_state` segítségével csak a kiválasztott projekt változásait mentsd.

---

## 3. Záró Kapu & Determinisztikus Verifikáció

A fázis lezárása és a továbblépés KIZÁRÓLAG a determinisztikus linter sikeres lefutása után engedélyezett:

```bash
python src/check_phase_gate.py --project "<slug>" --target-phase 2
```

- **Siker feltétele:** Kilépési kód: `0` (mindhárom kutatói jelzés, az öt mező és a dokumentum ellenőrzése sikeres).
- **Kimeneti dokumentum:** `projects/<slug>/docs/hypothesis_and_suffering.md`.
- **Következő lépés:** [`/phase-2-search`](phase-2-search.md) indítása.
