---
description: A kiválasztott GP3 projekt szigorú fáziskapui alapján meghatározza a következő kutatási workflow-t.
---

# /research — Kutatási fázis kiválasztása

A [koordinátor](../agents/orchestrator.md) a [projekt szabályzata](../../AGENTS.md) és a [módszertani wiki](../../data/wiki/methodology/INDEX.md) alapján dolgozik. Használd a kért projektazonosítót. Ha nincs megadva, ugyanebből a parancsból hagyd el a `--project "<slug>"` részt. A kapu így az olvasott regiszter `active_project` mezőjét használja. Mindkét esetben nevezd meg a visszaadott azonosítót.

```bash
python src/check_phase_gate.py --project "<slug>" --status --strict-artifacts
```

## Útvonal és terv

A tárolt fázisszám a nyilvántartás adata. A következő feladatot a szigorú ellenőrzésből származó `Következő workflow` sor adja. Gépi átadásnál ugyanahhoz a parancshoz add a `--json` kapcsolót. A `project`, `stored_phase`, `phase`, `workflow`, `roles`, `first_failure` és `plan` ugyanabból a jelentésből származik. A `plan` csak létező `docs/PLAN-<slug>.md` fájlra mutat. A [terv](plan.md) hiánya önmagában nem módosítja a kutatási fázist.

| Első nyitott fázis | Átadás |
|---|---|
| 1 · PICO, címformula, beteg- és családi teher, klinikai cél és T1–T4 besorolás | [Hipotézis](phase-1-hypothesis.md) |
| 2 · Tíz precedens, vagy legalább öt indoklással, háromdoménes keresőkulcs, NOT-tilalom és élő keresési nyugta | [Keresési stratégia](phase-2-search.md) |
| 3 · Legalább három független kohorsz közös végponttal, zavaró változók és ökológiai torzítás | [Megvalósíthatóság](phase-3-feasibility.md) |
| 4 · Két független bírálat, rekonciliáció, szókratészi válasz és hipotéziszár | [Mentori bírálat](phase-4-mentors.md) |
| 5 · PROTOCOL.md, legalább 90/100 pont, sikeres szigorú linter, PROSPERO-tervezet és PMID-nyugta | [Protokollkiadás](phase-5-protocol.md) |

A 3. fázis bizonyítékainak rendszerezéséhez a [tanulmánywiki](generate-study-wiki.md) is használható. A `ready` az ellenőrzött tervezési kapuk teljesülését jelzi. A tényleges kiadás és regisztráció lépéseit a protokollworkflow szerint igazold. Az `archived`, `missing_workspace` és `error` állapothoz nincs új fázisfeladat. A projektkönyvtár és a regiszter egyeztetését a [státusz](status.md) segíti.

## Kiadott protokoll módosítása

Kiadott verzióhoz kért módosításkor, illetve `amendment_review` állapot esetén először a zárolt hipotézis és a módosítási előzmények ellenőrzését végezd el. Ilyenkor a kapuhibák diagnosztikai adatok, a jelentés nem oszt ki új hipotézis- vagy mentori szerkesztést.

```bash
python src/check_phase_gate.py --project "<slug>" --check-amendment
```

Ez az ellenőrzés önmagában nem írja át a zárolást. A konkrét módosítást az Oversight Loop és a dokumentált szakmai jóváhagyás alapján kezeld.

Formai vagy adminisztratív módosításnál ellenőrizd a MINOR besorolást és annak kumulatív eszkalációs szabályát. A PICO vagy a beválogatási feltételek megváltoztatásához a MAJOR eljárás szerinti két független mentori hatáselemzés szükséges.
