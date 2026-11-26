---
description: CTM Meta-Analízis Kéziratírás & vA–vG Verziózási Munkafolyamat. Adatvezérelt sorrend (Methods -> Results -> Conclusion -> Discussion -> Intro), fázisfüggő PRISMA/ZeroGPT hibrid szabály és determinisztikus validate-manuscript ellenőrzés.
---

# /draft-manuscript — CTM Meta-Analízis Kéziratírás & `vA`–`vG` Verziózás

> **Módszertani Stádium:** CTM Modul 17–20 (Kéziratírás, Belső Bírálat, Nyelvi/Plágium-ellenőrzés, Beküldés)  
> **Vezető Ágens:** `documentation-writer` (Lead Medical Scribe) · Biostatisztikai kontroll: `meta-analyzer`  
> **Kanonikus Szabályzatok & Sablonok:**  
> • [13. CTM Kézirat Sablon & `vA`–`vG` Verziózás](../../data/wiki/methodology/13_manuscript_drafting_and_versioning.md)  
> • [Modernizált CTM Meta-Analízis Sablon](../../data/wiki/templates/CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md)  
> • [Archív Eredeti CTM Sablon](../../data/wiki/resources/CTM_META_ANALYSIS_MANUSCRIPT_GUIDE_ORIGINAL.md)  
> • [SHUBAIL_ACADEMIC_STYLE.md](../../.agent/rules/SHUBAIL_ACADEMIC_STYLE.md) & [kéziratszerkesztési útmutató](../skills/shubail-manuscript-drafting/SKILL.md)

---

## 1. Előfeltételek & Ágenshatárok

1. **Csoportmegbeszélés Előfeltétel:** A narratív fejezetek (`Conclusion`, `Discussion`, `Introduction`) megírása szigorúan tilos a biostatisztikus által véglegesített forest plotok és a Group Meetingen jóváhagyott 6-mondatos klinikai történet nélkül.
2. **Írási Sorrend (CTM Modul 17):** `Methods` $\rightarrow$ `Results` $\rightarrow$ `Conclusion` $\rightarrow$ `Discussion` $\rightarrow$ `Introduction` $\rightarrow$ `Abstract & Key Points`.
3. **Szigorú Plágium- és AI-védelem:** A sablon szöveges mintáit tilos szó szerint bemásolni; minden bekezdést eredeti PTE TMI / Shubail akadémiai prózában kell megfogalmazni a szerzők saját adatai és idézett forrásai alapján.

---

## 2. Műveleti Lépéssor (`vA` $\rightarrow$ `vG`)

1. **Sablon Előkészítés (`vA-1`):**
   - Ha a projekt az `umap new <slug>` paranccsal jött létre, a munkafájl már létezik: `projects/<slug>/manuscript/MANUSCRIPT_<slug>_vA-1.md`.
   - Egyéb esetben másold át a [`CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md`](../../data/wiki/templates/CTM_META_ANALYSIS_MANUSCRIPT_TEMPLATE.md) fájlt ebbe a mappába `MANUSCRIPT_<slug>_vA-1.md` néven.
   - Töltsd ki a front-matter mezőket (`Authors`, `Corresponding author`, `CRediT` + felelősségi nyilatkozat, `Funding` + sponsor disclaimer, `Ethical approval`, `PROSPERO CRD...`), valamint ellenőrizd a modern R (`meta`, `metafor`, `clubSandwich`, REML/Paule–Mandel + HKSJ, Multilevel RVE) módszertant.

2. **`vA-1,2,3` — Tartalmi Teljesség (`<= 5000` szó):**
   - Írd meg teljes mélységében a `Methods`, `Results`, `Conclusion`, `Discussion` (kötelező `PMID: 34312557` / Hegyi et al. 2021 transzlációs hivatkozással), `Introduction` (4-bekezdéses deduktív tölcsér), `Abstract` (`250–300` szó), `Key Points` és `Table 1` (`‡`, `†`) szekciókat.
   - A `vA`–`vC` munkaváltozatokban a 8 PRISMA `Methods` alcím opcionálisan HTML-kommentben (`<!-- ### Eligibility criteria -->`) tartható.
   - Az éppen szerkesztett revízió sorszámával futtasd a lintet.
     ```bash
     python src/run_pipeline.py validate-manuscript "projects/<slug>/manuscript/MANUSCRIPT_<slug>_vA-<rev>.md" --stage vA --match-stage
     ```

3. **`vB-1,2,3` — Tömörítés (`<= 3000` Zöld Cél, `< 3500` Plafon):**
   - Mentsd el `MANUSCRIPT_<slug>_vB-1.md` néven.
   - Vizsgálj meg minden mondatot egyesével: húzd össze a felesleges körülményeskedést a jelentésvesztés nélkül, bontsd a `>30` szavas összetett mondatokat, és biztosítsd a fő ábrák + táblák `<= 5–7` korlátját (többlet $\rightarrow$ Supplementary).
   - Az éppen szerkesztett revízió sorszámával futtasd a lintet.
     ```bash
     python src/run_pipeline.py validate-manuscript "projects/<slug>/manuscript/MANUSCRIPT_<slug>_vB-<rev>.md" --stage vB --match-stage
     ```

4. **`vC-1,2` — Szekcióközi Deduplikáció és szerzői ellenőrzés:**
   - Mentsd el `MANUSCRIPT_<slug>_vC-1.md` néven.
   - Törölj minden átfedést (`Introduction` vs. `Discussion`, `Methods` vs. `Results`); minden adat és érv csak a stratégiailag odaillő egyetlen helyen szerepeljen.
   - A szerző vizsgálja át a forráshűséget, az eredetiséget és a tényleges AI-használat nyilatkozatát. Egy külső detektor pontszáma önmagában nem igazolja a szerzőséget.

5. **`vD` — SMS & Témavezetői Kapu / Belső Bírálatra Kész Verzió:**
   - Aktiváld mind a 8 PRISMA 2020 `Methods` alcímet (távolítsd el az esetleges HTML kommenteket).
   - Csatold a végére az összes fő és supplementary ábrát/táblázatot és legendát (ellenőrizve, hogy $\tau^2$, $\kappa$ ne torzuljon `?`-re).
   - Futtasd le a szigorú ellenőrzést (`exit code 0` kötelező):
     ```bash
     python src/run_pipeline.py validate-manuscript "projects/<slug>/manuscript/MANUSCRIPT_<slug>_vD.md" --stage vD --match-stage
     python src/citation_verifier.py "projects/<slug>/manuscript/MANUSCRIPT_<slug>_vD.md" --strict-claims --json-out "projects/<slug>/manuscript/citations_vD.json"
     ```
   - Küldd el az SMS és Témavezető jóváhagyása után az 1 hetes társszerzői belső bírálatra.

6. **`vE` — Társszerzői Revízió, Nyelvi Lektorálás & Plágiumellenőrzés:**
   - Építsd be a megalapozott társszerzői észrevételeket a tényleges javítások rögzítésével (differenciális javítás).
   - Küldd el nyelvi lektorálásra (minden tudományosan helyes nyelvi korrekciót fogadj el), majd plágium-/autenticitás-ellenőrzésre.

7. **`vF` & `vG` — Folyóirat-Szonda & Végső Beküldés:**
   - **`vF`:** Küldd el a kéziratot kísérőlevéllel (cover letter) 4–5 kiválasztott top folyóiratnak előzetes hatókör-egyeztetésre.
   - **`vG`:** Formázd a kéziratot és a hivatkozásokat az elfogadó/célfolyóirat előírásaira, fordítsd `.docx`-be a `compile_manuscript_docx.py` segítségével, csatold a kitöltött PRISMA 2020 ellenőrzőlistát (`Supplementary Table 1`), és nyújtsd be a témavezető fiókján keresztül.

---

## 3. Záró kapu és Word-példány

A repó gyökeréből, ugyanazon vG fájlon, sorrendben futtasd a három parancsot. Hibánál állj meg. A hivatkozási nyugta a vizsgált Markdown bájtjaihoz tartozik.

```bash
python src/run_pipeline.py validate-manuscript "projects/<slug>/manuscript/MANUSCRIPT_<slug>_vG.md" --stage vG --match-stage
python src/citation_verifier.py "projects/<slug>/manuscript/MANUSCRIPT_<slug>_vG.md" --strict-claims --json-out "projects/<slug>/manuscript/citations_vG.json"
python ".agent/skills/shubail-manuscript-drafting/scripts/compile_manuscript_docx.py" --input "projects/<slug>/manuscript/MANUSCRIPT_<slug>_vG.md" --output "projects/<slug>/manuscript/MANUSCRIPT_<slug>_vG.docx" --allow-subheadings --intro-paras 0 --meth-paras 0
```

A helyi konverter támogatja a PRISMA-alcímeket, a natív Word-táblákat és a támogatott alsó indexeket. A bekezdésszámot ehhez a projektspecifikus Methods-szerkezethez a szakaszlint és a szerzői áttekintés értékeli. A Word-példányban ellenőrizd a tényleges ábrák beillesztését, a legendákat, a mellékleteket és az oldaltöréseket. A szöveges fordítás önmagában nem csatolja az ábrafájlokat. Külső továbbításról és a végső benyújtásról a szerzők az adott verzió alapján döntenek.
