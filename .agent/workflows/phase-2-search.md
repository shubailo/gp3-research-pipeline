---
description: Phase 2 workflow — Systematic Search & 3-Step Search Key Building. Precedent analysis, query syntax, Boolean rules, live PubMed verification, and PROSPERO screening.
---

# /phase-2-search — Irodalmi Szigor & Keresőkulcs Építés

> **Fázis:** Phase 2 a Kanonikus 5-Fázisú Kutatási Folyamatban  
> **Vezető Ágens:** `lit-reviewer` (Systematic Search Expert)  
> **Kanonikus Szabályzat:** [AGENTS.md 3.2. Fejezet (`lit-reviewer`)](../../AGENTS.md)  
> **Releváns Módszertani Wiki Fejezet:**  
> • [04. Szisztematikus Keresési Stratégia & Keresőkulcs Építés (CTM Guide v2.6)](../../data/wiki/methodology/04_systematic_search_key_guide.md)

---

## 1. Célkitűzés & Ágenshatárok

A Phase 2 feladata a szakterület szakirodalmi feltérképezése, a publikált precedens metaanalízisek keresőkulcsainak szisztematikus bányászata, a kanonikus keresési stringek megépítése és a fehér folt (white spot) élő bizonyítása.
- **Vezető felelős:** `lit-reviewer` (keresési stratégia, adatbázis-szintaxis, szűrés).
- ⛔ **Ágenshatár:** A `lit-reviewer` NEM ír klinikai bevezetőt és NEM dönt biostatisztikai poolozhatóságról (ez a Phase 1 és Phase 3 feladata).

---

## 2. Műveleti Sorrend (Operational Steps)

1. **6-Pontos Számszerűsített Háttérellenőrzés:**
   - A betegség epidemiológiájának, mortalitásának és a tudományos fehér foltnak a számszerű feltárása az [AGENTS.md 3.2.1](../../AGENTS.md) kötelező pontjai alapján.

2. **Precedens Metaanalízisek Elemzése (1. Lépés):**
   - Legalább 5–10 korábbi releváns metaanalízis keresőkulcsának begyűjtése és elemzése (MeSH/Emtree és szabadszavas kifejezések) az [AGENTS.md 3.2.2](../../AGENTS.md) szerint.  
   *(⚠️ Ha az elemzett precedensek száma < 10, kötelező az explicit indoklás rögzítése).*

3. **3-Lépcsős Keresőkulcs Felépítése (2–3. Lépés):**
   - A kanonikus 3 domén (`1. Populáció AND 2. Expozíció/Intervenció AND 3. Terápia/Kontextus`) szintaktikai megépítése a [Wiki 04. Fejezet (CTM Guide v2.6)](../../data/wiki/methodology/04_systematic_search_key_guide.md) szerint.
   - ⛔ **Boole 'NOT' Ellenőrzés:** A `NOT` operátor teljes hiányának kötelező ellenőrzése az [AGENTS.md 3.2.3](../../AGENTS.md) szerint.

4. **Élő PubMed Keresés & Eredmények Naplózása:**
   - A PROSPERO-ban nézd meg a hasonló regisztrációkat, és rögzítsd a keresés dátumát, kifejezését és eredményét. Ezután a tároló gyökerében futtasd az irodalmi keresést. A `<slug>` és `<KERESŐKULCS>` a kiválasztott projektet és a tényleges lekérdezést jelöli:
     ```bash
     python src/literature_search.py "<KERESŐKULCS>" --analyze --max-results 100 --years 5 --output "projects/<slug>/literature"
     ```
   - A keresés által kiírt `search_*.json` pontos fájlnevét rögzítsd. Ellenőrizd a lekérdezést, az adatforrások elérhetőségét és az eredményszámot. Nézd át a teljes futásnaplót a keresési, letöltési és XML-hibák miatt: részleges vagy üres eredmény mellett is születhet JSON és 0-s kilépési kód. Szolgáltatói hiba esetén a verifikáció nyitva marad. A Cochrane ág a PubMedben szűr a Cochrane folyóiratra. A CENTRAL vagy az Embase tényleges keresését a saját exportjával dokumentáld. A --years a trendelemzés időablaka.

5. **Átadás a későbbi szűréshez:**
   - Itt a keresőkulcsot és a precedenseket értékeljük. A formális rekordszűrés és a Tier 2 felülvizsgálat a regisztrációs előfeltétel teljesítése és a [6. fázisú deduplikálás](phase-6-dedup.md) után, a [7. fázisban](phase-7-screening.md) következik.

6. **CitationChaser tervezés:**
   - Dokumentáld a kiinduló közleményeket, valamint a tervezett előre és visszafelé történő hivatkozáskeresést.

7. **Kötelező Phase 2 Citation & Claim Audit (v2 Kapu):**
   - Minden precedens és benchmark PMID valóságtartalmát, szerzőjét és absztrakt-állításait kötelező élő PubMed ellen auditálni, és SHA-256 nyugtát menteni:
     ```bash
     python src/citation_verifier.py "projects/<slug>/PHASE_2_SEARCH_STRATEGY_AND_WHITE_SPOT.md" --check-claims --json-out "projects/<slug>/protocol/citation_audit_phase2.json"
     ```
   - Az audit előtt írd meg a fenti projektfájlt a vizsgált PMID-ekkel. A nyugta az ellenőrzött szöveg SHA-256 értékéhez tartozik. Forrásváltozás után futtasd újra az auditot. Nézd át a claim-figyelmeztetéseket is.
   - A `data/project_state.json` fájl `projects.<slug>.gates.phase_2` bejegyzésében a `search_string` a tényleges lekérdezés, a `search_result_file` a konkrét keresési JSON, a `citation_audit_file` a hozzá tartozó nyugta gyökérhez viszonyított útvonala. Rögzítsd a `precedent_count` értékét, 5–9 precedensnél a dokumentált indoklást és a `precedent_limit_justification` jelzőt. A `boolean_not_used` a tiltott operátor használatát jelzi, ezért a szabályos keresés értéke `false`. A `pubmed_verified` csak ellenőrzött keresésnél és dokumentált PROSPERO-ellenőrzésnél legyen `true`. Az állapotot projektenként, a közös írózár alatt frissítsd.

---

## 3. Záró Kapu & Determinisztikus Verifikáció

A fázis lezárása és a továbblépés KIZÁRÓLAG a determinisztikus ellenőrzés sikere után engedélyezett:

```bash
python src/check_phase_gate.py --project "<slug>" --target-phase 3 --strict-artifacts
```

- **Siker feltétele:** Kilépési kód: `0` (az 1. és 2. fázis feltételei és a lemezen lévő bizonylatok megfeleltek).
- **Kimeneti dokumentum:** `projects/<slug>/PHASE_2_SEARCH_STRATEGY_AND_WHITE_SPOT.md`.
- **Következő lépés:** [`/phase-3-feasibility`](phase-3-feasibility.md) indítása.
