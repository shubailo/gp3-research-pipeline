---
description: Az elfogadott cím- és absztraktdöntések utánkövetése TF-IDF rangsorral és naplózott bírálói revízióval.
---

# /screening-nlp — Kizárások célzott újraellenőrzése

A [kettős szűrés](phase-7-screening.md) lezárt körét használd. A TF-IDF motor az adott kör `INCLUDE` rekordjaiból képez referenciaprofilt, és a már `EXCLUDE` döntésű rekordokat rendezi hasonlóság szerint. A küszöb a felülvizsgálati sor hosszát befolyásolja. A találati arányt és a kihagyott tanulmányok számát ebből nem lehet megállapítani.

## Tier 1 rangsor

A repó gyökeréből, ugyanazon projekt- és körnévvel futtasd. A `0.10` az alapértelmezés, a választott értéket a nyugta rögzíti.

```bash
python src/ai_screener.py --project "<slug>" --input "projects/<slug>/results/screening/<round>/accepted/screening_decisions.csv" --threshold 0.10 --output-dir "projects/<slug>/results/screening/<round>/nlp" --fresh-output
```

A sikeres futás együtt teszi közzé a teljes rangsort (`ranked_exclude_candidates.csv`), a küszöböt elérő várólistát (`tier2_review_queue.csv`) és a bemenethez kötött nyugtát (`ranking.json`). A már létrehozott rangsor megmarad. Pozitív referenciák hiányában nincs tanítható profil. Ezt jegyezd fel, és a kutatási terv szerinti kézi eljárást használd. Kizárások hiányában a várólista üres.

## Tier 2 bírálat és átadás

A kör `nlp/tier2_review_queue.csv` fájljáról készíts másolatot a kör gyökerébe `tier2_decisions.csv` néven. Hagyd érintetlenül a forráslistát és az azonosító oszlopokat. A másolatban hozz létre `reviewer` és `reason` oszlopot. Minden várólistás rekordhoz a felülvizsgáló rögzíti a nevét vagy azonosítóját, az indokot és a `decision` mezőbe a döntést. A teljes szöveget igénylő tétel értéke `INCLUDE`, a megerősített kizárásé `EXCLUDE`. Az AI javaslatát a bíráló ellenőrzi. Üres várólistához csak a fejléc szükséges.

```bash
python .agent/scripts/screening_handoff.py revise --project "<slug>" --round "<round>"
```

Siker esetén a kör `reviewed/` mappájában olvasd a friss `screening_decisions.csv`, `full_text_candidates.csv` és `screening_counts.json` fájlokat. A jelöltlistát és a számlálókat ugyanabból a döntéssorból vezeti le a program. Az eredeti szavazatok, a kappa, a döntésváltozás és az indok visszakereshető. Ebből a változatból folytasd a teljes szövegek beszerzését.
