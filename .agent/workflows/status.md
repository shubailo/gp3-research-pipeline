---
description: A GP3 projektregiszter, a munkaterületek és egy kiválasztott projekt ellenőrzött állapota.
---

# /status — Projektlista és fáziskapuk

$ARGUMENTS

Projektazonosító nélkül a repó gyökeréből kérd le a regiszter és a projektkönyvtárak egyesített listáját:

```bash
python src/run_pipeline.py status
```

Minden sorban külön szerepel a nyilvántartási státusz, a könyvtár megléte, a tárolt fázis és az aktív kiválasztás. Az `UNREGISTERED` lemezen létező, be nem jegyzett könyvtár. A `workspace missing` regisztrált, de hiányzó munkaterület. A listázás nem futtat fázisellenőrzést vagy munkafüzet-auditot.

## Egy kiválasztott projekt

```bash
python src/check_phase_gate.py --project "<slug>" --status --strict-artifacts
```

A rövid `python src/run_pipeline.py status "<slug>"` ugyanazt a projektkaput hívja. A `--json` kapcsolóval a lista és a projektjelentés is géppel olvasható. A [kutatási router](research.md) és a [koordinátor](orchestrate.md) ezt a jelentést használja.

| Projektjelentés | Jelentés és kilépési kód |
|---|---|
| `ready` | Minden vizsgált kapu teljesült · 0 |
| `blocked` | A `first_failure` megadja az első elakadás okát, a `workflow` a következő feladatot · 1 |
| `amendment_review` | A kiadott protokoll zárolt hipotézise eltér, módosítási ellenőrzés szükséges · 1 |
| `archived`, `missing_workspace` | Nincs kiosztható feladat · 1 |
| `error` | Ismeretlen projekt vagy olvashatatlan állapot · JSON-ban 2, szöveges módban 1 |

A fájlból olvasott `stored_phase` és az ellenőrzött `phase` eltérhet. A státuszlekérdezés csak olvas. A kutatási terv jelenlétéből vagy egy szerepleírásból önmagában nem következik, hogy feladat fut.

Minden kapusornál olvasd el a bizonyíték forrását és alapját (JSON: `evidence_source`, `evidence_basis`). Az attestation kutatói vagy mentori jelzés, a stored_result korábban mentett eredmény, a program az aktuális futás ellenőrzése, a combined a kétféle bizonyítékot kapcsolja össze. A not_applicable esetében a feltétel még nem alkalmazandó. A mentett jelzésből a személyazonosság nem állapítható meg.
