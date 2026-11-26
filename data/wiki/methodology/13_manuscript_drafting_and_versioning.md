# 13. CTM Meta-Analízis Kézirat Sablon & `vA`–`vG` Verziózási Protokoll

> **GP3 Methodology Wiki Layer** · Centre for Translational Medicine (CTM / Semmelweis Egyetem) · Cochrane Handbook v6.5 · PRISMA 2020 · `SHUBAIL_ACADEMIC_STYLE.md`  
> **Központi Index:** [Vissza a Módszertani Tartalomjegyzékhez](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/data/wiki/methodology/INDEX.md) | [Főportál](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/data/wiki/README.md)  
> **Modernizált Munkasablon:** [`CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md`](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/data/wiki/templates/CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md)  
> **Eredeti CTM Referencia (Archív):** [`CTM_META_ANALYSIS_MANUSCRIPT_GUIDE_ORIGINAL.md`](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/data/wiki/resources/CTM_META_ANALYSIS_MANUSCRIPT_GUIDE_ORIGINAL.md)

---

## 1. Vezetői Összefoglaló & CTM Cikkírási Sorrend (Modul 17)

A CTM Módszertani Kurrikulum ([11. Fejezet, Modul 17–20](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/data/wiki/methodology/11_ctm_22_step_master_workflow.md#L730-L859)) értelmében egy meta-analízis publikációs kéziratának megírása szigorú, adatvezérelt sorrendet követ, amely megakadályozza a történet utólagos torzítását és a felesleges újraírást:

```mermaid
flowchart LR
    M["1. Methods (bármikor írható)"] --> R["2. Results (a végleges BoostR/forest plotok után)"]
    R --> G["3. 6-Mondatos Group Meeting jóváhagyás"]
    G --> C["4. Conclusion"]
    C --> D["5. Discussion"]
    D --> I["6. Introduction + Abstract + Key Points"]
```

- **Kötelező szabály:** A narratív részeket (`Conclusion`, `Discussion`, `Introduction`) **tilos** megírni addig, amíg a csoportmegbeszélésen a 6-mondatos klinikai történet (6-sentence storytelling) és a biostatisztikus által véglegesített forest plotok jóváhagyásra nem kerültek.
- A kézirat minden új meta-analízisnél a [`CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md`](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/data/wiki/templates/CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md) sablon alapján indul, és a `vA`–`vG` verziózási láncon halad végig.

---

## 2. Szószám- és Vizuális Elemek Büdzséje (Kétszintű CTM Szabvány)

A GP3 rendszer összevonja a CTM Moodle kurrikulum legszigorúbb folyóirat-biztos korlátját (`<= 3000` szó) a CTM kéziratsablon és a `vB` útmutató felső plafonjával (`< 3500` szó):

| Szekció / Elem | CTM Célhossz | Zöld (Ideális) | Sárga (Figyelmeztetés) | Piros (Elutasítva) |
|---|---|---|---|---|
| **Abstract** (`PRISMA 2020 for Abstracts`) | ~250–300 szó | `200–300` szó | `< 200` vagy `301–350` szó | `> 350` szó (`vB`–`vG`) |
| **Introduction** (4 bekezdéses tölcsér) | ~350–400 szó | — | — | — |
| **Methods** | ~750 szó | — | — | — |
| **Results** | ~750 szó | — | — | — |
| **Discussion** | ~1100–1200 szó | — | — | — |
| **Teljes Főszöveg (`vA` fázis)** | Tartalmi teljesség | `<= 5000` szó | `3501–5000` szó *(emlékeztető `vB` vágásra)* | `> 5000` szó |
| **Teljes Főszöveg (`vB`–`vG` fázis)** | **Cél <= 3000** | **`<= 3000` szó** | **`3001–3500` szó** *(CTM plafon alatt, de lapváltásnál vágandó)* | **`> 3500` szó** |
| **Fő Ábrák + Fő Táblázatok** | `<= 5–7` db | `<= 5` db | `6–7` db | `> 7` db *(a többit Supplementary-be!)* |

> [!NOTE]
> **Szószám-hatókör:** A főszöveg szószáma kizárólag az `Introduction + Methods + Results + Discussion + Conclusion` szekciók folyószövegét jelenti (az Abstract, Front-Matter, Key Points, Markdown táblázatok, Figure Legends és References nélkül).

---

## 3. Kötelező CTM Kézirat-Elemek és Formai Követelmények

1. **Front-Matter & Adminisztratív Záradékok:**
   - Szerzői sorrend és affilációk, levelező szerző elérhetősége, `Full Word Count`, `Conflict of interest`, `Acknowledgement`.
   - **CRediT author contribution:** Tételes szerepfelsorolás + a kötelező felelősségi nyilatkozat (*"All authors certify that they have participated sufficiently in the work to take public responsibility for the content..."*).
   - **Funding:** Minden intézményi/OTKA/GINOP/EFOP/ÚNKP támogatás feltüntetése + kötelező záradék (*"Sponsors had no role in the design, data collection, analysis, interpretation, and manuscript preparation."*).
   - **Ethical approval & Data Availability:** Nyilatkozat arról, hogy publikált adatok másodlagos szintézise miatt külön etikai engedély nem szükséges, és az adatok a bevont cikkekből elérhetők.
   - **Key Points:** 3 tömör, klinikai és mechanisztikus lényeget rögzítő pont az Abstract után.
2. **Methods Kötelező Intézményi és Módszertani Blokkjai:**
   - **CTM Intézményi Kreditmondat:** *"This work was carried out as part of the Systems Education Program at Semmelweis University and conducted within the Translational Medicine (TM) Cycle Framework by the Academia Europaea."*
   - **PRISMA 2020 + Cochrane Handbook v6.5:** Kötelező hivatkozás a `Supplementary Table 1`-re (kitöltött PRISMA 2020 ellenőrzőlista oldalszámokkal) és a `PRISMA 2020 for Abstracts` alkalmazására.
   - **PROSPERO Azonosító (`CRD4202...`) & Protokoll-Eltérések:** Minden eltérést átláthatóan dokumentálni kell. Jelentősebb tartalmi változtatásnál (alcsoport-átsorolás, új kizárási kritérium) kötelező megjelölni a *"board decision"* jóváhagyást és szakmai indokát; kisebb technikai módosításoknál a racionálét kell leírni.
3. **Discussion Kötelező Részei:**
   - Külön `Strengths and limitations` és `Implications for practice and research` alfejezet.
   - **Kötelező CTM Transzlációs Hivatkozás:** A klinikai gyakorlati hasznosítás alátámasztására kötelező hivatkozni a transzlációs ciklust leíró közleményre: Hegyi P, Erőss B, Izbéki F, Párniczky A, Szentesi A. *Accelerating the translational medicine cycle: the Academia Europaea pilot.* *Nat Med*. 2021;27(8):1317–1319 (**PMID: 34312557**, DOI: `10.1038/s41591-021-01458-8`).
4. **Table 1 & Ábrák Minőségbiztosítása:**
   - Szabványos `Table 1. Basic characteristics of included studies` összefoglaló tábla `‡` (mean ± SD vagy median [range/IQR]) és `†` (csak szisztematikus áttekintésben szereplő vizsgálat) lábjegyzetekkel, valamint ABC-sorrendű rövidítésjegyzékkel.
   - Exportált forest plotok és ábrák kötelező szemrevételezése: a görög karakterek ($\tau^2$, $I^2$, $\chi^2$, $\kappa$) **nem** torzulhatnak `?`-jellé.

---

## 4. Biostatisztikai Modernizáció (Miért nem az archív Stata/DL szöveget használjuk?)

Az archív CTM sablon ([`CTM_META_ANALYSIS_MANUSCRIPT_GUIDE_ORIGINAL.md`](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/data/wiki/resources/CTM_META_ANALYSIS_MANUSCRIPT_GUIDE_ORIGINAL.md)) egy 2020–2021-es HCC/T2DM vizsgálat nyomán **Stata 15.1 SE + Comprehensive Meta-Analysis v3** szoftvert és **DerSimonian–Laird (DL)** becslést említ. A Cochrane Handbook v6.5, a CTM BoostR sztenderd és a [PROSPERO Sablon](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/data/wiki/templates/PROSPERO_REGISTRATION_TEMPLATE.md#L278-L285) azonban ma már szigorúbb módszertant követel meg:

| Elem | Archív Sablon (2020–2021) | Modern GP3 / CTM BoostR Szabvány (2025–2026) |
|---|---|---|
| **Szoftver** | Stata 15.1 SE, CMA v3 | **R (4.3+):** `meta`, `metafor`, `dmetar`, `clubSandwich` |
| **$\tau^2$ becslő & CI** | DerSimonian–Laird (kis $k$-nál túl szűk CI) | **REML** vagy **Paule–Mandel** + **Hartung–Knapp (HKSJ)** korrekció |
| **Függő adatok** | Naiv alcsoport / kizárás | **Multilevel Meta-Analysis + Robust Variance Estimation (RVE)** |
| **Heterogenitás** | $I^2$, $\chi^2$ ($p < 0.10$) | $I^2$, $\tau^2$, Cochran $Q$ ($p < 0.10$) + **95% Prediction Interval** |
| **Medián konverzió** | Nem részletezett | **Wan et al. (2014)** / Higgins képlet explicit feltüntetése |

Munkavégzéshez mindig a modernizált [`CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md`](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/data/wiki/templates/CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md) sablont kell használni; az archív dokumentum kizárólag intézményi eredet-referenciaként szolgál.

---

## 5. A CTM 7-Fokozatú Verziózási és Fájlkezelési Protokoll (`vA`–`vG`)

Minden meta-analízis kézirat fájlnevében kötelező jelölni az aktuális fázist (`MANUSCRIPT_<slug>_vA-1.md`, `_vB-1.docx` stb.) a teljes visszakövethetőség érdekében:

```mermaid
flowchart TD
    A["vA-1,2,3: Teljes tartalom (<= 5000 szo)"] --> B["vB-1,2,3: Tömörítés (Cél <= 3000, plafon < 3500 szo)"]
    B --> C["vC-1,2: Duplikációmentesítés szekciók között"]
    C --> D["vD: Finalizált draft (SMS + Supervisor OK) -> Internal Review"]
    D --> E["vE: Társszerzői revízió -> Nyelvi lektorálás + Plágiumellenőrzés"]
    E --> F["vF: Cover letter küldése 4–5 top folyóiratnak"]
    F --> G["vG: Célfolyóirat formázás + Beküldés"]
```

| Fázis | Fájlnév-minta | Cél & Feladat | Szószám / Stílus Kapu | Kapuőr |
|---|---|---|---|---|
| **`vA-1,2,3`** | `MANUSCRIPT_<slug>_vA-1.md` | **Tartalmi teljesség:** Minden releváns módszertani részlet, eredmény és irodalmi érv bekerül. | `<= 5000` szó *(4–5000 max.)*; `Methods` PRISMA alcímek opcionálisan kommentelhetők | Első szerző / `documentation-writer` |
| **`vB-1,2,3`** | `MANUSCRIPT_<slug>_vB-1.md` | **Tömörítés:** Mondatonkénti vizsgálattal ugyanazt a tartalmat rövidebben, világosabban átadni. | **Zöld: `<= 3000`**, Sárga: `3001–3500`, Piros: `> 3500`; `Methods` alcímek még kommentelhetők | Első szerző + Biostatisztikus |
| **`vC-1,2`** | `MANUSCRIPT_<slug>_vC-1.md` | **Deduplikáció:** Tilos ugyanazt az információt megismételni (`Intro` vs. `Discussion`, `Methods` vs. `Results`). | `<= 3000` (max `< 3500`); ZeroGPT 0% AI finomhangolás befejezése | Első szerző + Témavezető |
| **`vD`** | `MANUSCRIPT_<slug>_vD.md` | **Belső Bírálatra Kész Verzió:** Teljes ábra+legenda csomag (Supplementary-vel) csatolva; 1 hét társszerzői bírálat. | **Mind a 8 aktív PRISMA `Methods` alcím KÖTELEZŐ**; hibátlan `validate-manuscript --stage vD` | **SMS + Témavezető** |
| **`vE`** | `MANUSCRIPT_<slug>_vE.md` | **Társszerzői Revízió & Nyelvi/Plágium-Audit:** Értékes javaslatok beépítése (differenciális javítással!) -> nyelvi lektor + plágiumellenőrzés. | 0%-ban fehér bekezdések vázának megőrzése; nyelvi javítások manuális elfogadása | Társszerzők -> SMS -> Nyelvi lektor |
| **`vF`** | `MANUSCRIPT_<slug>_vF.md` | **Folyóirat-Szonda (4–5 top lap):** Kísérőlevéllel (cover letter) célfolyóiratok megkeresése hatókör-egyeztetésre. | CTM Journal Selection Policy alapján 4–5 jelölt folyóirat | Témavezető + Első szerző |
| **`vG`** | `MANUSCRIPT_<slug>_vG.docx` | **Végleges Beküldés:** Elfogadó/célfolyóirat pontos formázása, hivatkozási stílusa, `.docx` fordítás + PRISMA checklist feltöltése. | `compile_manuscript_docx.py` + végleges PDF/DOCX ellenőrzés | Témavezető fiókjából beküldve |

---

## 6. Fázisfüggő Hibrid Szabály (`SHUBAIL_ACADEMIC_STYLE.md` + PRISMA 2020)

A [`SHUBAIL_ACADEMIC_STYLE.md`](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/.agent/rules/SHUBAIL_ACADEMIC_STYLE.md) 7.2/7.8-as pontja tiltja a `###` mikro-alcímeket a ZeroGPT detektor-tesztelés idején, míg a CTM sablon 8 kötelező PRISMA-alcímet ír elő a `Methods` részben. A két szabvány összehangolása **fázisfüggő hibrid** módban történik:

1. **ZeroGPT / Nyelvi Kidolgozás fázisban (`vA`–`vC`):**
   - A 8 PRISMA `Methods` alcím ideiglenesen HTML-kommentbe tehető (`<!-- ### Eligibility criteria -->`), így a teljes módszertani szöveg összefüggő bekezdésekként tesztelhető a ZeroGPT-n (`0% AI`).
   - Tilos a CTM sablon példamondatait (*„Regarding the strengths of our analysis...”*, *„crucial”*, *„Furthermore”*) szó szerint átvenni — mind a plágiumszűrő (Turnitin/iThenticate), mind a `WP:AISIGNS` anti-AI szabályzat szigorúan tiltja ezeket.
   - Különös figyelem: a szekvenciális mondatok szétválasztása (`>30` szó alatt), T/1 aktív átkötések az ismételt módszertani műveletekben, és a `Sensor-Pathway-Effector` kauzalitás a `Discussion`-ban.
2. **SMS Bírálat és Beküldés fázisában (`vD`–`vG`):**
   - A `vD` verzió lezárásakor a HTML-komment jeleket el kell távolítani, így mind a 8 PRISMA 2020 `Methods` alcím (`Eligibility criteria`, `Information sources`, `Search strategy`, `Selection process`, `Data collection process`, `Data items`, `Study risk of bias assessment`, `Synthesis methods`) **aktív `###` címsorként** szerepel az SMS, a társszerzők és a folyóirat-szerkesztők számára.
   - Minden további szerkesztésnél (a `vE` revíziótól kezdve) a 0%-os bekezdések mondatváza érintetlen marad; kizárólag a kifogásolt szakmai tényeket/számadatokat injektáljuk be PTE TMI szintaxissal.

---

## 7. Determinisztikus Ellenőrzés és Ágens Direktívák

Minden fázisváltás előtt kötelező futtatni a GP3 kézirat-ellenőrző linterét és a hivatkozás-ellenőrzőt:

```bash
# 1. CTM Kézirat Linter (fázisérzékeny: vA..vG)
python src/run_pipeline.py validate-manuscript <utvonal_vagy_slug> --stage vB

# 2. PMID és hivatkozás-ellenőrzés
python src/citation_verifier.py <utvonal/MANUSCRIPT_vD.md>

# 3. Journal-ready Word (.docx) fordítás (vD/vG fázisban)
python ".agent/skills/shubail-manuscript-drafting/scripts/compile_manuscript_docx.py" --input "<MANUSCRIPT.md>" --output "<MANUSCRIPT.docx>"
```

### Kötelező Ágens Direktívák
- **MINDEN ÚJ PROJEKTBEN:** Az `umap new <slug>` parancsnak automatikusan le kell generálnia a `projects/<slug>/manuscript/MANUSCRIPT_<slug>_vA-1.md` fájlt a modernizált CTM sablonból.
- **SABLON-HIGIÉNIA:** Tilos az archív sablon régi helykitöltőit (`CRTNXXXXXX`, `XY et al.`, `Stata 15.1`, `DerSimonian-Laird`, `DAA treated HCV`) új kéziratban hagyni; a `vD`–`vG` kapunál a linter ezeket azonnal elutasítja.
- **NEMZETKÖZI SZENVEDÉLYMENTES PRECIZITÁS:** Az *Implications for practice and research* alfejezetben a javaslatok szigorúan csak a mért pooled hatásmérettel és a GRADE bizonyossággal arányosak lehetnek, kötelezően hivatkozva Hegyi et al. (2021, PMID: `34312557`) transzlációs modelljére.
