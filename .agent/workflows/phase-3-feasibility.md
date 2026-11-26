---
description: Phase 3 workflow — Feasibility & Biostatistical Gates. Poolability rule enforcement, design-specific RoB, confounder matrix, missing variable audit, and optional study wiki dossiers.
---

# /phase-3-feasibility — Megvalósíthatósági & Biostatisztikai Kapuk

> **Fázis:** Phase 3 a Kanonikus 5-Fázisú Kutatási Folyamatban  
> **Vezető Ágensek:** `feasibility-judge` (Clinical Operations) & `meta-analyzer` (Biostatistics Specialist)  
> **Kanonikus Szabályzat:** [AGENTS.md 3.3 & 3.4. Fejezet](../../AGENTS.md)  
> **Releváns Módszertani Wiki Fejezetek:**  
> • [07. CTM Adatkinyerési & BoostR Útmutató (`Template v9`)](../../data/wiki/methodology/07_data_extraction_and_boostr.md)  
> • [08. Torzításkockázat (Risk of Bias) & Módszertani Buktatók](../../data/wiki/methodology/08_risk_of_bias_and_pitfalls.md)  
> • [09. Biostatisztikai Szintézis & Heterogenitás](../../data/wiki/methodology/09_statistical_synthesis_and_heterogeneity.md)

---

## 1. Célkitűzés & Ágenshatárok

A Phase 3 feladata a kinyerhető primer adatok matematikai és módszertani szintézisének biztosítása, az adathalmaz poolozhatóságának elbírálása, valamint a torzítások (ökológiai fallacy, zavaró tényezők, szelekciós bias) kivédése.
- **Vezető felelősök:** `feasibility-judge` (klinikai logisztika, hiányzó adatok, időzítés) és `meta-analyzer` (biostatisztika, RoB, BoostR, RVE).
- ⛔ **Ágenshatár:** A `meta-analyzer` nem fogalmaz meg klinikai indikációt; a `feasibility-judge` nem dönt statisztikai modellekről.

---

## 2. Műveleti Sorrend (Operational Steps)

1. **A Poolozhatósági Kapu Elbírálása (Poolability Gate):**
   - A keresésből azonosított, előzetes megvalósíthatósági mintába tartozó primer cikkek ellenőrzése az [AGENTS.md 3.4.1](../../AGENTS.md) szabályai szerint: **legalább 3 primer tanulmánynak PONTOSAN UGYANAZT az elsődleges kimenetelt** kell számszerűen közölnie. Ennek hiányában a fázis REJECTED.

2. **Dizájn-Specifikus Torzításkockázat Eszközök Kijelölése:**
   - A tanulmánytervhez illeszkedő validált eszköz (RoB 2, ROBINS-I, QUIPS, QUADAS-2, JBI) előírása az [AGENTS.md 3.4.2](../../AGENTS.md) és a [Wiki 08. Fejezet](../../data/wiki/methodology/08_risk_of_bias_and_pitfalls.md) szerint.

3. **Kötelező Confounder Mátrix Felállítása:**
   - Obszervációs adatoknál a biológiai zavaró változók rögzítése és a korrigált becslések (adjusted OR/HR) prioritása az [AGENTS.md 3.4.3](../../AGENTS.md) alapján.

4. **Hiányzó Változók Feasibility Auditja (70%-os Szabály):**
   - A tervezett kovariánsok áttekintése: ha a cikkek <70%-a közli, a változót tilos meta-regresszióba vonni (kötelező narratív szintézis) az [AGENTS.md 3.3.1](../../AGENTS.md) és a [Wiki 08. Fejezet](../../data/wiki/methodology/08_risk_of_bias_and_pitfalls.md) szerint.

5. **Ökológiai Torzítás Piros Zászló Szűrés:**
   - Egyéni betegszintű kimenetelek csoportszintű átlagokkal való magyarázatának kizárása az [AGENTS.md 3.3.2](../../AGENTS.md) szerint.

6. **Függő Adatok & Statisztikai Modellterv:**
   - Multilevel Meta-Analysis (Robust Variance Estimation — RVE) specifikálása az [AGENTS.md 3.4.4](../../AGENTS.md) és a [Wiki 09. Fejezet](../../data/wiki/methodology/09_statistical_synthesis_and_heterogeneity.md) szerint.

7. 💡 **Opcionális Lépés: Tanulmány Dossziék Generálása (`/generate-study-wiki`):**
   - Ha a projekt primer kohorszaiból strukturált Markdown dossziékat kívánsz létrehozni a `data/wiki/<project>/studies/` alá, hívd meg a [`/generate-study-wiki`](generate-study-wiki.md) parancsot.  
   *(⚠️ Ez a funkció jelenleg pilot fázisban van a neonatal_antibiotics projekten — NEM képez kötelező kaput a Phase 4-hez).*

8. **Kötelező Empirikus `poolability_matrix.json` & Projekt Állapot Rögzítése (v2 Kapu):**
   - A projekt mátrixa a `projects/<slug>/protocol/poolability_matrix.json`. A gyökér JSON-objektum `primary_outcome` mezője az előre rögzített, időablakkal azonosított végpont. A `studies` lista minden sora egy forrásból ellenőrzött közlemény. Az alábbi szerkezeti minta egy kitöltetlen sor. A `false` értékű feltételű sor kimarad a számlálásból.

   ```json
   {
     "primary_outcome": "<protokoll szerinti végpont és időablak>",
     "studies": [{
       "pmid": "<PMID>",
       "first_author": "<első szerző>",
       "year": "<négyjegyű év>",
       "exposure_definition": "<forrásbeli definíció>",
       "primary_outcome_exact": "<forrásbeli végpont és időablak>",
       "cohort_database_id": "<ellenőrzött kohorszazonosító>",
       "population_matches_pico": false,
       "abstract_verified": false,
       "meets_all_eligibility_criteria": false,
       "captured_by_search_key": false
     }]
   }
   ```

   - Kizárólag igazolt feltételt jelölj JSON `true` értékkel. Ha a forrás kifejezése eltér, a szakmailag ellenőrzött megfeleltetést a `pooling_outcome` mezőben és a jelentésben indokold. Az eltérő időablak külön végpont. A közös kohorsz egy egység; kizárt átfedést az `overlap_role` mező `excluded_overlap` értékével dokumentálj. Az absztraktból nem megállapítható alkalmasságot hagyd nyitva a teljes szöveg ellenőrzéséig.
   - A `data/project_state.json` fájlban a `projects.<slug>.gates.phase_3` tárolja a `poolability_matrix_file` projektbeli útvonalát, a `primary_outcome_name` értéket és az `identical_outcome_study_count` ellenőrzött darabszámát. A `confounder_matrix_defined` és `missing_covariates_under_30_pct` jelzőt az elkészült mátrix és kovariánsaudit alapján frissítsd. Ellenőrizd, hogy a feloldott mátrixútvonal ehhez a projekthez vezet, és a benne szereplő végpont egyezik a jelentéssel. A közös állapotot `state_write_lock` alatt olvasd és `save_state` segítségével írd. Kohorszadat, előírt adatintegritási audit vagy azonosított extrakciós munkafüzet esetén annak ellenőrzési eredményét is át kell adni.
   - A `projects/<slug>/docs/feasibility_report.md` jelentésben add át az egyező végpontot, a forrásokat, az átfedési döntéseket és a kizárt változókat.

---

## 3. Záró Kapu & Determinisztikus Verifikáció

A fázis lezárása és a mentori bírálat előkészítése KIZÁRÓLAG a determinisztikus kapu sikere után engedélyezett:

```bash
python src/check_phase_gate.py --project "<slug>" --target-phase 4 --strict-artifacts
```

- **Siker feltétele:** Kilépési kód: `0` (az 1–3. fázis előfeltételei és a projekt mátrixa megfeleltek). Két egyedi kohorsz esetén a mátrix WARN eredménye blokkolja a továbblépést.
- **Kimeneti dokumentum:** `projects/<slug>/docs/feasibility_report.md`.
- **Következő lépés:** [`/phase-4-mentors`](phase-4-mentors.md) indítása.
