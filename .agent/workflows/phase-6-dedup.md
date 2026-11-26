---
description: Projekthez kötött bibliográfiai import, deduplikáció és ellenőrizhető PRISMA-átadás.
---

# /phase-6-dedup — Keresési exportok deduplikációja

A `lit-reviewer` az eredeti exportokat a `projects/<slug>/literature/exports/` mappába helyezi. Ide PubMed NBIB (`.nbib`), RIS (`.ris`) vagy RIS-tartalmú, `export`, `savedrecs` vagy `citations` nevű `.txt` kerülhet. CSV-t, Web of Science plain textet vagy más forrást előbb exportálj újra támogatott formátumban. Az azonosításnál őrizd meg az eredeti fájlnevet és a forrás adatbázis találatszámát. A külön, igazoltan nulla találatos keresést a keresési naplóban dokumentáld.

## Import és ellenőrzés

A repó gyökeréből futtasd az alábbi parancsot, a tényleges projektazonosítóval. Az explicit mappák kizárják a korábbi kimenetek visszaolvasását.

```bash
python src/run_pipeline.py deduplicate "<slug>" --strict-input --input-dir "projects/<slug>/literature/exports" --output-dir "projects/<slug>/literature"
```

A szigorú import visszautasítja a nem támogatott fájlt, az olvashatatlan exportot, az üres vagy cím nélküli rekordot és az eltérő rekordszámlálókat. A motor DOI, PMID, normalizált cím, majd szerző/év/címelőtag alapján deduplikál. Ha vannak előre kijelölt benchmarkok, add meg őket a projekt `literature/benchmarks.json` fájljában. Megadott PMID esetén a szigorú futás az azonosítót ellenőrzi. Csak címhez teljes, kis- és nagybetűtől független címegyezést használ.

A `meta-analyzer` a sikeres futás után egyeztesse a `PRISMA_FLOW_DATA.json` fájlonkénti `input_files` számait a keresési naplóval. Az importáló csak a ténylegesen átadott fájlokat láthatja. Ellenőrizd a `total_raw = duplicates_removed + unique_records` egyenletet és a `PRISMA_2020_FLOW_REPORT.md` összesítését. A duplikátumok eltávolítása külön tétel a cím/absztrakt alapján kizárt rekordoktól.

## Átadás

A `literature/deduplicated_records.ris` a bibliográfiai export. A [7. fázis](phase-7-screening.md) a `literature/deduplicated_records.csv` fájlt és a vele együtt keletkezett JSON-nyugtát ellenőrzi. Sikertelen import után állj meg. A könyvtárban ilyenkor továbbra is látható lehet egy előző futás eredménye.
