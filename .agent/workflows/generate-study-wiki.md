---
description: Projektmunkafüzetből származó, forrássorral ellátott wikioldalak és tanulmányjegyzék.
---

# /generate-study-wiki — Tanulmányok munkafüzet szerinti jegyzéke

Az opcionális wiki minden kiválasztott tanulmányhoz olvasható nézetet készít a munkafüzetben szereplő sorokból. A teljes szöveg alapján ellenőrzött dosszié és a forrásidézetek a [tanulmányonkénti adatkinyerési workflow](extraction-ai-read.md) szerint készülnek.

## Projekt és bemeneti séma

A repó gyökeréből, a tényleges projektazonosítóval futtasd. Alapértelmezésben a projekt saját extrakciós munkafüzetét keresi a `projects/<slug>/data/` mappában és a projekt gyökerében. A keresett munkalap `Primary_Data_Extraction`, az első fejlécsor azonosítómezője `Study_ID`.

```bash
python src/generate_study_wiki.py --project "<slug>"
```

Több lehetséges forrás vagy más fejléc esetén nevezd meg a projekt saját munkafüzetét, a tényleges munkalapot és a stabil tanulmány- vagy kohorszazonosító oszlopot. A példa helyőrzőit az export szerint töltsd ki. Többsoros, összevont sablonfejlécnél előbb készíts egyértelmű fejlécű, forráshoz visszaköthető munkalapot.

```bash
python src/generate_study_wiki.py --project "<slug>" --extraction "projects/<slug>/data/<file>.xlsx" --sheet "<sheet>" --header-row <row> --id-column "<id-column>"
```

## Kimenet és ismétlés

A program kiírja az `INDEX.md` pontos útvonalát a `data/wiki/<slug>/studies/workbook/` alatt. Egy azonosító több sora ugyanazon az oldalon jelenik meg a munkalap nevével és az eredeti sorszámokkal. A nézet a mentett cellaértékeket használja. Képletes munkafüzetnél a forrást kalkulálva mentsd. PMID, PICO, hatásbecslés és torzításkockázat csak a ténylegesen megadott oszlopokból származik.

A forrás vagy a kiválasztott séma változása új jegyzéket ad. Változatlan bemenetre ugyanaz az útvonal nyílik meg. Kézzel módosított oldalt a program jelez és megőriz. Hibás sor vagy idegen projektfájl esetén nincs új publikált jegyzék. A korábbi antibiotikum-pilot saját kéttáblás parancsfelülete továbbra is használható az eredeti pilotoszlopokhoz.
