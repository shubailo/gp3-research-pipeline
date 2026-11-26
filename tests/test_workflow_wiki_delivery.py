"""Verify the executable instructions for the four delivery steps and idea screening."""
import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

import docx
from openpyxl import Workbook
from src import citation_verifier, graphify_manager as gm
from test_pipeline_hardening import _study_entry
from test_validate_manuscript import _build_manuscript

ROOT = Path(__file__).resolve().parents[1]
DOCX = ".agent/skills/shubail-manuscript-drafting/scripts/compile_manuscript_docx.py"
PLANNER = ".agent/scripts/planning_evidence.py"


def command(name, prefix, marker="", **tokens):
    document = (ROOT / ".agent/workflows" / (name + ".md")).read_text(encoding="utf-8-sig")
    for line in document.splitlines():
        line = line.strip()
        args = shlex.split(line) if line.startswith("python ") else []
        if args and " ".join(args[1:]).startswith(prefix) and marker in line:
            for key, value in tokens.items():
                args = [token.replace("<" + key + ">", value) for token in args]
            return args[1:]
    raise AssertionError(f"Missing instruction: {name} {prefix} {marker}")


class WorkflowDelivery(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "projects/alpha"
        (self.project / "data").mkdir(parents=True)
        self.workbook = self.project / "data/extraction.xlsx"
        shutil.copytree(ROOT / "src", self.root / "src", ignore=shutil.ignore_patterns("archive","__pycache__"))
        for file in (DOCX, PLANNER, ".agent/workflows/plan.md"):
            if (ROOT / file).exists():
                dest = self.root / file
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(ROOT / file, dest)

    def cli(self, args, ok=True, optimized=False):
        run = subprocess.run([sys.executable, "-X", "utf8", "-B", *(["-O"] if optimized else []), *args],
                             cwd=self.root, capture_output=True, encoding="utf-8", timeout=60,
                             env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1"))
        message = run.stdout + run.stderr
        if ok:
            self.assertEqual(run.returncode, 0, message)
        else:
            self.assertNotEqual(run.returncode, 0, message)
        return message

    def make_book(self, rows):
        book = Workbook()
        sheet = book.active
        sheet.title = "Primary_Data_Extraction"
        sheet.append(["Study_ID","Title","Observation"])
        for row in rows:
            sheet.append(row)
        book.save(self.workbook)
        book.close()

    def wiki(self):
        return command("generate-study-wiki","src/generate_study_wiki.py",slug="alpha",project_slug="alpha")

    def test_project_wiki_preserves_reviewed_dossier_and_source_rows(self):
        self.make_book([["S1","First",17],["S1","Follow-up",19],["S2","Other",0]])
        studies = self.root / "data/wiki/alpha/studies"
        studies.mkdir(parents=True)
        canonical = studies / "S1.md"
        canonical.write_text("Reviewed source quote")
        self.cli(self.wiki())
        index, = (studies / "workbook").glob("*/INDEX.md")
        pages = sorted(index.parent.glob("study-*.md"))
        self.assertEqual(len(pages), 2)
        body = next(p.read_text(encoding="utf8") for p in pages if "Follow-up" in p.read_text(encoding="utf8"))
        self.assertIn("Row 2",body)
        self.assertIn("Row 3",body)
        self.assertIn("projects/alpha/data/extraction.xlsx",body)
        self.assertNotIn("neonatal_antibiotics",body)
        self.assertEqual(canonical.read_text(),"Reviewed source quote")
        first = {p.name:p.read_bytes() for p in index.parent.iterdir()}
        self.cli(self.wiki())
        self.assertEqual(first,{p.name:p.read_bytes() for p in index.parent.iterdir()})
        pages[0].write_text("Reviewer note")
        self.cli(self.wiki(),ok=False)
        self.assertEqual(pages[0].read_text(),"Reviewer note")

    def test_wiki_rejects_partial_and_foreign_input_without_publishing(self):
        self.make_book([["S1","First",17],[None,"No ID",19]])
        self.assertIn("missing Study_ID",self.cli(self.wiki(),ok=False))
        self.assertFalse(list((self.root/"data/wiki").rglob("INDEX.md")))
        other = self.root/"projects/beta/data/extraction.xlsx"
        other.parent.mkdir(parents=True)
        shutil.copyfile(self.workbook,other)
        self.assertIn("selected project",self.cli(self.wiki()+["--extraction",str(other)],ok=False))

    def test_stage_lookup_prefers_requested_stage_and_numeric_revision(self):
        manuscript = self.project/"manuscript"
        manuscript.mkdir()
        good = manuscript/"MANUSCRIPT_alpha_vA-10.md"
        good.write_text(_build_manuscript(stage_meta="vA"),encoding="utf-8")
        for name in ("MANUSCRIPT_alpha_vA-2.md","MANUSCRIPT_alpha_vG.md","README_vA-99.md"):
            (manuscript/name).write_text("invalid")
        msg=self.cli(["src/run_pipeline.py","validate-manuscript","alpha","--stage","vA"])
        self.assertIn(good.name,msg)
        args=command("draft-manuscript","src/run_pipeline.py validate-manuscript",marker="--stage vA",
                     slug="alpha",rev="10",projekt_slug="alpha")
        self.cli(args)
        args[2]=str(manuscript/"MANUSCRIPT_alpha_vG.md")
        self.assertIn("differs from filename",self.cli(args,ok=False))

    def test_submission_checks_same_vg_source_and_strict_claim_receipt(self):
        manuscript = self.project/"manuscript"
        manuscript.mkdir()
        file=manuscript/"MANUSCRIPT_alpha_vG.md"
        file.write_text(_build_manuscript(stage_meta="vG"),encoding="utf-8")
        self.cli(command("draft-manuscript","src/run_pipeline.py validate-manuscript",marker="--stage vG",slug="alpha"))
        self.cli(command("draft-manuscript",DOCX,slug="alpha"))
        self.assertTrue(docx.Document(file.with_suffix(".docx")).tables)
        file.write_text("OR = 2.50 (PMID: 12345678)",encoding="utf-8")
        args=command("draft-manuscript","src/citation_verifier.py",marker="_vG.md",slug="alpha")
        old=Path.cwd()
        try:
            os.chdir(self.root)
            with (patch.object(citation_verifier,"fetch_pubmed_summary",return_value={"title":"Fixture"}),
                  patch.object(citation_verifier,"fetch_pubmed_abstracts",return_value={"12345678":"OR = 1.25"}),
                  patch.object(sys,"argv",args+["--delay","0"]),contextlib.redirect_stdout(io.StringIO()),
                  self.assertRaises(SystemExit) as result):
                citation_verifier.main()
        finally:
            os.chdir(old)
        self.assertEqual(result.exception.code,1)
        receipt=json.loads((manuscript/"citations_vG.json").read_text(encoding="utf-8"))
        self.assertEqual(Path(receipt["files_scanned"][0]["path"]),file)
        self.assertEqual(receipt["results"][0]["status"],"MISMATCH")

    def test_docx_writes_native_table_and_preserves_prisma_subheadings(self):
        folder=self.project/"manuscript"
        folder.mkdir()
        source=folder/"MANUSCRIPT_alpha_vG.md"
        source.write_text("# Review\n## Methods\n### Eligibility criteria\nRead source.\n"
                          "<!-- private editing note -->\n| Site | Count |\n|---|---|\n| A | 12 |\n",encoding="utf-8")
        args=command("draft-manuscript",DOCX,slug="alpha")
        self.cli(args)
        document=docx.Document(folder/"MANUSCRIPT_alpha_vG.docx")
        self.assertEqual(document.tables[0].cell(1,1).text,"12")
        body="\n".join(p.text for p in document.paragraphs)
        self.assertIn("Eligibility criteria",body)
        self.assertNotIn("private editing note",body)

    def test_failed_docx_verification_preserves_primary_and_mirror_even_with_optimization(self):
        source=self.root/"test.md"
        source.write_text("# Title\n### Required subheading\nDetails.\n")
        primary=self.root/"approved.docx"
        mirror=self.root/"mirror.docx"
        primary.write_bytes(b"approved")
        mirror.write_bytes(b"mirror")
        args=[DOCX,"--input",str(source),"--output",str(primary),"--mirror",str(mirror),
              "--intro-paras","0","--meth-paras","0"]
        for optimized in (False,True):
            self.cli(args,ok=False,optimized=optimized)
            self.assertEqual(primary.read_bytes(),b"approved")
            self.assertEqual(mirror.read_bytes(),b"mirror")

    def graph(self,folder,source="notes.md"):
        path=folder/"graphify-out/graph.json"
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps({"nodes":[{"id":"n","source_file":source}],"links":[]}))
        return path

    def test_graph_status_rejects_pdf_malformed_and_missing_graphs(self):
        self.graph(self.root)
        path=self.graph(self.project,"attachment.PDF")
        args=command("graphify","src/run_pipeline.py graph status",marker="--project",slug="alpha")
        self.assertIn("attachment.PDF",self.cli(args,ok=False))
        self.cli(["src/run_pipeline.py","graph","status"],ok=False)
        for bad in ("{}", "[", '{"nodes":[],"links":[]}', '{"nodes":[{"id":"n"}],"edges":[{"source":"n","target":"missing"}]}'):
            path.write_text(bad)
            self.cli(args,ok=False)
        path.unlink()
        self.cli(args,ok=False)
        self.graph(self.project)
        self.cli(args)

    def test_graph_queries_audit_existing_data_before_calling_the_tool(self):
        graph=self.graph(self.project,"paper.pdf")
        with (patch.object(gm,"PROJECTS_DIR",self.project.parent),patch.object(gm,"find_graphify_bin",return_value="bin"),
              patch.object(gm.subprocess,"run") as runner):
            with self.assertRaises(ValueError):
                gm.run_graphify_query("query",["term"],"alpha")
            runner.assert_not_called()
            self.graph(self.project)
            runner.return_value.returncode=0
            self.assertEqual(gm.run_graphify_query("query",["term"],"alpha"),0)
            self.assertEqual(Path(runner.call_args.args[0][-1]),graph)
            with self.assertRaises(ValueError):
                gm.run_graphify_query("query",["term"],"unknown")
            self.assertEqual(runner.call_count,1)

    def test_invalid_mcp_config_or_selection_preserves_existing_servers(self):
        self.graph(self.root)
        self.graph(self.project)
        targets=[self.root/"first.json",self.root/"second.json"]
        original=b'{"mcpServers":{"other":{"command":"kept"}}}'
        targets[0].write_bytes(original)
        targets[1].write_text("broken")
        selection=self.root/"active.json"
        selection.write_text('{"active_projects":["alpha"]}')
        with (patch.object(gm,"ROOT_DIR",self.root),patch.object(gm,"PROJECTS_DIR",self.project.parent),
              patch.object(gm,"ACTIVE_MCP_CONFIG",selection),patch.object(gm,"find_graphify_bin",return_value="bin")):
            with self.assertRaises(ValueError):
                gm.sync_mcp_configs(mcp_targets=targets)
            self.assertEqual(targets[0].read_bytes(),original)
            self.assertEqual(targets[1].read_text(),"broken")
            targets[1].write_bytes(original)
            selection.write_text("invalid")
            with self.assertRaises(ValueError):
                gm.sync_mcp_configs(mcp_targets=targets)
            self.assertEqual(targets[0].read_bytes(),original)
            selection.write_text('{"active_projects":["alpha"]}')
            self.graph(self.project,"paper.pdf")
            with self.assertRaises(ValueError):
                gm.sync_mcp_configs(mcp_targets=targets)
            self.assertEqual(targets[0].read_bytes(),original)

    def test_all_build_skips_archived_projects_and_generated_only_directories(self):
        (self.project/"PROJECT.md").write_text("# Alpha")
        projects=self.project.parent
        for slug,file in (("archived","PLAN.md"),("_archive_old","PROJECT.md"),
                          ("generated","graphify-out/graph.json"),("raw","raw_exports/export.json")):
            target=projects/slug/file
            target.parent.mkdir(parents=True)
            target.write_text("fixture")
        state=self.root/"data/project_state.json"
        state.parent.mkdir()
        state.write_text(json.dumps({"projects":{"archived":{"status":"ARCHIVED_BROKEN"}}}))
        with (patch.object(gm,"ROOT_DIR",self.root),patch.object(gm,"PROJECTS_DIR",projects),
              patch.object(sys,"argv",["graphify_manager.py","build","--all","--no-sync-mcp"]),
              patch.object(gm,"build_scope",return_value=0) as build,
              patch.object(gm,"sync_mcp_configs") as sync):
            self.assertEqual(gm.main(),0)
            self.assertEqual([call.args[0] for call in build.call_args_list],[self.root,self.project])
            sync.assert_not_called()

    def test_graph_build_instructions_keep_client_sync_explicit(self):
        for marker in ("graph build --no-sync-mcp","--project","--all"):
            args=command("graphify","src/run_pipeline.py graph build",marker=marker,slug="alpha")
            self.assertIn("--no-sync-mcp",args)
            self.cli(args+["--help"])
        args=command("graphify","src/run_pipeline.py graph sync-mcp",marker="--projects",slugs="alpha")
        self.assertIn("alpha",args)

    def test_planning_writes_open_tasks_without_overwriting_human_decisions(self):
        args=command("plan",PLANNER+" plan",slug="alpha")
        self.cli(args)
        path=self.root/"docs/PLAN-alpha.md"
        text=path.read_text(encoding="utf8")
        self.assertIn("Kutatási terv · alpha",text)
        self.assertIn("Nyitott",text)
        self.assertIn("lit-reviewer",text)
        path.write_text(text+"\nResearcher decision",encoding="utf-8")
        self.cli(args)
        self.assertTrue(path.read_text(encoding="utf8").endswith("Researcher decision"))
        self.assertFalse((self.root/"data/project_state.json").exists())

    def test_brainstorm_counts_verified_cohorts_and_hands_selection_to_plan(self):
        args=command("brainstorm",PLANNER+" poolability",topic="topic-a")
        self.assertIn("PENDING",self.cli(args,ok=False))
        path=self.root/"docs/ideas/topic-a/poolability_matrix.json"
        path.parent.mkdir(parents=True)
        rows=[_study_entry(str(1234500+i),"Researcher",2024,c) for i,c in enumerate(("one","one","two"))]
        def save():
            path.write_text(json.dumps({"primary_outcome":"In-hospital mortality","studies":rows}))
        save()
        self.assertIn("2 unique",self.cli(args,ok=False))
        rows.append(_study_entry("1234599","Researcher",2025,"three"))
        save()
        self.assertIn("3 unique",self.cli(args))
        self.cli(command("plan",PLANNER+" plan",slug="topic-a"))
        self.assertTrue((self.root/"docs/PLAN-topic-a.md").exists())

    def test_planning_and_brainstorm_routes_resolve_in_current_checkout(self):
        for name in ("plan","brainstorm"):
            path=ROOT/".agent/workflows"/(name+".md")
            text=path.read_text(encoding="utf8")
            links=re.findall(r"\[[^\]\n]+\]\(([^)\n]+\.md)\)",text)
            self.assertTrue(links)
            for link in links:
                self.assertFalse(link.startswith("file:"),link)
                self.assertTrue((path.parent/link).is_file(),link)
            self.assertNotIn("TM/META_ANALYSIS_BRAINSTORMING_SKILL.md",text)
