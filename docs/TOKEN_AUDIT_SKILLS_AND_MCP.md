# GP3 Token Audit: Workspace Rules, Global Skills & Graphify MCP Servers (Read-Only Diagnostic)

> **Dátum:** 2026-11-23 · **Hatókör:** Munkaterületi szabályok (1A+2A) + `C:\Users\shuba\.gemini\` read-only diagnosztika (3B)  
> **Megjegyzés:** A 3B diagnosztika kizárólag olvasási audit — a `C:\Users\shuba\.gemini\` mappa egyetlen fájlját sem módosította.

---

## 1. Munkaterületi `always_on` szabályok: Előtte / Utána (Mért)

| Fájl | Előtte (B) | Utána (B) | Sorok (Előtte → Utána) | Becsült token/kör (Előtte → Utána) | Megjegyzés |
|---|---:|---:|---:|---:|---|
| [AGENTS.md](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/AGENTS.md) | 29 389 | **14 840** | 231 → 105 | ~7 347 → **~3 710** | Korábbi 5 472 B-os csonkolás (§5.9, §5.10, §6) megszűnt |
| [.agent/rules/GEMINI.md](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/.agent/rules/GEMINI.md) | 22 089 | **9 997** | 199 → 67 | ~5 522 → **~2 499** | Minden 11 P0 szabály és ágens/wiki/stílus hivatkozás megőrizve |
| [.agent/rules/graphify.md](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/.agent/rules/graphify.md) | 2 509 | **2 509** | 23 → 23 | ~627 → **~627** | Kanonikus P0 #10 PDF-kizárási szabály |
| `.agents/rules/graphify.md` | 1 099 | **0** *(törölve)* | 11 → 0 | ~275 → **0** | Generikus duplikátum eltávolítva |
| **Összes `always_on` szabály** | **55 086** | **27 346** | **464 → 195** | **~13 772 → ~6 836** | **-27 740 B (~6 935 token/kör, -50,4%)** |
| [.agent/rules/ponytail-coding.md](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/.agent/rules/ponytail-coding.md) | — | 3 084 | 27 | **0** *(nem-kódolási körökben)* | `trigger: glob` (`.py`/`.R`/`.ps1` + tesztek, ~771 tok kódoláskor) |
| [.agent/skills/ponytail-review/SKILL.md](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/.agent/skills/ponytail-review/SKILL.md) | — | 2 428 | 24 | **0** *(on-demand)* | `/ponytail-review` + `shortcut:` audit |

---

## 2. Globális Skillek Auditja (`C:\Users\shuba\.gemini\config\`)

A globális konfigurációban összesen **957** skill-mappa található a `C:\Users\shuba\.gemini\config\skills\` alatt, valamint további **60** plugin-csomagolt skill az aktív tudományos pluginokban (`C:\Users\shuba\.gemini\config\plugins\`: `genomics`: 18, `structural-biology`: 16, `chemistry`: 14, `scientific-literature`: 11, `science-overview`: 1).

### 2.1 A 957 `config/skills/` mappa kölcsönösen kizáró kategóriabontása

| Kategória | Darabszám | Példák | GP3 relevancia |
|---|---:|---|---|
| Non-GP3 Languages / Backend / DB / Security / Pentest | 189 | `active-directory-attacks`, `rust-pro`, `golang-pro`, `solidity-security` | Túlnyomórészt nem használt |
| SaaS / Automation / Marketing / CRO / SEO / Business | 181 | `activecampaign-automation`, `airtable-automation`, `apify-actor-development`, `seo-audit` | Nem GP3-relevant |
| Azure SDK / Resource Manager | 116 | `azure-ai-agents-persistent-dotnet`, `azure-ai-contentsafety-py`, `azure-cosmos-java` | Nem GP3-relevant |
| Frontend / Mobile / Game / UI / Design | 98 | `3d-web-experience`, `android-jetpack-compose-expert`, `react-patterns`, `godot-4-migration` | Nem GP3-relevant |
| Cloud / Infra / K8s / Terraform / DevOps / Shell | 67 | `aws-cost-cleanup`, `k8s-manifest-generator`, `terraform-skill`, `docker-expert` | Ritka / nem klinikai |
| Other / Misc | 94 | `ab-test-setup`, `crewai`, `typescript-pro`, `SPDD`, `nerdzao-elite` | Vegyes / nagyrészt nem GP3 |
| GP3 Core (Python / Docs / Writing / Agents / Git / Testing) | 204 | `python-patterns`, `clean-code`, `git-advanced-workflows`, `docx-official` | Magas / szelektálandó |
| Bio / Medical / Scientific Databases & Research (`config/skills`) | 8 | `claude-ally-health`, `claude-scientific-skills`, `deep-research`, `exa-search`, `last30days`, `notebooklm`, `search-specialist`, `tavily-web` | Kritikus GP3 mag |
| **Összesen** | **957** | — | **~651–745+ skill feleslegesen terheli a kontextust** |

### 2.2 Mért Kontextus-Kiszorítás (Eviction) és Lokális Duplikáció
- A több mint 1 000 globális + plugin skill miatt az Antigravity skill-listája **túlcsordul**, és már a session-indításkor a *„excluded due to context budget limits”* listába szorítja ki a munkaterület kritikus tudományos skilljeit és alágenseit:
  - Kiszorított skillek között észlelve: `shubail-manuscript-drafting`, `humanizer`, `graphify`, `pubmed-database`, `clinical-trials-database`, `docx-official`, `pdf-official`, `xlsx-official`, `claude-scientific-skills`.
  - Kiszorított alágensek között észlelve: `MentorGarami`, `MentorHegyi`, `browser`, `research`.
- **4 lokális–globális duplikáció** a `.agent/skills/` (7 helyi skill) és `C:\Users\shuba\.gemini\config\skills\` között: `behavioral-modes`, `brainstorming`, `documentation-templates`, `plan-writing`.

### 2.3 Javasolt következő lépés (jóváhagyásodhoz kötve, visszafordítható)
- **NEM törlünk véglegesen semmit:** A nem használt ~650–740+ skill áthelyezése egy `C:\Users\shuba\.gemini\config\skills_archive\` mappába (pl. Azure 116, SaaS/Marketing 181, Frontend/Game 98, Non-GP3/Pentest 189, Cloud/K8s 67) azonnal felszabadítja a `<skills>` büdzsét, így `shubail-manuscript-drafting`, `humanizer`, `graphify` és a klinikai skillek visszakerülnek az aktív kontextusba.

---

## 3. Graphify MCP Szerverek Auditja (`mcp_config.json`)

Mind a `C:\Users\shuba\.gemini\antigravity\mcp_config.json`, mind a `C:\Users\shuba\.gemini\config\mcp_config.json` **14** állandó Graphify MCP szervert regisztrál (`14 × 11 lazy tool = 154 lazy MCP tool deklaráció / kör`).

| MCP Szerver | `graph.json` méret (B) | Módosítva | Projektszkriptek | Javasolt státusz |
|---|---:|---|---:|---|
| `graphify-gp3-system` | 1 494 896 | 2026-11-22 | — (`src/`: 32 fájl) | **KEEP always-on** (rendszer + CTM wiki) |
| `graphify-meta-hyperglycaemia` | 355 993 | 2026-11-22 | 63 | **KEEP** (aktív Phase 5 kézirat/szűrés) |
| `graphify-teaching` | 527 189 | 2026-11-22 | 25 | **KEEP** (aktív `korelettan_1` munkamenet) |
| `graphify-neonatal-catheter-locks` | 98 223 | 2026-11-22 | 1 | **KEEP** (aktív Phase 6 full-text) |
| `graphify-tdk-phd-time-to-degree` | 535 542 | 2026-11-22 | 132 | **CLI-only** (`--project` lekérdezés) |
| `graphify-pediatric-prewarming` | 254 137 | 2026-11-22 | 15 | **CLI-only** |
| `graphify-neonatal-ab-stewardship` | 167 608 | 2026-11-22 | 20 | **CLI-only** |
| `graphify-pediatric-noninvasive-temperature` | 148 860 | 2026-11-22 | 3 | **CLI-only** |
| `graphify-pediatric-sepsis-temperature` | 90 267 | 2026-11-22 | 12 | **CLI-only** |
| `graphify-bat-obesity` | 81 929 | 2026-11-22 | 24 | **CLI-only** |
| `graphify-npwt-perianal-wounds` | 73 029 | 2026-11-22 | 1 | **CLI-only** |
| `graphify-int-survey` | 28 566 | 2026-11-22 | 1 | **CLI-only** |
| `graphify-balasko` | 22 328 | 2026-11-22 | 2 | **CLI-only** |
| `graphify-fluid-restriction-th` | 4 056 | 2026-11-22 | 0 | **CLI-only** |

**Műszaki megfigyelés (`src/graphify_manager.py`):** A `sync_mcp_configs()` függvény (199–256. sor) `graph build` vagy `graph sync-mcp` futtatásakor automatikusan visszaregisztrálja **mind a 14** projekt-gráfot mindkét `mcp_config.json`-ba. Javasolt opció (következő körben, jóváhagyásod után): `active_mcp_projects` szűrő vagy `--active-only` flag hozzáadása, amellyel a 14 szerver 3–4 fókusz-szerverre csökkenthető (154 → 33–44 lazy tool), miközben az összes többi projekt továbbra is 0 MCP-token költséggel lekérdezhető a `python src/run_pipeline.py graph query "<kérdés>" --project <slug>` paranccsal.

---

## 4. Projektszkript-burjánzás Bázisvonal (`ponytail-coding.md` méréshez)

- **Kanonikus mag (`src/*.py`):** 32 fájl, 11 394 sor.
- **Projektszkriptek (`projects/**/*.py`, `.R`, `.ps1`):** összesen **299** fájl:
  `tdk_phd_time_to_degree` (132), `meta_hyperglycaemia` (63), `teaching` (25), `bat_obesity` (24), `neonatal_ab_stewardship` (20), `pediatric_prewarming` (15), `pediatric_sepsis_temperature` (12), `pediatric_noninvasive_temperature` (3), `balasko` (2), `neonatal_catheter_locks` (1), `int_survey` (1), `npwt_perianal_wounds` (1), `fluid_restriction_th` (0).
- A `.agent/rules/ponytail-coding.md` **GP3 Reuse Gate** célja az új egyszer használatos projektszkriptek megállítása azáltal, hogy a kódoló körökben elsőként a `src/run_pipeline.py` és a meglévő `src/*.py` modulok újrafelhasználását írja elő.

---

## 5. Phase 2 Végrehajtott Eredmények (Mért)

> **Végrehajtva:** 2026-11-23 · **Változtatás típusa:** Visszafordítható globális skill-archiválás + szelektív Graphify MCP szűrés

| Komponens | Előtte | Utána | Csökkenés / Visszaállítás |
|---|---:|---:|---|
| Globális skillek (`~/.gemini/config/skills/`) | 957 mappa | **71** aktív + **886** archiválva (`957` összeg, `0` ütközés/törlés) | **-92,6%** globális skill · Visszaállítás: `skills_archive\restore.ps1` + `ARCHIVE_MANIFEST.json` |
| Graphify MCP szerverek (`mcp_config.json`) | 14 szerver (`154` lazy tool) | **4** szerver (`44` lazy tool) + **10** CLI-only (`--project`) | **-71,4%** (`-110` lazy tool/kör) · Konfig: [graphify_mcp_active.json](file:///c:/Users/shuba/Desktop/Researcher%20-%20D%C3%B3ri/.agent/graphify_mcp_active.json) · Visszaállítás: `python src/run_pipeline.py graph sync-mcp --all` |
| Regressziós tesztek (`python -m unittest discover -s tests`) | 69 teszt | **72 teszt** (+3 új szelektív MCP szinkron teszt) | `OK (skipped=8)`, `ExitCode: 0` |

**Aktív 4 Graphify MCP szerver:** `graphify-gp3-system`, `graphify-meta-hyperglycaemia`, `graphify-neonatal-catheter-locks`, `graphify-teaching`. A fennmaradó 10 projekt-gráf nulla MCP-token költséggel továbbra is lekérdezhető a `python src/run_pipeline.py graph query|god-nodes|explain|path ... --project <slug>` paranccsal.
