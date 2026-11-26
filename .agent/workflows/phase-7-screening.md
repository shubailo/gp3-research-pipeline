---
description: Két független cím- és absztraktbírálat, Cohen-kappa, arbitráció és a teljes szöveg beszerzési listája.
---

# /phase-7-screening — Független cím- és absztraktszűrés

A koordinátor ellenőrzi a regisztráció benyújtását, az elfogadott PICO-kritériumokat és a [deduplikáció átadását](phase-6-dedup.md). A repó gyökeréből futtasd a parancsokat. A `<round>` a projekt egyedi szűrési körének neve, például `r01`.

## Két független szavazat

```bash
python .agent/scripts/screening_handoff.py prepare --project "<slug>" --round "<round>"
```

A `projects/<slug>/results/screening/<round>/` mappában készül az `r1.csv` és az `r2.csv`. A koordinátor külön adja át őket. Mindkét bíráló minden rekordon a teljes kritériumrendszert alkalmazza, és csak a saját ívét látja. A közös mappa hozzáférését és a bírálók személyazonosságát a koordinátor kezeli. A `reviewer` a bíráló saját azonosítója, a `decision` értéke `INCLUDE`, `EXCLUDE` vagy `UNSURE`. Az indoklás helye a `reason` oszlop. A projektet, kört, forráslenyomatot és rekordazonosítót őrizd meg.

## Egyezés és arbitráció

```bash
python .agent/scripts/screening_handoff.py finalize --project "<slug>" --round "<round>"
```

A program az arbitráció előtti szavazatokból háromkategóriás, súlyozatlan Cohen-kappát számít. A helyi kapu 0,60. Alacsony vagy nem értelmezhető kappa esetén dokumentáld a kalibrációt, és új körben ismételd meg a szűrést. Eltérő szavazat vagy közös `UNSURE` esetén az `r3.csv` tartalmazza a feloldandó tételeket. Ilyenkor a parancs hibakóddal áll meg. Egy harmadik bíráló töltse ki az azonosítóját, a végső `INCLUDE` vagy `EXCLUDE` döntést és annak indokát, majd ismételd meg ugyanazt a parancsot. Az eredeti két szavazat megmarad.

## Átadás teljes szövegű bírálatra

A sikeres kör `accepted/` mappája együtt tartalmazza a `screening_decisions.csv`, `full_text_candidates.csv` és `screening_counts.json` fájlokat. Az összesítés az átnézett és kizárt rekordokat, valamint a beszerzésre továbbadott jelentéseket tartalmazza. A változatlan futás megismételhető. Megváltozott lezárt eredményhez nyiss új kört.

Az opcionális [NLP-felülvizsgálatot](screening-nlp.md) az elfogadott döntések után futtasd. A teljes szövegek beszerzését, elérhetetlenségét, az alkalmassági döntést és a kizárás okát külön dokumentáld. [Adatkinyerésre](extraction-ai-read.md) a teljes szöveg alapján bevont tanulmányokat add át. A forrásjelentéseket párosítsd a megfelelő tanulmányazonosítóhoz.

[Módszertani útmutató a szűréshez](../../data/wiki/methodology/06_screening_and_selection.md)
