---
description: Pipeline-hiba reprodukciója azonosított projekten, javítás és célzott regressziós próba.
---

# /debug — Hibakeresés

$ARGUMENTS

Rögzítsd a projektet, a tényleges parancsot, a munkakönyvtárat, a bemenetet, a várt és a kapott eredményt, valamint a kilépési kódot. Válaszd külön az alkalmazás hibáját egy hiányzó előfeltételtől. A [státusz](status.md) más eredményt adhat nyitott fáziskapura és hibás regiszterre.

## Reprodukció

Készíts kisméretű mintát. Állapot- vagy kimenetírással járó esetben a reprodukciót önálló ideiglenes munkaterületen futtasd. A projektkapu próbájánál a minta tartalmazza a saját `data/project_state.json` fájlját és a hozzá tartozó `projects/<slug>/` könyvtárat. A repó gyökeréből olvasd ki a minta első hibás kapuját:

```bash
python src/check_phase_gate.py --project "<slug>" --status --strict-artifacts --json --state-file "<fixture-state>"
```

A JSON `status`, `first_failure`, `workflow` és `detail` mezőiből indulj ki. Hibás regiszternél a `detail` magyarázza a leállást. Nyitott kapunál az eredményt az adott projekt lemezes bizonyítékával vesd össze. A státuszpróba csak olvas.

## Javítás és igazolás

Kövesd a hibás bemenet útját az olvasótól az eredményig. Minden feltevéshez egy megfigyelést vagy célzott próbát rendelj. A hibát reprodukáló teszttel őrizd meg az eredeti bemenetet vagy annak szintetikus megfelelőjét. Python-projektben a repó gyökeréből ugyanazt a konkrét tesztesetet futtasd a javítás előtt és után:

```bash
python -B .agent/scripts/run_workflow_test.py --file "<test-file>" --case "<case>"
```

A reprodukció akkor igazolt, ha a javítás előtt a várt hibajelenség miatt bukott. Elírt tesztnév, importhiba és kizárólag kihagyott teszt nem igazol reprodukciót. A javítás után ellenőrizd a visszatérési értéket, a tényleges fájltartalmat és a kapcsolódó meglévő teszteket. Más technológiához használd a projekt saját tesztparancsát.

Az átadásban szerepeljen a tünet, az igazolt gyökérok, a fájl és szimbólum, a javítás diffje, a két futás eredménye és minden még nyitott külső függőség.
