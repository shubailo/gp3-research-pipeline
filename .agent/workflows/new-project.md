---
description: Új GP3 kutatási projekt indítása ötlépéses kérdéssorral, projektnyilvántartással és fázisátadással.
---

# /new-project — kutatási projekt indítása

$ARGUMENTS

A kérdéssor előtt ellenőrizd a `data/project_state.json` fájl `projects` bejegyzéseit és a `projects/` könyvtárat. Az azonosító egyetlen projektmappanév legyen. Meglévő projekt folytatásához használd a `/research <slug>` munkafolyamatot. Ha a nyilvántartás hiányzik, sérült, vagy a bejegyzés és a könyvtár eltér, jelezd a konkrét eltérést. A parancsok munkakönyvtára a tároló gyökere.

A fájlok létrehozása előtt vedd végig az öt lépést. A kutató által már megadott választ használd fel. Számszerű állításhoz rögzíts forrást, hiányzó válasznál a nyitott kérdést.

## 🧙 The 5-Step Wizard

Execute ALL steps sequentially. Do NOT skip or merge steps.

### STEP 1: The Clinical Problem & Research Question

Ask the researcher (or use `$ARGUMENTS` if provided):

```
"What is the single clinical problem you want to solve?
Be as specific as possible — patient population, the gap in knowledge, and why it matters now."
```

From the answer, extract:
- Target **population** (age group, condition, clinical setting)
- **Knowledge gap** (what is unknown or contested)
- **Clinical urgency** (why this matters for patient outcomes)

Apply `mentor-hegyi` SAP Rule:
> *"Formulate this into ONE Single Attackable Problem sentence. If you cannot do it in one sentence, the question is too broad."*

### STEP 2: Study Design & PICO Classification

Classify the study type:
- **Systematic Review / Meta-analysis** → PICO / PEO / CoCoPop / PIRD
- **Clinical Trial** → PICO
- **Observational / Prognostic** → PEO
- **Basic Science** → Mechanistic hypothesis + Sensor-Pathway-Effector triad

Ask:
```
"What study design fits this question?
- Do you have enough primary studies for a meta-analysis? (~3+ with identical outcomes)
- Or is this a new clinical or basic science study?"
```

Generate the PICO table and derive the **mandatory PICO Title Formula:**
> *"Investigating the effect of [Exposure/Intervention] on [Outcome] in [Population]"*

### STEP 3: Suffering Narrative (Mandatory — Mentor Hegyi Rule)

Ask the researcher to answer all 3:
```
1. Patient Suffering: What specific morbidities occur? (cognitive, motor, sensory, organ failure)
   — Give numbers: "X% develop Y condition"
2. Family Burden: How does the family suffer? (emotional, financial, caregiving)
3. Clinical Hope: If this question is answered, what changes? How many patients benefit?
```

Do NOT proceed to Step 4 without all 3 answers.

### STEP 4: Biological Mechanism (Garami Pre-Check)

Apply the Sensor-Pathway-Effector Triad:
```
"Before we proceed, let's confirm biological plausibility:
1. What is the molecular sensor/receptor activated? (e.g., TRPV1, TLR4, GLP-1R)
2. What is the transmission pathway? (neural, hormonal, cellular cascade)
3. What is the effector organ/response? (thermogenesis, cytokine release, glucose uptake)"
```

If the researcher cannot answer all 3: flag as **MECHANISTIC GAP** and suggest consulting a physiology reference before proceeding.

### STEP 5: Resources & Constraints

Ask:
```
1. Which databases do you have access to? (PubMed, EMBASE, Cochrane, local hospital registry)
2. What is the target journal or submission deadline?
3. Do you have a co-reviewer available? (2-reviewer screening is mandatory for PRISMA)
4. IRB/Ethics committee approval needed? (if prospective data collection)
```

---

## Projekt létrehozása és átadása

1. A szisztematikus áttekintés vagy metaanalízis projektkönyvtárát és v2 állapotbejegyzését a projekt parancsa készíti. Helyettesítsd a `<slug>` jelölést a kiválasztott azonosítóval.

   ```bash
   python src/run_pipeline.py new "<slug>"
   ```

   Sikerkor ellenőrizd a `projects/<slug>/PROJECT.md` fájlt és a `data/project_state.json` fájl `projects.<slug>` bejegyzését. Félbemaradt vagy ismételt indításkor hasonlítsd össze a két helyet, és őrizd meg a korábbi projektanyagokat.
2. A projekt saját `PROJECT.md` fájljába írd a válaszokat, az igazolt PICO-t, a forrásokat és a nyitott kérdéseket. A tervvázlat helye `docs/PLAN-<slug>.md`. Az első mentori észrevételeket előzetes visszajelzésként rögzítsd. A zárolt bírálat a 4. fázisban készül.
3. Regisztrációra szánt áttekintésnél a kezdeti sablon helye `projects/<slug>/protocol/PROSPERO_DRAFT.md`. Valódi PICO kitöltése után a fordító a projekt metaadataiból készít tervezetet az érintetlen kezdősablon helyére. Kézzel szerkesztett tervezetnél az új változathoz adj külön kimenetet a `--output` kapcsolóval, és vesd össze a fájlokat. A regisztrációs választ és a dátumokat a kutató igazolja.

   ```bash
   python src/run_pipeline.py compile-prospero "<slug>"
   python src/run_pipeline.py validate-prospero "<slug>"
   ```

   A validátor a kitöltendő mezőket jelzi. A tervezet létrejötte, a helyi ellenőrzés és a tényleges benyújtás három külön állapot. Primer klinikai vagy alapkutatási tervnél a kérdéssor eredménye a vizsgálati tervbe kerül. A fenti v2 kapusor és a PROSPERO-tervezet szisztematikus áttekintésekhez tartozik.
4. A lezáráskor add meg a projektazonosítót, a ténylegesen létrejött fájlokat és a nyitott kérdéseket. Az első kutatási fázishoz hívd a [fázisválasztót](research.md) a projektazonosítóval.

```text
/new-project szisztematikus áttekintés egy klinikai kérdésről
/research <slug>
```
