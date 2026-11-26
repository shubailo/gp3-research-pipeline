---
description: A GP3 kutatási szerepek összehangolása és a projekt fázisátadásának ellenőrzése.
---

# /orchestrate — kutatási feladatok összehangolása

$ARGUMENTS

## Projekt és munkaterv

A [koordinátor](../agents/orchestrator.md) a [fázisválasztó](research.md) alapján azonosítja a kért projektet és a következő feladatot. Vedd át a projekt saját `PROJECT.md` fájlját, a meglévő `docs/PLAN-<slug>.md` tervet, a releváns bizonyítékokat és a nyitott feltételeket. A megadott azonosítóval, a tároló gyökeréből kérd le a teljes státuszt:

```bash
python src/check_phase_gate.py --project "<slug>" --status --strict-artifacts
```

Ugyanabból a jelentésből vedd át a projektazonosítót, az első kapuhibát, a következő workflow-t, a felelős szerepeket és a terv útvonalát. Gépi átadáskor add a parancshoz a `--json` kapcsolót. A `plan` mező a [tervezés](plan.md) során használt fájl meglétét jelzi. A kutató döntéseit abból a fájlból olvasd. Ha a terv vagy a projektleírás hiányzik, jelöld a hiányt.

Csak `blocked` állapot és konkrét `workflow` esetén oszd ki a nyitott fázis munkáját. A `ready` állapotnál az igazolt eredményeket add át. Archivált projekt, hiányzó munkaterület vagy olvasási hiba esetén a jelentés okát közöld. `amendment_review` esetén a [módosítási ellenőrzést](research.md) kövesd.

## Feladatkiosztás

| Fázis | Felelős és átadandó eredmény |
|---|---|
| 1 | [research-sage](../agents/research-sage.md) · klinikai kérdés, PICO és betegközpontú indoklás |
| 2 | [lit-reviewer](../agents/lit-reviewer.md) · keresőkulcs, keresési export és hivatkozási nyugta |
| 3 | [feasibility-judge](../agents/feasibility-judge.md) és [meta-analyzer](../agents/meta-analyzer.md) · alkalmassági mátrix, végpontok és elemzési feltételek |
| 4 | [mentor-hegyi](../agents/mentor-hegyi.md) és [mentor-garami](../agents/mentor-garami.md) · két független, külön munkamenetben készített bírálat |
| 5 | [documentation-writer](../agents/documentation-writer.md) · projektprotokoll és regisztrációs tervezet |

A ténylegesen elérhető szerepek közül a feladathoz szükségeseket vond be. Az utasításban add meg a projektazonosítót, a bemeneti fájlokat, a pontos kérdést és a várt kimenet helyét. Független feladatok párhuzamosan végezhetők. A közös nyilvántartás frissítését a koordinátor egyeztesse és a meglévő írózár alatt végezze el.

A [4. fázis](phase-4-mentors.md) két bírálója a saját pontozás lezárásáig csak ugyanazt a projektanyagot és a saját feladatát láthatja. A másik értékelését a rekonciliációkor kapja meg. A szerepleírás megléte önmagában nem indít ágenst. Csak ténylegesen elvégzett munkát és megérkezett bírálatot jelölj késznek.

## Igazolás és átadás

Futtasd a lezárandó fázis saját ellenőrzését. A `<target>` az elkészült fázist követő szám (1→2, 2→3, 3→4, 4→5, 5→6). A végső kiadás célja 6.

```bash
python src/check_phase_gate.py --project "<slug>" --target-phase <target> --strict-artifacts
```

Add vissza a projektet, az elvégzett feladatot, a felelős szerepeket, a keletkezett fájlokat, a futtatott parancsot és kilépési kódját. A továbbhaladáshoz a célkapu 0-s eredménye és az adott fázis dokumentált szakmai döntése szükséges. Blokkolt átadáskor nevezd meg a hibás ellenőrzést és a hiányzó bizonyítékot.
