---
description: Phase 4 workflow — Independent Dual Mentor Review & Reconciliation. Hegyi 4D Matrix, Garami 4D Matrix, Single-Context Ban enforcement, Socratic questions, and SHA-256 state locking.
---

# /phase-4-mentors — Független Kettős Mentori Bírálat & Rekonciliáció

> **Fázis:** Phase 4 a Kanonikus 5-Fázisú Kutatási Folyamatban  
> **Vezető Mentorok:** `mentor-hegyi` (Klinikai Transzláció) & `mentor-garami` (Élettani Méréstan)  
> **Kanonikus Szabályzat:** [MENTORS.md](../../MENTORS.md) és [AGENTS.md 5.3 & 5.4. Fejezet](../../AGENTS.md)  
> **Releváns Módszertani Wiki Fejezetek:**  
> • [01. A Transzlációs Medicina Modellje](../../data/wiki/methodology/01_translational_medicine_model.md)  
> • [11. A CTM 22-Lépéses Mester Munkafolyamat & Moodle](../../data/wiki/methodology/11_ctm_22_step_master_workflow.md)

---

## 1. ⛔ P0 Alapszabály: Egymenetes Mentori Szimuláció Tilalma (Single-Context Mentor Ban)

Szigorúan tilos a Phase 4-et egyetlen csevegési ablakban, szimulált párbeszédként lefolytatni!
A pontozás előtt használd a 3. fázist átengedő jelentést (célfázis 4). A két külön bírálati munkamenet ugyanazt a projektkivonatot és az alábbi olvasási parancs eredményét kapja. A lenyomatot a csomag összeállításakor rögzítsd.

```bash
python .agent/scripts/lock_reviewed_hypothesis.py fingerprint --project "<slug>"
```

Mindkét mentor csak a saját promptját és a közös forrásanyagot kapja:
- **Hegyi Chat Fül:** Prompt: [`docs/mentor_prompts/hegyi_task_prompt.md`](../../docs/mentor_prompts/hegyi_task_prompt.md)
- **Garami Chat Fül:** Prompt: [`docs/mentor_prompts/garami_task_prompt.md`](../../docs/mentor_prompts/garami_task_prompt.md)

---

## 2. Műveleti Sorrend (Operational Steps)

1. **1. Lépés: Független, Zárolt Pontozás (Independent Locked Scoring — Külön JSON Artefaktumok):**
   - Mindkét mentor önálló, fizikailag elkülönített chat-fülön értékeli a kutatást a [MENTORS.md 2. és 3. Fejezete](../../MENTORS.md) szerinti saját 4D mátrixában (1–10 skála doménenként):
     - **Mentor Hegyi 4D:** Klinikai Hasznosság, Megvalósíthatóság, Újszerűség, Problémamegoldó Képesség → mentés: `projects/<slug>/docs/mentor_hegyi_review.json`.
     - **Mentor Garami 4D:** Élettani Mechanizmus, Mérés Minősége, Heterogenitás-védelem, Torzítás elleni Védelem → mentés: `projects/<slug>/docs/mentor_garami_review.json`.
   - ⛔ **P0 #4 Determinisztikus Kapu:** A két JSON-nak kötelezően **eltérő `session_id`-val** és érvényes `timestamp_utc`-vel kell rendelkeznie; az `overall_score` a négy egész részpont összege. Mindkét JSON-ban a `project` a kért azonosító, a `reviewed_hypothesis_hash` a kapott csomag lenyomata. Csak az adott munkamenet valós azonosítóját és tényleges eredményét rögzítsd.

2. **2. Lépés: Explicit Rekonciliációs Kör:**
   - A mentorok kölcsönösen megismerik egymás értékelését és reflexiót fogalmaznak meg a [MENTORS.md 4. Fejezete](../../MENTORS.md) szerint.
   - ⚠️ A kezdeti pontszámok utólag NEM írhatók át; kizárólag szakmai konszenzus vagy fenntartás rögzíthető.

3. **3. Lépés: Blokkoló Szókratészi Kérdések & Poolability Visszaellenőrzés:**
   - A mentorok által feltett 2–3 nehéz klinikai/módszertani kérdésre a kutatónak érdemi, részletes választ kell adnia.
   - ⛔ **Visszaellenőrzési Kapu:** A szókratészi válaszokban vállalt szigorításokat vissza kell ellenőrizni a `projects/<slug>/protocol/poolability_matrix.json` minden tanulmányára (`"survives_phase4_socratic": true/false`). Ha `< 3` egyedi kohorsz marad talpon, a szigorítás ön-destruktív és felülvizsgálandó!

   - A kérdéseket, a kutató válaszait, a két bírálatot és a végső döntés indokát a `projects/<slug>/docs/mentor_evaluation_and_reconciliation.md` dokumentumban hivatkozd. Nyitott elutasítás vagy revízió esetén a protokollírás függőben marad. Átdolgozáskor új bírálati fájlokban őrizd meg az ismételt értékelést, a kezdeti válaszokkal és pontokkal együtt.

4. **4. Lépés: SHA-256 Állapot-Zár (Locked Hypothesis Hash):**
   - A `data/project_state.json` állományban a `projects.<slug>.gates.phase_4` mezői: `hegyi_score`, `garami_score`, `hegyi_score_locked`, `garami_score_locked`, `reconciliation_round_completed`, `socratic_questions_answered`. Az ismételt vagy egyedi nevű bírálatok útját a `hegyi_review_file` és `garami_review_file` mezőkben add meg. A jelzőket az igazolt esemény után, a közös állapotíró zárral frissítsd.
   - A jóváhagyott bírálatokra futtasd az alábbi zárást. A parancs az írózáron belül összeveti a két bírálat `reviewed_hypothesis_hash` értékét az aktuális v2 lenyomattal, ellenőrzi a jóváhagyásokat, a pontokat és az 5. célfázis előfeltételeit. Csak ezután ment. A v2 lenyomatba a cím, a PICO, a beválasztási és kizárási feltételek, a kohorszszűrő és a célküszöb is beletartozik.

   ```bash
   python .agent/scripts/lock_reviewed_hypothesis.py lock --project "<slug>"
   ```

   - Sikertelen zárásnál állj meg a kiírt okkal. Meglévő, eltérő vagy régi formátumú zárat az [utólagos módosítási eljárással](research.md) vizsgálj felül. Korábbi bírálathoz hiányzó csomaglenyomatot csak az eredeti, igazolható átvételből szabad pótolni.

---

## 3. Záró Kapu & Determinisztikus Verifikáció

A fázis lezárása és a protokoll-írás megkezdése KIZÁRÓLAG a determinisztikus kapu sikere után engedélyezett:

```bash
python src/check_phase_gate.py --project "<slug>" --target-phase 5 --strict-artifacts
```

- **Siker feltétele:** Kilépési kód: `0` (Hegyi és Garami pontok zárolva, rekonciliáció kész, szókratészi válaszok megadva, hash egyezik).
- **Kimeneti dokumentum:** `projects/<slug>/docs/mentor_evaluation_and_reconciliation.md`.
- **Következő lépés:** [`/phase-5-protocol`](phase-5-protocol.md) indítása.
