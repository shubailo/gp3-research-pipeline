---
description: Új helyi eszköz vagy alkalmazás tervezése, megvalósítása és ellenőrzése.
---

# /create — Eszköz vagy alkalmazás létrehozása

$ARGUMENTS

A kérésből rögzítsd a felhasználót, a bemenetet, a kívánt eredményt és egy konkrét elfogadási példát. Meglévő projektben ellenőrizd a belépési pontot és a helyi technológiát. Új **kutatási projekt** munkaterületét a [projektindító](new-project.md) kezeli. Egy szkript vagy alkalmazás létrehozása önmagában nem indít új kutatási projektet.

## Elhelyezés és megvalósítás

Projektfüggő eszközt a megfelelő `projects/<slug>/scripts/` vagy a projekt meglévő alkalmazáskönyvtárába helyezz. Több projektre szánt pipeline-parancsnál a repó közös belépési pontját vizsgáld. Használd a meglévő teszt- és indítási módot. Ha a kutatási tervet is érinti a kérés, nyisd meg a [projekt tervét](plan.md). A feladathoz szükséges szerepeket a [koordinátor](../agents/orchestrator.md) leírása alapján válaszd ki.

A megvalósítást a felhasználó által jóváhagyott feladat és terv alapján kezdd el. A megállapodott funkciót a normál belépési ponton valósítsd meg. Az elfogadási példát saját, ideiglenes kimeneti helyre futtasd. Meglévő felhasználói eredmény helyére csak a kérés szerinti sikeres művelet írjon. Rögzítsd a tényleges parancsot, kimenetet és kilépési kódot.

## Elfogadási próba

Python-eszköznél a tesztfájlban megadott konkrét osztályt és metódust futtasd a repó gyökeréből. A teszt az eszköz nyilvános belépési pontját hívja meg, és az elvárt kimenet tartalmát is ellenőrizze. A `<test-file>` és a `<case>` valós érték, például `tests/test_export.py` és `ExportTests.test_writes_selected_rows`. Más technológiánál a projekt saját tesztfuttatójával végezd el ugyanezt.

```bash
python -B .agent/scripts/run_workflow_test.py --file "<test-file>" --case "<case>"
```

CLI-nél a bemutatandó eredmény a futtatható parancs és a létrejött fájl vagy stdout. Statikus HTML-hez a [helyi előnézet](preview.md) szerint indítsd a saját exportkönyvtárat. A publikált URL közlése előtt egyeztesd a kiszolgált tartalmat az elkészült fájllal.

```bash
python .agent/scripts/preview_export.py check --port <port> --path "<url-path>" --expect-file "<export-entry>"
```

Saját szervert igénylő alkalmazásnál annak dokumentált indítóját, tényleges címét és a felhasználó által kért műveletet próbáld ki.
