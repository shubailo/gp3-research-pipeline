---
name: graphify
description: A rendszergráf és a projektenkénti gráf építése, auditja, lekérdezése és külön kérhető MCP-regisztrációja.
---

# /graphify — Tudásgráfok

A rendszergráf helye `graphify-out/graph.json`. A projektgráf gyökere `projects/<slug>/`, kimenete `projects/<slug>/graphify-out/graph.json`. A projektkönyvtáron kívüli `data/wiki/<slug>/studies/` lapokra a projektgráf keresése nem terjed ki automatikusan. A nyers PDF-ek ki vannak zárva. Számadatokhoz használd a [forrásellenőrzési workflow-t](extraction-ai-read.md).

## Építés és állapot

A repó gyökeréből válaszd a kért hatókört. A helyi építések megőrzik a felhasználói MCP-beállításokat.

```bash
python src/run_pipeline.py graph build --no-sync-mcp
python src/run_pipeline.py graph build --project "<slug>" --no-sync-mcp
python src/run_pipeline.py graph build --all --no-sync-mcp
```

A `--all` a rendszergráfot és az indexelhető forrást tartalmazó aktív projektkönyvtárakat járja be. Az archivált projektet, valamint a kizárólag nyers PDF-eket vagy korábbi gráfkimenetet tartalmazó mappát kihagyja. Egy adott projekt átadásához a név szerinti státuszt használd.

```bash
python src/run_pipeline.py graph status --project "<slug>"
python src/run_pipeline.py graph status
```

A név szerinti státusz hiányzó, sérült vagy PDF-forrású gráfnál hibakódot ad. Az áttekintő státusz a rendszergráfot és a már létező projektgráfokat auditálja, a még fel nem épített projekteket megjelöli.

## Lekérdezés

```bash
python src/run_pipeline.py graph query "<question>" --project "<slug>"
python src/run_pipeline.py graph explain "<node>" --project "<slug>"
python src/run_pipeline.py graph path "<source>" "<target>" --project "<slug>"
python src/run_pipeline.py graph god-nodes --project "<slug>"
```

Projektazonosító nélkül a rendszergráf a cél. Hiányzó gráfnál a lekérdezés helyi építést indíthat. A meglévő gráfot is ellenőrzi a lekérdezés előtt.

## MCP-regisztráció

A helyi CLI-hez az építés elég. Ha a feladat az állandó MCP-regisztrációra is kiterjed, az alábbi parancs a felsorolt projektgráfokkal frissíti az aktív listát és a két felhasználói MCP-konfigurációt. Az új lista a korábbi projektkiválasztást váltja fel. Add meg az összes megtartandó azonosítót, vesszővel elválasztva.

```bash
python src/run_pipeline.py graph sync-mcp --projects "<slugs>"
```

A `sync-mcp --all` minden felépített projektgráfot regisztrál. Paraméter nélküli szinkronnál a tárolt aktív lista érvényes, hiányzó listánál a régi alapértelmezés minden felépített gráfot kiválaszt. Hibás listánál vagy célkonfigurációnál a frissítés hibát jelez.
