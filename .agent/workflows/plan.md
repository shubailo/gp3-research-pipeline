---
description: Kutatási terv készítése a kiválasztott témához, igazolt források és nyitott kérdések elkülönítésével.
---

# /plan — Kutatási terv

A [koordinátor](../agents/orchestrator.md) az elfogadott [ötletből](brainstorm.md) vagy meglévő projektből indul ki. Egyeztesd a [módszertani indexet](../../data/wiki/methodology/INDEX.md), a projekt saját forrásait és a kutató célját. Bejegyzett projektnél a meglévő projektazonosítót használd, új témánál a kutatóval egyeztetett egyedi nevet.

## Tervfájl

A repó gyökeréből hozd létre vagy nyisd meg a tervet. A parancs az első futáskor az alábbi sablont menti, ismétléskor visszaadja a meglévő fájlt. A kutatóval egyeztetett szerkesztéseket ugyanabba a tervbe vezesd át.

```bash
python .agent/scripts/planning_evidence.py plan --topic "<slug>"
```

~~~markdown
# Kutatási terv · {{topic}}

## Kérdés és hatókör
Kutatói cél, PICO/PEO vagy a vizsgálathoz illő keret, FINER, betegszempontú indoklás és transzlációs szint.

## Bizonyítékok és nyitott feladatok
| Feladat | Felelős | Forrás vagy tervezett forrás | Állapot |
|---|---|---|---|
| Számszerű háttér és precedensek | lit-reviewer | Megadandó | Nyitott |
| Keresőkulcs, adatbázisonkénti napló és PROSPERO | lit-reviewer | Megadandó | Nyitott |
| Közös végpont, időablak és független kohorszok | feasibility-judge | Megadandó | Nyitott |
| Konfundálás, RoB és tervezett elemzés | meta-analyzer | Megadandó | Nyitott |

## Mentori kérdések
Klinikai és módszertani kérdések a külön bírálatokhoz. Jóváhagyás állapota: nyitott.

## Kutatói döntés
A következő fázis, a feloldandó kérdések és a felelős.
~~~

## Bizonyíték és továbblépés

A [kutatási kérdés](phase-1-hypothesis.md), a [keresés](phase-2-search.md) és a [megvalósíthatóság](phase-3-feasibility.md) felelőseihez rendeld a szükséges feladatokat. A hatpontos háttér, a háromlépcsős keresőkulcs, az összevonható végpont és a kovariánsok a vizsgálati terv szerint szerepeljenek. Kis elemszámú vagy hiányos bizonyítéknál rögzítsd a hiányt. A tervbe csak tényleges keresési naplóból kerülhet dátum, találatszám vagy trend. Az élő keresést a keresési fázisban, a formális pontozást a [független mentori bírálatban](phase-4-mentors.md) végezd. A tervezés nem módosít fázisstátuszt.

A `docs/PLAN-<slug>.md` végén rögzíts 2–3 konkrét kutatói kérdést. A kutató által kiválasztott irányt a [kutatási routernek](research.md) add át.
