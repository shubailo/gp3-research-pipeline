---
description: Jóváhagyott hipotézisből protokoll, ellenőrzött PROSPERO-tervezet és szigorú kiadási kapu.
---

# /phase-5-protocol — Protokoll és kiadás

A `documentation-writer` a [zárolt mentori változatból](phase-4-mentors.md) és a projekt saját adataiból dolgozik. A tíz fejezetet, a PICO-t és a statisztikai tervet az [AGENTS.md](../../AGENTS.md) és a [protokolltervezési útmutató](../../data/wiki/methodology/05_protocol_and_prospero.md) szerint rögzítse a `projects/<slug>/PROTOCOL.md` fájlban. Meglévő v1.0 módosításakor az amendment eljárás érvényes. A parancsok a repó gyökeréből futnak. Minden helyőrzőt tölts ki.

## PROSPERO-tervezet

Használd a [projektben tárolt útmutatót](../../data/wiki/resources/PROSPERO_REGISTRATION_GUIDE_v6.1.md). Az új generált példány külön könyvtárba kerül. A korábbi kézi szerkesztéseket megőrizve, az eltéréseket átnézve vezesd át a jóváhagyott szöveget a kanonikus `protocol/PROSPERO_DRAFT.md` fájlba. Minden új jelölthöz használj új revízióazonosítót.

```bash
python src/run_pipeline.py compile-prospero "<slug>" --output "projects/<slug>/protocol/candidates/<revision>.md"
python src/run_pipeline.py validate-prospero "projects/<slug>/protocol/PROSPERO_DRAFT.md"
```

A review típusát, a végpontokat, a képzési státuszt és az elvégzett lépéseket a kutatás tényei szerint töltsd ki. Ha a helyi validátor feltételei eltérnek a valós státusztól, dokumentáld az eltérést és kérj módszertani döntést. A regisztráció tényleges benyújtását külön rögzítsd a szűrés megkezdése előtt.

## Ellenőrzések a kiadandó változaton

```bash
python src/citation_verifier.py --project "<slug>" --strict-claims --json-out "projects/<slug>/protocol/citation_audit_all.json"
python src/validate_protocol.py "projects/<slug>/PROTOCOL.md" --strict --live-recall --poolability-matrix "projects/<slug>/protocol/poolability_matrix.json"
python src/prisma_trace_reporter.py "projects/<slug>/PROTOCOL.md" --stage protocol --project-dir "projects/<slug>" --output "projects/<slug>/PRISMA_trAIce_REPORT.md"
```

Az állításellenőrzés hatóköre a program által felismert, PMID melletti állításokra terjed ki. A szakmai értelmezést a szerző ellenőrzi. A szigorú linterhez legalább 90/100 pont, a kritikus kapuk sikere és élő benchmark-visszakeresés kell. A tervezett AI-lépéseket a trAIce jelentésben `Planned` jelöléssel tartsd meg.

## Kiadási kapu

A fenti parancsokat sorrendben, külön futtasd. Hiba esetén állj meg. A projektállapot Phase 5 kapumezőibe az ellenőrzött dokumentum útvonala, a tényleges linterpontszám és a sikeres idézetaudit kerüljön. A végső ellenőrzést ugyanazon fájlverzión futtasd.

```bash
python src/check_phase_gate.py --project "<slug>" --target-phase 6 --strict-artifacts
```

Csak a sikeres végső kapu után rögzítsd a v1.0 kiadást. A közös `data/project_state.json` módosítását a repó `state_write_lock` zárja alatt, frissen olvasott állapoton, a `save_state` függvénnyel végezd.
