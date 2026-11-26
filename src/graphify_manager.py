#!/usr/bin/env python3
"""
========================================================================================
GP3 Knowledge Graph Manager & P0 Rule #10 Auditor (Graphify Integration)
========================================================================================
Standard: GP3 Medical Research Pipeline · P0 Rule #10 (Full-Text Reading Mandate)
Purpose:
  1. Manage dual-scope deterministic knowledge graphs:
     - Scope A (System & Methodology): Root `src/`, `.agent/`, `data/wiki/methodology/`
     - Scope B (Per-Project Isolation): `projects/<slug>/` (verified Markdown dossiers,
       protocols, manuscripts, and project analysis scripts)
  2. Enforce P0 Rule #10: Strictly block `*.pdf` files from graph indexing via
     `.graphifyignore` and deterministically audit `graph.json` after every build to
     verify zero `.pdf` nodes exist.
  3. Synchronize always-on local MCP servers in Antigravity (`mcp_config.json`).
"""

from __future__ import annotations

import argparse
from contextlib import ExitStack
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
PROJECTS_DIR = ROOT_DIR / "projects"
ACTIVE_MCP_CONFIG = ROOT_DIR / ".agent" / "graphify_mcp_active.json"

if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from src.check_phase_gate import atomic_text_writer, state_write_lock
from src.utils.console import configure_utf8_console
configure_utf8_console()

PROJECT_GRAPHIFYIGNORE_TEMPLATE = """\
# ==============================================================================
# GP3 Per-Project .graphifyignore — Isolated Project Knowledge Graph
# ==============================================================================
# P0 RULE #10 MANDATE (Full-Text Reading & Blind Automation Ban):
# Raw primary study PDFs (*.pdf) and binary spreadsheets MUST NEVER be indexed
# into the semantic graph. Only verified Markdown study dossiers, protocols,
# manuscripts, and analysis scripts (.py, .R) are indexed.
# ==============================================================================

*.pdf
*.PDF
*.xlsx
*.xls
*.docx
*.doc
*.pptx
*.ppt
*.ris
*.nbib
*.csv
*.tsv
*.sqlite
*.db
*.png
*.jpg
*.jpeg
*.gif
*.webp
*.svg
*.mp4
*.zip
*.tar
*.gz
pdfs/
fulltext_pdfs/
raw_pdfs/
raw_exports/
__pycache__/
.venv/
venv/
graphify-out/
"""

PROJECT_GRAPHIFYRC_TEMPLATE = """\
# GP3 Per-Project Graphify Configuration
viz_node_limit=5000
query_budget=3000
query_depth=3
language.r=r
language.R=r
language.md=markdown
language.py=python
"""


def find_graphify_bin(exe_name: str = "graphify") -> str:
    """Resolve the installed graphify or graphify-mcp binary."""
    found = shutil.which(exe_name)
    if found:
        return found
    local_bin = Path.home() / ".local" / "bin" / (
        f"{exe_name}.exe" if os.name == "nt" else exe_name
    )
    if local_bin.exists():
        return str(local_bin)
    raise FileNotFoundError(
        f"'{exe_name}' executable not found. Install via: uv tool install \"graphifyy[mcp]\" --python 3.12"
    )


def ensure_project_graph_config(project_dir: Path, *, disable_gitignore: bool = True) -> None:
    """Ensure P0-compliant .graphifyignore, .graphifyrc, and .graphify_build.json exist."""
    ignore_path = project_dir / ".graphifyignore"
    if not ignore_path.exists():
        ignore_path.write_text(PROJECT_GRAPHIFYIGNORE_TEMPLATE, encoding="utf-8")
    else:
        content = ignore_path.read_text(encoding="utf-8")
        patterns = {line.strip() for line in content.splitlines() if not line.lstrip().startswith("#")}
        if not {"*.pdf", "*.PDF"}.issubset(patterns):
            ignore_path.write_text(
                "*.pdf\n*.PDF\n" + content,
                encoding="utf-8",
            )

    rc_path = project_dir / ".graphifyrc"
    if not rc_path.exists():
        rc_path.write_text(PROJECT_GRAPHIFYRC_TEMPLATE, encoding="utf-8")

    out_dir = project_dir / "graphify-out"
    out_dir.mkdir(parents=True, exist_ok=True)
    build_cfg_path = out_dir / ".graphify_build.json"
    cfg = {}
    if build_cfg_path.exists():
        cfg = json.loads(build_cfg_path.read_text(encoding="utf-8"))
        if not isinstance(cfg, dict):
            raise ValueError(f"Invalid Graphify build configuration: {build_cfg_path}")
    if disable_gitignore:
        # Projects under projects/<slug> are gitignored at the repo root for
        # confidentiality; disable VCS gitignore in the subproject graph so
        # verified study dossiers and protocols are indexed while .graphifyignore
        # still strictly enforces P0 PDF exclusion.
        cfg["gitignore"] = False
    cfg["code_only"] = False
    encoded = json.dumps(cfg, indent=2)
    if not build_cfg_path.exists() or build_cfg_path.read_text(encoding="utf-8") != encoded:
        with atomic_text_writer(str(build_cfg_path)) as stream:
            stream.write(encoded)


def audit_p0_pdf_ban(graph_json_path: Path) -> tuple[bool, int, int, list[str]]:
    """
    Deterministic P0 Rule #10 Audit:
    Verify that zero nodes in graph.json come from a .pdf source file.
    Returns (passed, total_nodes, total_edges, offending_pdf_sources).
    """
    if not graph_json_path.exists():
        return False, 0, 0, ["MISSING_GRAPH_JSON"]

    try:
        data = json.loads(graph_json_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as exc:
        return False, 0, 0, [f"UNREADABLE_GRAPH: {exc}"]
    if not isinstance(data, dict):
        return False, 0, 0, ["INVALID_GRAPH"]
    nodes = data.get("nodes")
    edges = data.get("links", data.get("edges"))
    if not isinstance(nodes, list) or not nodes or not isinstance(edges, list):
        return False, 0, 0, ["INVALID_OR_EMPTY_GRAPH"]
    if any(not isinstance(n, dict) or not isinstance(n.get("id"), (int, str)) for n in nodes):
        return False, len(nodes), len(edges), ["INVALID_NODE"]
    if any(not isinstance(e, dict) or "source" not in e or "target" not in e for e in edges):
        return False, len(nodes), len(edges), ["INVALID_EDGE"]
    ids = {node["id"] for node in nodes}
    if (len(ids) != len(nodes) or any(not isinstance(e[key], (int, str)) or e[key] not in ids
                                       for e in edges for key in ("source", "target"))):
        return False, len(nodes), len(edges), ["INCONSISTENT_GRAPH_IDS"]
    offending = set()
    for records in (nodes, edges):
        for record in records:
            source = str(record.get("source_file") or "")
            if source.strip().casefold().endswith(".pdf") or record.get("file_type") == "paper":
                offending.add(source or str(record.get("id", "paper")))
    return not offending, len(nodes), len(edges), sorted(offending)


def project_dir(slug: str) -> Path:
    root = PROJECTS_DIR.resolve()
    path = (root / slug).resolve()
    if not slug or Path(slug).name != slug or path.parent != root or not path.is_dir():
        raise ValueError(f"Unknown project: {slug}")
    return path


def verified_graph(directory: Path) -> Path:
    directory = directory.resolve()
    path = (directory / "graphify-out/graph.json").resolve()
    if not path.is_relative_to(directory):
        raise ValueError(f"Graph outside its scope: {directory}")
    passed, _, _, errors = audit_p0_pdf_ban(path)
    if not passed:
        raise ValueError(f"Graph audit failed: {path}: {errors}")
    return path


def build_scope(target_dir: Path, label: str, *, force: bool = True, is_project: bool = False) -> int:
    """Build or update a knowledge graph for a target directory and run P0 audit."""
    graphify_bin = find_graphify_bin("graphify")
    ensure_project_graph_config(target_dir, disable_gitignore=is_project)

    print(f"[*] Building Graphify Knowledge Graph for [{label}] -> {target_dir}")
    cmd = [graphify_bin, "update", str(target_dir)]
    if force:
        cmd.insert(2, "--force")

    env = os.environ.copy()
    env["GRAPHIFY_NO_TIPS"] = "1"
    env["GRAPHIFY_NO_CTA"] = "1"

    res = subprocess.run(cmd, cwd=str(target_dir), env=env)
    graph_json = target_dir / "graphify-out" / "graph.json"

    if res.returncode != 0 or not graph_json.exists():
        print(f"[-] Build failed for [{label}] (exit code {res.returncode})")
        return 1

    passed, n_nodes, n_edges, offending = audit_p0_pdf_ban(graph_json)
    if not passed:
        print(f"[!] Graph audit failed in [{label}]: {offending}")
        return 1

    print(
        f"[+] [{label}] Graph Verified: {n_nodes} nodes, {n_edges} edges | "
        f"P0 PDF Exclusion Audit: PASSED (0 PDF nodes)"
    )
    return 0


def load_active_mcp_projects() -> set[str] | None:
    """Return configured active project slugs, or None to include all built projects."""
    if not ACTIVE_MCP_CONFIG.exists():
        return None
    data = json.loads(ACTIVE_MCP_CONFIG.read_text(encoding="utf-8-sig"))
    projects = data.get("active_projects") if isinstance(data, dict) else None
    if not isinstance(projects, list) or any(not isinstance(p, str) or not p.strip() for p in projects):
        raise ValueError(f"Invalid active project list: {ACTIVE_MCP_CONFIG}")
    return {p.strip() for p in projects}


def sync_mcp_configs(
    *,
    all_projects: bool = False,
    active_projects: set[str] | None = None,
    mcp_targets: list[Path] | None = None,
    save_selection: bool = False,
) -> int:
    """Register always-on local Graphify MCP servers in Antigravity mcp_config.json files."""
    graphify_mcp_bin = find_graphify_bin("graphify-mcp")
    servers: dict[str, dict] = {}
    cli_only: list[str] = []

    targets = (
        mcp_targets
        if mcp_targets is not None
        else [
            Path.home() / ".gemini" / "antigravity" / "mcp_config.json",
            Path.home() / ".gemini" / "config" / "mcp_config.json",
        ]
    )

    # Read and validate every target before publishing the first change.
    paths = set(targets) | {ACTIVE_MCP_CONFIG}
    with ExitStack() as locks:
        originals = {}
        updates = {}
        for path in sorted(paths):
            path.parent.mkdir(parents=True, exist_ok=True)
            locks.enter_context(state_write_lock(str(path)))
            originals[path] = path.read_bytes() if path.exists() else None
        # 1. Root System & CTM Methodology Graph
        root_graph = ROOT_DIR / "graphify-out" / "graph.json"
        if root_graph.exists():
            servers["graphify-gp3-system"] = {
                "command": graphify_mcp_bin,
                "args": [str(verified_graph(ROOT_DIR))],
            }

        # 2. Per-Project Graphs (selective by default via .agent/graphify_mcp_active.json)
        allowed = (
            None
            if all_projects
            else (active_projects if active_projects is not None else load_active_mcp_projects())
        )
        if PROJECTS_DIR.exists():
            for p in sorted(PROJECTS_DIR.iterdir()):
                if not p.is_dir():
                    continue
                p_graph = p / "graphify-out" / "graph.json"
                if not p_graph.exists():
                    continue
                if allowed is not None and p.name not in allowed:
                    cli_only.append(p.name)
                    continue
                server_key = f"graphify-{p.name.replace('_', '-')}"
                if server_key in servers:
                    raise ValueError(f"Duplicate MCP server name: {server_key}")
                servers[server_key] = {
                    "command": graphify_mcp_bin,
                    "args": [str(verified_graph(project_dir(p.name)))],
                }
        if save_selection:
            for slug in active_projects or ():
                verified_graph(project_dir(slug))
        for path in targets:
            original = originals[path]
            config = json.loads(original.decode("utf-8-sig")) if original is not None else {}
            if not isinstance(config, dict) or not isinstance(config.get("mcpServers", {}), dict):
                raise ValueError(f"Invalid MCP configuration: {path}")
            retained = {k: v for k, v in config.get("mcpServers", {}).items() if not k.startswith("graphify-")}
            config["mcpServers"] = {**retained, **servers}
            updates[path] = config
        if save_selection:
            updates[ACTIVE_MCP_CONFIG] = {"active_projects": sorted(active_projects or ())}
        changed = []
        try:
            for path, payload in updates.items():
                with atomic_text_writer(str(path)) as stream:
                    json.dump(payload, stream, indent=2, ensure_ascii=False)
                changed.append(path)
        except OSError:
            for path in reversed(changed):
                if originals[path] is None:
                    path.unlink()
                else:
                    path.write_bytes(originals[path])
            raise
    print(f"[+] Updated {len(targets)} MCP configurations ({len(servers)} servers, {len(cli_only)} CLI-only)")

    return 0


def command_status(slug: str | None = None) -> int:
    """Display status and P0 audit results for System and Per-Project graphs."""
    print("=" * 78)
    print("   GP3 KNOWLEDGE GRAPH STATUS & P0 RULE #10 PDF-EXCLUSION AUDIT   ")
    print("=" * 78)

    scopes: list[tuple[str, Path]] = [("SYSTEM (src + .agent + wiki/methodology)", ROOT_DIR)]
    if slug:
        scopes = [(f"PROJECT: {slug}", project_dir(slug))]
    elif PROJECTS_DIR.exists():
        scopes.extend((f"PROJECT: {p.name}", project_dir(p.name)) for p in sorted(PROJECTS_DIR.iterdir()) if p.is_dir())
    failed = False
    for label, path in scopes:
        graph = path / "graphify-out" / "graph.json"
        if not graph.exists() and path != ROOT_DIR and not slug:
            print(f" • {label:<44} | [NOT BUILT]")
            continue
        try:
            if not graph.resolve().is_relative_to(path.resolve()):
                raise ValueError("Graph outside selected scope")
            passed, nodes, edges, details = audit_p0_pdf_ban(graph)
        except (OSError, ValueError) as exc:
            passed, nodes, edges, details = False, 0, 0, [str(exc)]
        failed |= not passed
        audit = "PASSED (0 PDFs)" if passed else f"FAILED: {details}"
        print(f" • {label:<44} | {nodes:>5} nodes | {edges:>5} edges | {audit}")
    return int(failed)


def run_graphify_query(subcmd: str, query_args: list[str], project_slug: str | None) -> int:
    """Run graphify query/explain/path/god-nodes against either System or Project graph."""
    graphify_bin = find_graphify_bin("graphify")
    target_dir = project_dir(project_slug) if project_slug else ROOT_DIR
    graph_json = target_dir / "graphify-out" / "graph.json"

    if not graph_json.exists():
        scope_name = f"project '{project_slug}'" if project_slug else "system root"
        print(f"[-] Graph not found for {scope_name} at {graph_json}. Building now...")
        rc = build_scope(target_dir, project_slug or "system", force=True, is_project=bool(project_slug))
        if rc != 0:
            return rc

    graph_json = verified_graph(target_dir)
    cmd = [graphify_bin, subcmd, *query_args, "--graph", str(graph_json)]
    res = subprocess.run(cmd, cwd=str(target_dir))
    return res.returncode


def buildable_projects():
    """Use the registry when present and prune generated and raw directories before descent."""
    state = ROOT_DIR / "data/project_state.json"
    projects = json.loads(state.read_text(encoding="utf-8-sig"))["projects"] if state.exists() else {}
    if not isinstance(projects, dict):
        raise ValueError(f"Invalid project registry: {state}")
    excluded = {"graphify-out", "__pycache__", ".git", ".venv", "venv", "raw_exports", "pdfs", "fulltext_pdfs", "raw_pdfs"}
    if not PROJECTS_DIR.is_dir():
        return
    for candidate in sorted(PROJECTS_DIR.iterdir()):
        if not candidate.is_dir() or candidate.name.casefold().startswith("_archive"):
            continue
        entry = projects.get(candidate.name, {})
        if not isinstance(entry, dict):
            raise ValueError(f"Invalid project registry entry: {candidate.name}")
        if str(entry.get("status", "")).upper().startswith("ARCHIVED"):
            continue
        directory = project_dir(candidate.name)
        for _, folders, files in os.walk(directory):
            folders[:] = [name for name in folders if name.casefold() not in excluded]
            if any(Path(name).suffix.casefold() in {".md", ".py", ".r", ".sql", ".json", ".yaml", ".yml"} for name in files):
                yield directory
                break


def main() -> int:
    parser = argparse.ArgumentParser(
        description="GP3 Knowledge Graph Manager (Graphify Dual-Scope + P0 Rule #10 Auditor)"
    )
    sub = parser.add_subparsers(dest="action", help="Graph action")

    p_build = sub.add_parser("build", help="Build or refresh knowledge graph(s)")
    scope = p_build.add_mutually_exclusive_group()
    scope.add_argument("--project", "-p", help="Specific project slug in projects/<slug>")
    scope.add_argument("--all", "-a", action="store_true", help="Build System graph + all active projects")
    p_build.add_argument("--no-sync-mcp", action="store_true", help="Skip updating mcp_config.json")

    p_status = sub.add_parser("status", help="Inspect built graphs and run the PDF audit")
    p_status.add_argument("--project", "-p", help="Require a healthy graph for this project")
    p_sync = sub.add_parser("sync-mcp", help="Synchronize always-on local MCP servers in mcp_config.json")
    selection = p_sync.add_mutually_exclusive_group()
    selection.add_argument("--all", "-a", action="store_true", help="Register all built project graphs in mcp_config.json")
    selection.add_argument("--projects", help="Comma-separated active project slugs to save to .agent/graphify_mcp_active.json and register")

    p_query = sub.add_parser("query", help="BFS/DFS graph traversal for a question")
    p_query.add_argument("question", help="Question or concept to query")
    p_query.add_argument("--project", "-p", help="Query a specific project's isolated graph")
    p_query.add_argument("--depth", "-d", type=int, default=3, help="Traversal depth (1-6)")
    p_query.add_argument("--budget", "-b", type=int, default=3000, help="Token budget")

    p_explain = sub.add_parser("explain", help="Explain a node and its immediate connections")
    p_explain.add_argument("node", help="Node name, function, or document heading")
    p_explain.add_argument("--project", "-p", help="Query a specific project's isolated graph")

    p_path = sub.add_parser("path", help="Find shortest relationship path between two nodes")
    p_path.add_argument("source", help="Source node")
    p_path.add_argument("target", help="Target node")
    p_path.add_argument("--project", "-p", help="Query a specific project's isolated graph")

    p_hubs = sub.add_parser("god-nodes", help="List top architectural hubs / most connected nodes")
    p_hubs.add_argument("--project", "-p", help="Query a specific project's isolated graph")
    p_hubs.add_argument("--top", type=int, default=15, help="Number of top hubs to display")

    args = parser.parse_args()

    if not args.action or args.action == "status":
        return command_status(getattr(args, "project", None))

    if args.action == "sync-mcp":
        if args.projects:
            slugs = [s.strip() for s in args.projects.split(",") if s.strip()]
            return sync_mcp_configs(active_projects=set(slugs), save_selection=True)
        return sync_mcp_configs(all_projects=args.all)

    if args.action == "build":
        rc = 0
        if args.all:
            rc |= build_scope(ROOT_DIR, "SYSTEM", force=True, is_project=False)
            for directory in buildable_projects():
                rc |= build_scope(directory, f"PROJECT:{directory.name}", force=True, is_project=True)
        elif args.project:
            target = project_dir(args.project)
            if not target.is_dir():
                print(f"[-] Project not found: {target}")
                return 1
            rc = build_scope(target, f"PROJECT:{args.project}", force=True, is_project=True)
        else:
            rc = build_scope(ROOT_DIR, "SYSTEM", force=True, is_project=False)

        if rc == 0 and not args.no_sync_mcp:
            return sync_mcp_configs()
        return rc

    if args.action == "query":
        return run_graphify_query(
            "query",
            [args.question, "--depth", str(args.depth), "--budget", str(args.budget)],
            args.project,
        )

    if args.action == "explain":
        return run_graphify_query("explain", [args.node], args.project)

    if args.action == "path":
        return run_graphify_query("path", [args.source, args.target], args.project)

    if args.action == "god-nodes":
        return run_graphify_query("god-nodes", ["--top", str(args.top)], args.project)

    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError) as exc:
        print(f"Graph operation failed: {exc}", file=sys.stderr)
        sys.exit(1)
