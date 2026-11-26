---
description: Kutatási ötletek összehasonlítása ellenőrizhető keresési adatokkal és az összevonhatóság előzetes vizsgálatával.
---

# /brainstorm — Kutatási ötletek

A felkérésből indulj ki. Rögzítsd a problémát, a célpopulációt vagy modellt és az elérhető erőforrásokat. A témaválasztáshoz használd a [FINER útmutatót](../../data/wiki/methodology/02_topic_selection_finer.md), a [klinikai kérdés kereteit](../../data/wiki/methodology/03_clinical_question_frameworks.md) és a [keresési módszertant](phase-2-search.md).

## Előzetes bizonyíték

Alakíts ki 3–5 elkülönülő ötletet a kérés hatókörében. Mindegyikhez adj hipotézist, vizsgálati típust, elsődleges végpontot, előnyt és kivitelezési kockázatot. Szisztematikus áttekintésnél rögzítsd a PubMed- és a PROSPERO-keresés dátumát, kifejezését, forrását és eredményét. A korlátozott találati lista csak előszűrés. Elérhetetlen szolgáltatás vagy hiányzó napló esetén az újdonság **nyitott**. Előzetes FINER-pontszámhoz add meg a forrást és az értékelőt.

Kvantitatív szintézisre javasolt ötletnél az adott témához rögzítsd a forrással ellenőrzött végpontot, időablakot, PMID-eket és kohorszazonosítókat. A `docs/ideas/<topic>/poolability_matrix.json` a [3. fázis mátrixsémáját](phase-3-feasibility.md) követi. A repó gyökeréből futtasd az előellenőrzést.

```bash
python .agent/scripts/planning_evidence.py poolability --topic "<topic>"
```

A `PASS` legalább három külön, megfelelő kohorszra utal az adott mátrix alapján. Két kohorsz `WARN`, a hiányzó mátrix `PENDING`. Csak a `PASS` ad sikeres kilépési kódot. Részletes auditmegjegyzésnél olvasd el, mely sor maradt ki. Elégtelen bizonyíték esetén jelöld az összevonhatósági kockázatot, és ismertesd a reális alternatívát. Narratív vagy alapkutatási ötletnél a saját tervhez illő megvalósíthatóságot vizsgáld.

## Döntés és átadás

Ötletenként mutasd meg a forrást, a verifikáció állapotát, a várható hasznot és a fennmaradó kockázatot. Mentori pontszámot csak valóban megkapott, azonosítható bírálatból idézz. Előzetes szakmai kérdéseket a [klinikai](../agents/mentor-hegyi.md) és [módszertani](../agents/mentor-garami.md) szerephez irányíthatsz. A [formális bírálatnak](phase-4-mentors.md) külön fázisa van.

A kutató által kiválasztott ötletet a bizonyítékfájlok útvonalával, a témához használt azonosítóval és a nyitott kérdésekkel add át a [tervezésnek](plan.md).
