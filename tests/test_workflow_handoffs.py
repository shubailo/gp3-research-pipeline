"""Run the documented GP3 project handoffs in a disposable two-project workspace."""
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import chdir, redirect_stdout
from io import StringIO
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".agent/workflows"
sys.path.insert(0, str(ROOT / "src"))
from src import citation_verifier, literature_search
from src.check_phase_gate import save_state, state_write_lock


class WorkflowHandoffs(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.workspace = Path(directory.name)
        # The status command loads later-phase validators even for a new project.
        shutil.copytree(ROOT / "src", self.workspace / "src",
                        ignore=shutil.ignore_patterns("__pycache__", "archive"))
        for name in ("PROJECT.template.md", "data/wiki/templates/PROSPERO_REGISTRATION_TEMPLATE.md"):
            target = self.workspace / name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / name, target)
        self.registry = self.workspace / "data/project_state.json"
        self.other = {"name": "Active control project", "current_phase": 1, "gates": {}}
        self.registry.write_text(json.dumps({"active_project": "control", "projects": {"control": self.other}}),
                                 encoding="utf8")

    def document(self, name):
        return (WORKFLOWS / (name + ".md")).read_text(encoding="utf-8-sig")

    def command(self, workflow, prefix, option=None):
        commands = [line.strip() for line in self.document(workflow).splitlines() if line.strip().startswith(prefix)]
        if option:
            commands = [line for line in commands if option in shlex.split(line)]
        self.assertEqual(len(commands), 1, f"{workflow}: expected one command starting with {prefix!r}, found {commands}")
        return [arg.replace("<slug>", "trial").replace("<KERESŐKULCS>", "workflow fixture")
                for arg in shlex.split(commands[0])[1:]]

    def run_cli(self, args):
        return subprocess.run([sys.executable, "-X", "utf8", "-B", *args], cwd=self.workspace,
                              capture_output=True, encoding="utf8", timeout=30)

    def test_bootstrap_rejects_missing_registry_and_registered_or_nested_names(self):
        self.registry.unlink()
        self.assertNotEqual(self.run_cli(["src/run_pipeline.py", "new", "trial"]).returncode, 0)
        self.assertFalse((self.workspace / "projects/trial").exists())
        self.registry.write_text('{"projects":{"control":{}}}', encoding="utf8")
        for name in ("control", "nested/trial"):
            self.assertNotEqual(self.run_cli(["src/run_pipeline.py", "new", name]).returncode, 0)
            self.assertFalse((self.workspace / "projects" / name).exists())

    def test_failed_template_read_can_be_retried(self):
        template = self.workspace / "PROJECT.template.md"
        prior = template.read_bytes()
        template.write_bytes(b"\xff")
        self.assertNotEqual(self.run_cli(["src/run_pipeline.py", "new", "trial"]).returncode, 0)
        self.assertFalse((self.workspace / "projects/trial").exists())
        template.write_bytes(prior)
        self.bootstrap()

    def bootstrap(self):
        result = self.run_cli(["src/run_pipeline.py", "new", "trial"])
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def registry_data(self):
        return json.loads(self.registry.read_text(encoding="utf8"))

    def test_new_project_registers_once_and_creates_the_expected_template(self):
        command = self.command("new-project", "python src/run_pipeline.py new ")
        result = self.run_cli(command)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        for name in ("PROJECT.md", "protocol/PROSPERO_DRAFT.md"):
            self.assertTrue((self.workspace / "projects/trial" / name).is_file())
        before = self.registry.read_bytes()
        data = self.registry_data()
        self.assertEqual(data["projects"]["trial"]["pipeline_version"], "v2")
        self.assertEqual(data["projects"]["control"], self.other)
        self.assertEqual(data["active_project"], "control")
        self.assertNotEqual(self.run_cli(command).returncode, 0)
        self.assertEqual(self.registry.read_bytes(), before)

    def test_new_project_validates_its_own_prospero_draft(self):
        self.bootstrap()
        project = self.workspace / "projects/trial"
        (project / "PROJECT.md").write_text("Population: A\nExposure: B\nOutcome: C\n", encoding="utf8")
        compile_result = self.run_cli(self.command("new-project", "python src/run_pipeline.py compile-prospero "))
        self.assertEqual(compile_result.returncode, 0, compile_result.stdout + compile_result.stderr)
        result = self.run_cli(self.command("new-project", "python src/run_pipeline.py validate-prospero "))
        self.assertEqual(result.returncode, 1)
        self.assertIn("PROSPERO_DRAFT.md", result.stdout)
        self.assertIn("placeholder", result.stdout.lower())
        self.assertFalse((self.workspace / "docs/PROSPERO-draft-trial.md").exists())

    def test_research_status_routes_the_requested_project(self):
        self.bootstrap()
        cmd = self.command("research", "python src/check_phase_gate.py --", "--status")
        before = self.registry.read_bytes()
        result = self.run_cli(cmd)
        self.assertEqual(result.returncode, 1)
        self.assertIn("[trial]", result.stdout)
        self.assertIn("✘ Phase 1", result.stdout, result.stderr)
        self.assertEqual(self.registry.read_bytes(), before)

    def test_status_distinguishes_workspace_list_blocked_and_unknown(self):
        self.bootstrap()
        inventory = self.run_cli(self.command("status", "python src/run_pipeline.py status"))
        self.assertEqual(inventory.returncode, 0)
        self.assertIn("trial", inventory.stdout)
        args = self.command("status", "python src/check_phase_gate.py --project ")
        blocked = self.run_cli(args)
        self.assertEqual(blocked.returncode, 1)
        self.assertIn("[trial]", blocked.stdout)
        unknown = self.run_cli(["absent" if x == "trial" else x for x in args])
        self.assertEqual(unknown.returncode, 1)
        self.assertIn("Ismeretlen projekt", unknown.stdout)

    def test_phase_one_state_location_is_consumed_by_the_gate(self):
        self.bootstrap()
        (self.workspace / "projects/trial/docs/hypothesis_and_suffering.md").write_text("# Hypothesis", encoding="utf8")
        document = self.document("phase-1-hypothesis")
        paths = re.findall(r"\x60(projects\.<slug>\.(?:pico|gates\.phase_1))\x60", document)
        self.assertEqual(set(paths), {"projects.<slug>.pico", "projects.<slug>.gates.phase_1"})
        with state_write_lock(str(self.registry)):
            data = self.registry_data()
            project = data["projects"]["trial"]
            flags = project["gates"]["phase_1"]
            for flag in flags:
                self.assertIn(chr(96) + flag + chr(96), document)
            project["pico"].update(population="Sample A", intervention_exposure="B", comparator="C",
                                   outcome="D", title="Investigating the effect of B on D in Sample A")
            flags.update(dict.fromkeys(flags, True))
            save_state(str(self.registry), data)
        result = self.run_cli(self.command("phase-1-hypothesis", "python src/check_phase_gate.py"))
        self.assertEqual(result.returncode, 0, result.stdout)
        status = self.run_cli(["src/check_phase_gate.py", "--project", "trial", "--status"])
        self.assertIn("✔ Phase 1", status.stdout, status.stderr)
        self.assertIn("✘ Phase 2", status.stdout)
        self.assertNotIn("✘ Phase 1", status.stdout)
        self.assertEqual(self.registry_data()["projects"]["control"], self.other)

    def test_phase_one_requires_fields_and_project_document(self):
        self.bootstrap()
        state = self.registry_data()
        project = state["projects"]["trial"]
        project["gates"]["phase_1"] = dict.fromkeys(project["gates"]["phase_1"], True)
        project["pico"] = dict.fromkeys(("population", "intervention_exposure", "comparator", "outcome", "title"), "fixture")
        command = self.command("phase-1-hypothesis", "python src/check_phase_gate.py")
        save_state(str(self.registry), state)
        self.assertEqual(self.run_cli(command).returncode, 1)
        path = self.workspace / "projects/trial/PHASE_1_HYPOTHESIS_AND_SUFFERING.md"
        path.touch()
        self.assertEqual(self.run_cli(command).returncode, 1)
        path.write_text("# Fixture", encoding="utf8")
        self.assertEqual(self.run_cli(command).returncode, 0)
        for key in project["pico"]:
            with self.subTest(key=key):
                project["pico"][key] = None if key == "outcome" else "  "
                save_state(str(self.registry), state)
                result = self.run_cli(command)
                self.assertEqual(result.returncode, 1)
                self.assertIn(f"PICO · {key}", result.stdout)
                project["pico"][key] = "fixture"

    def test_phase_two_search_and_receipt_open_only_the_matching_gate(self):
        self.bootstrap()
        for relative in (".agent/scripts/planning_evidence.py", ".agent/workflows/plan.md"):
            dest = self.workspace / relative
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / relative, dest)
        planned = self.run_cli(self.command("plan", "python .agent/scripts/planning_evidence.py"))
        self.assertEqual(planned.returncode, 0, planned.stderr)
        plan = self.workspace / "docs/PLAN-trial.md"
        original_plan = plan.read_bytes()
        with state_write_lock(str(self.registry)):
            data = self.registry_data()
            project = data["projects"]["trial"]
            project["pico"].update(population="Fixture population", intervention_exposure="E", comparator="C",
                                   outcome="In-hospital mortality", title="Investigating the effect of E on mortality in a fixture population")
            project["gates"]["phase_1"] = dict.fromkeys(project["gates"]["phase_1"], True)
            save_state(str(self.registry), data)
        (self.workspace / "projects/trial/docs/hypothesis_and_suffering.md").write_text("# Hypothesis", encoding="utf8")
        first = self.run_cli(self.command("phase-1-hypothesis", "python src/check_phase_gate.py"))
        self.assertEqual(first.returncode, 0, first.stdout)
        args = self.command("phase-2-search", "python src/literature_search.py")
        with chdir(self.workspace), redirect_stdout(StringIO()), patch.object(sys, "argv", args), \
                patch.object(literature_search.PubMedClient, "search", return_value=[]), \
                patch.object(literature_search.CochraneClient, "search", return_value=[]):
            literature_search.main()
        folder = self.workspace / "projects/trial/literature"
        paths = list(folder.glob("search_*.json"))
        self.assertEqual(len(paths), 1, "Documented command wrote outside the selected project")
        search = json.loads(paths[0].read_text(encoding="utf8"))
        self.assertEqual(search["query"], "workflow fixture")
        args = self.command("phase-2-search", "python src/citation_verifier.py")
        source = self.workspace / args[1]
        source.write_text("# Workflow fixture\nPMID: 12345678\n", encoding="utf8")
        with chdir(self.workspace), redirect_stdout(StringIO()), patch.object(sys, "argv", args), \
                patch.object(citation_verifier, "fetch_pubmed_summary", return_value={"title": "Fixture"}), \
                patch.object(citation_verifier, "fetch_pubmed_abstracts", return_value={"12345678": "Fixture text"}), \
                self.assertRaises(SystemExit) as completed:
            citation_verifier.main()
        self.assertEqual(completed.exception.code, 0)
        receipt = self.workspace / args[args.index("--json-out") + 1]
        with state_write_lock(str(self.registry)):
            data = self.registry_data()
            gates = data["projects"]["trial"]["gates"]
            gates["phase_1"] = dict.fromkeys(gates["phase_1"], True)
            gates["phase_2"].update(precedent_count=5, precedent_limit_justification=True,
                                    boolean_not_used=False, pubmed_verified=True, search_string=search["query"],
                                    search_result_file=str(paths[0].relative_to(self.workspace)),
                                    citation_audit_file=str(receipt.relative_to(self.workspace)))
            save_state(str(self.registry), data)
        cmd = self.command("phase-2-search", "python src/check_phase_gate.py")
        result = self.run_cli(cmd)
        self.assertEqual(result.returncode, 0, result.stdout)
        from test_pipeline_hardening import _study_entry
        matrix = {"primary_outcome": "In-hospital mortality", "studies": [
            _study_entry(str(12345670 + i), "Fixture", 2020 + i, f"cohort-{i}") for i in range(3)]}
        (self.workspace / "projects/trial/protocol/poolability_matrix.json").write_text(json.dumps(matrix), encoding="utf8")
        with state_write_lock(str(self.registry)):
            data = self.registry_data()
            data["projects"]["trial"]["gates"]["phase_3"].update(confounder_matrix_defined=True, missing_covariates_under_30_pct=True)
            save_state(str(self.registry), data)
        third = self.run_cli(self.command("phase-3-feasibility", "python src/check_phase_gate.py"))
        self.assertEqual(third.returncode, 0, third.stdout)
        self.assertEqual(self.registry_data()["projects"]["control"], self.other)
        self.assertEqual(original_plan, plan.read_bytes())
        source.write_text("# Edited fixture\nPMID: 12345678\n", encoding="utf8")
        result = self.run_cli(cmd)
        self.assertEqual(result.returncode, 1)
        self.assertIn("SHA-256", result.stdout)

    def test_phase_two_does_not_run_formal_screening_before_deduplication(self):
        document = self.document("phase-2-search")
        commands = [line.strip() for line in document.splitlines() if line.strip().startswith("python ")]
        self.assertFalse(any("ai_screener.py" in line or "screen_literature.py" in line for line in commands))
        self.assertIn("phase-6-dedup.md", document)
        self.assertIn("phase-7-screening.md", document)

    def test_workflow_distinguishes_a_failed_search_from_a_verified_empty_search(self):
        self.bootstrap()
        cmd = self.command("phase-2-search", "python src/literature_search.py")
        output = StringIO()
        from requests import ConnectionError
        with chdir(self.workspace), redirect_stdout(output), patch.object(sys, "argv", cmd), \
                patch("requests.get", side_effect=ConnectionError("offline test")):
            literature_search.main()
        self.assertIn("Keresési hiba", output.getvalue())
        document = self.document("phase-2-search")
        self.assertIn("pubmed_verified", document)
        self.assertIn("Szolgáltatói hiba esetén a verifikáció nyitva marad", document)
        self.assertFalse(self.registry_data()["projects"]["trial"]["gates"]["phase_2"]["pubmed_verified"])

    def test_research_entry_points_and_links_are_portable(self):
        for name in ("research", "phase-1-hypothesis", "phase-2-search"):
            for href in re.findall(r"\]\(([^)\s]+)\)", self.document(name)):
                with self.subTest(workflow=name, href=href):
                    self.assertFalse(href.startswith("file:"), "Machine-specific workflow link")
                    if not href.startswith(("http:", "https:", "#")):
                        self.assertTrue((WORKFLOWS / href).resolve().is_file(), href)
