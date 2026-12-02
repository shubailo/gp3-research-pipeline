"""Offline regression tests for the documented create, debug, routing and status commands."""
import functools
import json
import os
import shlex
import sys
import tempfile
import threading
import unittest
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

import test_workflow_review_gates as fixtures
from src import check_phase_gate as gates

ROOT = fixtures.ROOT
RUNNER = ".agent/scripts/run_workflow_test.py"


def documented(name, contains, replacements):
    for line in fixtures.workflow(name).splitlines():
        if line.startswith("python ") and contains in line:
            return [sys.executable, "-X", "utf8", "-B",
                    *[str(replacements.get(arg, arg)) for arg in shlex.split(line)[1:]]]
    raise AssertionError(f"/{name}: missing executable example for {contains}")


class ToolVerification(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.folder = Path(directory.name)
        self.file = self.folder / "argparse.py"  # The runner already imported a module with this name.

    def selected(self, workflow, case):
        args = documented(workflow, RUNNER, {"<test-file>": self.file, "<case>": case})
        return fixtures.run(args, ROOT)

    def test_create_and_debug_run_exact_case_red_then_green(self):
        app = self.folder / "make_export.py"
        self.file.write_text(
            "import subprocess, sys, unittest\nfrom pathlib import Path\n"
            "class ExportTests(unittest.TestCase):\n"
            "    def test_selected(self):\n"
            "        folder = Path(__file__).parent\n"
            "        out = folder / 'result.txt'\n"
            "        subprocess.run([sys.executable, str(folder / 'make_export.py'), str(out)], check=True)\n"
            "        self.assertEqual(out.read_text(), 'selected rows')\n"
            "    def test_unrelated(self):\n        self.fail('other case ran')\n", encoding="utf8")
        for name in ("create", "debug"):
            with self.subTest(workflow=name):
                for contents, expected in (("wrong rows", 1), ("selected rows", 0)):
                    app.write_text("from pathlib import Path\nimport sys\n"
                                   f"Path(sys.argv[1]).write_text({contents!r})\n", encoding="utf8")
                    result = self.selected(name, "ExportTests.test_selected")
                    self.assertEqual(result.returncode, expected, result.stderr)
                    self.assertIn("Ran 1 test", result.stderr)
                    if expected:
                        self.assertIn("AssertionError", result.stderr)

    def test_debug_empty_skipped_failed_import_and_missing_case(self):
        for source, case in (("# empty\n", None),
                             ("import unittest\n@unittest.skip('fixture')\nclass Case(unittest.TestCase):\n"
                              "    def test_it(self): pass\n", "Case.test_it"),
                             ("import missing_gp3_fixture_module\n", None),
                             ("import unittest\nclass Case(unittest.TestCase): pass\n", "Case.test_it")):
            with self.subTest(case=case, source=source.splitlines()[0]):
                self.file.write_text(source, encoding="utf8")
                args = [sys.executable, "-B", RUNNER, "--file", str(self.file)]
                if case:
                    args.extend(["--case", case])
                result = fixtures.run(args, ROOT)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertNotIn("can't open file", result.stderr)

    def test_create_preview_compares_actual_response_to_selected_export(self):
        served = self.folder / "index.html"
        served.write_bytes(b"<h1>selected export</h1>")
        expected = self.folder / "expected.html"
        handler = functools.partial(SimpleHTTPRequestHandler, directory=self.folder)
        with ThreadingHTTPServer(("127.0.0.1", 0), handler) as server:
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                for content, code in ((served.read_bytes(), 0), (b"previous export", 1)):
                    expected.write_bytes(content)
                    args = documented("create", "preview_export.py check",
                                      {"<port>": server.server_port, "<url-path>": "/index.html",
                                       "<export-entry>": expected})
                    result = fixtures.run(args, ROOT)
                    self.assertEqual(result.returncode, code, result.stderr)
                    self.assertIn("200", result.stdout)
            finally:
                server.shutdown()
                thread.join(timeout=4)


class ProjectRouting(unittest.TestCase):
    def setUp(self):
        # The earlier handoff tests provide a legacy project, verified citation receipt and independent reviews.
        self.fx = fixtures.ResearchGateHandoffs()
        self.addCleanup(self.fx.doCleanups)
        self.fx.setUp()
        self.root = self.fx.root
        self.trial = self.fx.trial

    def invoke(self, script, *args):
        return fixtures.run([sys.executable, "-X", "utf8", "-B", "src/" + script, *map(str, args)], self.root)

    def status(self, slug="trial", *extra):
        return self.invoke("check_phase_gate.py", "--project", slug, "--status", "--strict-artifacts", "--json", *extra)

    def report(self, result, code=1):
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        try:
            return json.loads(result.stdout)
        except ValueError:
            self.fail(f"Expected one JSON document: {result.stdout[:400]} / {result.stderr[:200]}")

    def test_status_reports_evidence_for_every_gate(self):
        report = self.report(self.status())
        groups = [group["items"] for group in report["checks"]]
        for items in groups:
            for item in items:
                self.assertTrue(item["evidence_basis"])
                self.assertIn(item["evidence_source"], {"attestation", "stored_result", "program", "combined", "not_applicable"})
        self.assertEqual(groups[0][0]["evidence_source"], "attestation")
        self.assertEqual(groups[1][0]["evidence_source"], "stored_result")
        self.assertEqual(groups[2][0]["evidence_source"], "program")
        self.assertEqual(groups[4][0]["evidence_source"], "combined")
        self.assertEqual(report["first_failure"]["evidence_source"], "program")
        human = self.invoke("run_pipeline.py", "status", "trial")
        self.assertIn("pico_defined", human.stdout)
        self.assertIn("Programellenőrzés", human.stdout)

    def test_status_selects_named_project_and_reports_selection_errors(self):
        for selector in (["trial"], ["--project", "trial"]):
            report = self.report(self.invoke("run_pipeline.py", "status", *selector, "--json"))
            self.assertEqual((report["project"], report["phase"]), ("trial", 3))
        for args in (["trial", "--project", "control"], ["--typo"], [""]):
            self.assertNotEqual(self.invoke("run_pipeline.py", "status", *args).returncode, 0)
        self.assertEqual(self.report(self.status("unknown"), 2)["status"], "error")

    def test_inventory_distinguishes_registry_directory_archive_and_active_selection(self):
        (self.root / "projects/directory_only/data").mkdir(parents=True)
        (self.root / "projects/directory_only/data/README.md").write_text("instructions", encoding="utf8")
        result = self.report(self.invoke("run_pipeline.py", "status", "--json"), 0)
        rows = {row["project"]: row for row in result["projects"]}
        self.assertEqual(set(rows), {"directory_only", "control", "trial"})
        self.assertEqual((rows["control"]["registry_status"], rows["control"]["workspace"],
                          rows["control"]["active_selection"]), ("ARCHIVED_BROKEN", False, True))
        self.assertEqual((rows["directory_only"]["registered"], rows["directory_only"]["workspace"]), (False, True))
        self.assertTrue(rows["trial"]["registered"])
        self.fx.registry.write_text("{}", encoding="utf8")
        self.assertEqual(self.report(self.invoke("run_pipeline.py", "status", "--json"))["status"], "error")

    def test_documented_routes_agree_on_first_missing_evidence_then_handoff(self):
        self.trial["current_phase"] = 5
        self.fx.save()
        plan = self.root / "docs/PLAN-trial.md"
        plan.parent.mkdir()
        plan.write_text("# Selected project plan", encoding="utf8")
        evidence = self.fx.project / "literature/search_test.json"
        source = evidence.read_bytes()
        evidence.unlink()
        before = self.fx.registry.read_bytes()
        for phase in (2, 3):
            reports = []
            for workflow in ("research", "orchestrate", "status"):
                cmd = documented(workflow, "check_phase_gate.py", {"<slug>": "trial"})
                reports.append(self.report(fixtures.run([*cmd, "--json"], self.root)))
            self.assertEqual(reports[0], reports[1])
            self.assertEqual(reports[1], reports[2])
            record = reports[0]
            self.assertEqual((record["stored_phase"], record["phase"], record["plan"]),
                             (5, phase, "docs/PLAN-trial.md"))
            name, roles = (("/phase-2-search", ["lit-reviewer"]) if phase == 2 else
                           ("/phase-3-feasibility", ["feasibility-judge", "meta-analyzer"]))
            self.assertEqual((record["workflow"], record["roles"]), (name, roles))
            self.assertTrue(record["first_failure"]["check"])
            self.assertEqual(len(record["checks"]), 5)
            if phase == 2:
                evidence.write_bytes(source)
        handoff = self.fx.phase_gate(3)
        self.assertEqual(handoff.returncode, 1, handoff.stdout)
        self.assertIn("poolability_matrix.json", handoff.stdout)
        self.fx.studies()
        self.assertEqual(self.fx.phase_gate(3).returncode, 0)
        self.assertEqual(self.fx.registry.read_bytes(), before)
        self.assertEqual(plan.read_text(encoding="utf8"), "# Selected project plan")

    def test_debug_fixture_never_falls_back_to_repository_or_template(self):
        custom = self.root / "isolated/data/project_state.json"
        custom.parent.mkdir(parents=True)
        custom.write_bytes(self.fx.registry.read_bytes())
        args = documented("debug", "check_phase_gate.py", {"<slug>": "trial", "<fixture-state>": custom})
        self.assertEqual(self.report(fixtures.run(args, self.root))["status"], "missing_workspace")
        custom.rename(custom.with_suffix(".template.json"))
        self.assertEqual(self.report(fixtures.run(args, self.root), 2)["status"], "error")
        custom.write_text("invalid json", encoding="utf8")
        self.assertEqual(self.report(fixtures.run(args, self.root), 2)["status"], "error")

    def test_read_only_status_explicitly_rejects_mutations(self):
        before = self.fx.registry.read_bytes()
        for flag in ("--update-hash", "--apply"):
            result = self.invoke("check_phase_gate.py", "--project", "trial", "--status", flag)
            self.assertEqual(result.returncode, 2, result.stdout)
            self.assertEqual(before, self.fx.registry.read_bytes())
        self.assertEqual(list(self.fx.registry.parent.glob("*.lock")), [])

    def test_archived_and_missing_workspace_have_no_phase_assignment(self):
        for state, expected in (("ARCHIVED", "archived"), ("ACTIVE", "missing_workspace")):
            self.fx.control["status"] = state
            self.fx.save()
            record = self.report(self.invoke("check_phase_gate.py", "--status", "--json"))
            self.assertEqual((record["project"], record["status"], record["workflow"]), ("control", expected, None))

    def test_amendment_precedes_dispatch_only_after_release(self):
        before_pico = dict(self.trial["pico"])
        self.trial["locked_hypothesis_hash"] = "0" * 64
        for version, expected in (("v0.1", "blocked"), ("v1.0", "amendment_review"), ("2.0", "amendment_review")):
            self.trial["protocol_version"] = version
            self.fx.save()
            record = self.report(self.status())
            self.assertEqual(record["status"], expected)
            if expected == "amendment_review":
                self.assertIsNone(record["workflow"])
                self.assertEqual(record["roles"], ["orchestrator"])
        self.assertEqual(json.loads(self.fx.registry.read_bytes())["projects"]["trial"]["pico"], before_pico)

    def test_invalid_flags_and_later_malformed_data_preserve_first_failure(self):
        self.trial["gates"]["phase_1"]["pico_defined"] = "false"
        self.trial["gates"]["phase_2"]["precedent_count"] = "10"
        self.fx.save()
        record = self.report(self.status())
        self.assertEqual(record["phase"], 1)
        self.assertFalse(record["checks"][0]["items"][0]["passed"])
        self.assertFalse(record["checks"][1]["passed"])
        self.assertTrue(record["checks"][1]["items"][0]["detail"])

    def test_citation_receipt_uses_filesystem_case_rules_and_still_checks_content(self):
        receipt = self.fx.project / "protocol/citation_audit_phase2.json"
        payload = json.loads(receipt.read_bytes())
        for item in payload["files_scanned"]:
            item["path"] = item["path"].swapcase()
        self.fx.write(receipt, payload)
        def verify():
            return gates._verify_citation_audit(str(receipt), [str(self.fx.source)], str(self.root))[0]
        self.assertEqual(verify(), os.path.normcase("A") == os.path.normcase("a"))
        self.fx.source.write_text("# Changed source", encoding="utf8")
        self.assertFalse(verify())

    def test_foreign_matrix_cannot_satisfy_same_project_handoff(self):
        self.fx.studies()
        foreign = self.root / "projects/control/protocol/poolability_matrix.json"
        foreign.parent.mkdir(parents=True)
        foreign.write_bytes(self.fx.matrix.read_bytes())
        self.trial["gates"]["phase_3"]["poolability_matrix_file"] = foreign.relative_to(self.root).as_posix()
        self.fx.save()
        result = self.fx.phase_gate(3)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("poolability_matrix_file", result.stdout)
        self.trial["gates"]["phase_3"]["poolability_matrix_file"] = self.fx.matrix.relative_to(self.root).as_posix()
        self.fx.save()
        self.assertEqual(self.fx.phase_gate(3).returncode, 0)

    def test_explicit_search_file_avoids_directory_scan(self):
        self.trial["gates"]["phase_2"]["search_result_file"] = "projects/trial/literature/search_test.json"
        with patch.object(gates.glob, "glob", side_effect=AssertionError("unexpected directory scan")):
            checks = gates.evaluate_phase_2(self.trial["gates"], "trial", True, str(self.root))
        self.assertTrue(all(ok for ok, _, _ in checks), checks)

    def test_mentor_verdict_and_declared_review_hash_match_current_project(self):
        reviews = self.fx.reviews()
        self.assertEqual(self.fx.lock().returncode, 0)
        def handoff():
            return self.invoke("check_phase_gate.py", "--project", "trial", "--strict-artifacts", "--target-phase", "5")
        self.assertEqual(handoff().returncode, 0)
        for field, value in (("verdict", "REJECTED"), ("reviewed_hypothesis_hash", "9" * 64)):
            self.fx.write(self.fx.project / "docs/mentor_hegyi_review.json", {**reviews["hegyi"], field: value})
            self.assertEqual(handoff().returncode, 1, field)
        self.fx.write(self.fx.project / "docs/mentor_hegyi_review.json", reviews["hegyi"])
        self.assertEqual(handoff().returncode, 0)

    def test_final_gate_rechecks_protocol_and_ninety_point_threshold(self):
        (self.fx.project / "PROTOCOL.md").write_text("# Incomplete test protocol", encoding="utf8")
        self.trial["gates"]["phase_5"] = dict(protocol_file_exists=True, linter_score=80, citation_verified=True)
        checks = gates.evaluate_phase_5(self.trial["gates"], "trial", True, str(self.root))
        score = [ok for ok, title, _ in checks if "Linter" in title]
        self.assertEqual(score, [False])
        self.trial["gates"]["phase_5"]["linter_score"] = 100
        checks = gates.evaluate_phase_5(self.trial["gates"], "trial", True, str(self.root))
        self.assertIn((False, "Current protocol validation"), [(ok, title) for ok, title, _ in checks])


if __name__ == "__main__":
    unittest.main()
