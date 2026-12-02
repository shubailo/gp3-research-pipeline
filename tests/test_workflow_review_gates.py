"""Exercise the commands and JSON contracts distributed with the GP3 workflows."""
import json
import re
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from test_pipeline_hardening import _write_verified_fixture

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".agent/workflows"
HELPER = Path(".agent/scripts/lock_reviewed_hypothesis.py")


def workflow(name):
    return (WORKFLOWS / (name + ".md")).read_text(encoding="utf-8-sig")


def command(name, prefix, **params):
    for line in workflow(name).splitlines():
        if line.strip().startswith("python " + prefix):
            args = shlex.split(line.strip())[1:]
            return [sys.executable, "-X", "utf8", "-B", *[params.get(arg, arg) for arg in args]]
    raise AssertionError(f"/{name} is missing its command: {prefix}")


def json_pattern(text):
    match = re.search(r"(?ms)^ *\x60{3}json\s*\n(.*?)^ *\x60{3}[ \t]*$", text)
    if not match:
        raise AssertionError("Missing JSON form")
    return json.loads(match[1])


def run(args, directory):
    return subprocess.run(args, cwd=directory, capture_output=True, encoding="utf8", timeout=35)


class PreviewAndRouting(unittest.TestCase):
    def test_preview_serves_checks_stops_and_restarts_the_selected_export(self):
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp) / "report export"
            folder.mkdir()
            (folder / "index.html").write_text("workflow preview fixture", encoding="utf8")

            def start(port):
                args = command("preview", ".agent/scripts/preview_export.py serve", **{"<port>": str(port), "<preview-dir>": str(folder)})
                return subprocess.Popen(args, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                        encoding="utf8", creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

            def probe(port, path):
                args = command("preview", ".agent/scripts/preview_export.py check", **{"<port>": str(port), "<url-path>": path})
                return run(args, ROOT)

            def stop(proc):
                if proc.poll() is None:
                    proc.terminate()
                proc.communicate(timeout=8)

            import queue
            import threading
            port = 0
            for attempt in range(2):
                proc = start(port)
                try:
                    messages = queue.Queue()
                    reader = threading.Thread(target=lambda: messages.put(proc.stdout.readline()), daemon=True)
                    reader.start()
                    line = messages.get(timeout=10)
                    reader.join(timeout=2)
                    match = re.search(r"Serving HTTP on 127\.0\.0\.1 port (\d+)", line)
                    self.assertIsNotNone(match, line)
                    port = int(match[1])
                    self.assertEqual(probe(port, "/index.html").returncode, 0)
                    self.assertNotEqual(probe(port, "/missing.html").returncode, 0)
                    if attempt == 0:
                        rival = start(port)
                        try:
                            rival.communicate(timeout=8)
                            self.assertNotEqual(rival.returncode, 0)
                        finally:
                            if rival.poll() is None:
                                stop(rival)
                        self.assertIsNone(proc.poll())
                finally:
                    stop(proc)
                self.assertNotEqual(probe(port, "/index.html").returncode, 0)
            self.assertIn("(preview.md)", workflow("create"))

    def test_feasibility_alias_and_local_links_resolve_outside_the_authors_desktop(self):
        alias = workflow("feasibility")
        self.assertIn("(phase-3-feasibility.md)", alias)
        self.assertIn("/feasibility <slug>", alias)
        for name in ("feasibility", "phase-3-feasibility", "phase-4-mentors", "orchestrate"):
            for ref in re.findall(r"\]\(([^)\s]+)\)", workflow(name)):
                with self.subTest(name=name, ref=ref):
                    self.assertFalse(ref.startswith("file:"), ref)
                    if not ref.startswith(("http:", "https:", "#")):
                        self.assertTrue((WORKFLOWS / ref).resolve().is_file(), ref)

    def test_orchestration_resolves_every_research_role_and_phase(self):
        doc = workflow("orchestrate")
        roles = set(re.findall(r"\]\(\.\./agents/([\w-]+)\.md\)", doc))
        defined = {p.stem for p in (ROOT / ".agent/agents").glob("*.md")}
        required = {"orchestrator", "research-sage", "lit-reviewer", "feasibility-judge",
                    "meta-analyzer", "mentor-hegyi", "mentor-garami", "documentation-writer"}
        self.assertEqual(roles, required)
        self.assertTrue(roles <= defined)
        self.assertIn("(phase-4-mentors.md)", doc)
        for path in re.findall(r"python\s+([^ \x60\n]+\.py)\b", doc):
            self.assertTrue((ROOT / path).is_file(), path)


class ResearchGateHandoffs(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        shutil.copytree(ROOT / "src", self.root / "src", ignore=shutil.ignore_patterns("archive", "__pycache__"))
        if (ROOT / HELPER).is_file():
            (self.root / HELPER).parent.mkdir(parents=True)
            shutil.copyfile(ROOT / HELPER, self.root / HELPER)
        self.project = self.root / "projects/trial"
        for directory in ("docs", "protocol", "literature"):
            (self.project / directory).mkdir(parents=True)
        (self.project / "docs/hypothesis_and_suffering.md").write_text("# Hypothesis", encoding="utf8")
        self.matrix = self.project / "protocol/poolability_matrix.json"
        self.source = self.project / "PHASE_2_SEARCH_STRATEGY_AND_WHITE_SPOT.md"
        self.source.write_text("# Test project\nPMID: 12345678\n", encoding="utf8")
        _write_verified_fixture(str(self.project / "protocol/citation_audit_phase2.json"), [str(self.source)])
        self.write(self.project / "literature/search_test.json",
                   {"query": "fixture", "unique_results_count": 0, "publications": []})
        self.registry = self.root / "data/project_state.json"
        self.registry.parent.mkdir()
        self.trial = {
            "name": "Trial", "status": "ACTIVE", "current_phase": 3, "pipeline_version": "v1",
            "pico": {"population": "Test group", "intervention_exposure": "E", "comparator": "C", "title": "Trial", "outcome": "Endpoint at day 10"},
            "gates": {
                "phase_1": {"pico_defined": True, "title_formula_valid": True, "suffering_narrative_present": True},
                "phase_2": {"precedent_count": 10, "boolean_not_used": False, "pubmed_verified": True},
                "phase_3": {"identical_outcome_study_count": 3, "confounder_matrix_defined": True,
                            "missing_covariates_under_30_pct": True},
                "phase_4": {"hegyi_score": 26, "garami_score": 26, "hegyi_score_locked": True,
                            "garami_score_locked": True, "reconciliation_round_completed": True,
                            "socratic_questions_answered": True},
            },
        }
        self.control = {"name": "Other", "status": "ARCHIVED_BROKEN", "current_phase": 1}
        self.save()

    @staticmethod
    def write(file, value):
        file.write_text(json.dumps(value), encoding="utf8")

    def save(self):
        self.write(self.registry, {"active_project": "control", "projects": {"control": self.control, "trial": self.trial}})

    def call(self, name, prefix, **params):
        args = command(name, prefix, **{"<slug>": "trial", **params})
        return run(args, self.root)

    def phase_gate(self, phase):
        name = "phase-3-feasibility" if phase == 3 else "phase-4-mentors"
        return self.call(name, "src/check_phase_gate.py")

    def studies(self):
        template = json_pattern(workflow("phase-3-feasibility"))
        rows = []
        for i in range(3):
            values = {"pmid": str(12345670+i), "first_author": "Test", "year": 2020+i,
                      "exposure_definition": "Fixture exposure", "cohort_database_id": f"trial-{i}",
                      "primary_outcome_exact": "Endpoint at day 10"}
            row = {k: True if v is False else values[k] for k, v in template["studies"][0].items()}
            rows.append({**row, "survives_phase4_socratic": True})
        value = {"primary_outcome": self.trial["pico"]["outcome"], "studies": rows}
        self.write(self.matrix, value)
        return value

    def fingerprint(self):
        result = self.call("phase-4-mentors", f"{HELPER.as_posix()} fingerprint")
        self.assertEqual(result.returncode, 0, result.stderr)
        digest = result.stdout.strip()
        self.assertRegex(digest, r"^[a-f0-9]{64}$")
        return digest

    def lock(self):
        return self.call("phase-4-mentors", f"{HELPER.as_posix()} lock")

    def reviews(self):
        self.studies()
        digest = self.fingerprint()
        records = {}
        for mentor in ("hegyi", "garami"):
            f = "docs/mentor_prompts/" + mentor + "_task_prompt.md"
            record = json_pattern((ROOT / f).read_text(encoding="utf-8-sig"))
            filled = {"project": "trial", "session_id": mentor + "-fixture", "timestamp_utc": "2025-06-06T14:00:00Z",
                      "overall_score": 26, "verdict": "APPROVED", "reviewed_hypothesis_hash": digest,
                      "socratic_question": "Which differences between study groups affect the endpoint at day ten?"}
            for key, value in filled.items():
                self.assertIn(key, record)
                record[key] = value
            record["scores"] = dict(zip(record["scores"], (5,6,7,8), strict=True))
            records[mentor] = record
            self.write(self.project / "docs" / f"mentor_{mentor}_review.json", record)
        return records

    def test_orchestrator_checks_the_requested_project_and_target(self):
        status = self.call("orchestrate", "src/check_phase_gate.py", **{"<target>": "4"})
        self.assertIn("[trial]", status.stdout)
        args = command("orchestrate", 'src/check_phase_gate.py --project "<slug>" --target-phase',
                       **{"<slug>": "trial", "<target>": "4"})
        result = run(args, self.root)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("poolability_matrix.json", result.stdout)
        self.assertNotIn("[control]", result.stdout)

    def test_phase_three_cannot_advance_a_counter_without_the_matrix(self):
        result = self.phase_gate(3)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("poolability_matrix.json", result.stdout)

    def test_phase_three_requires_three_distinct_cohorts_on_the_same_endpoint(self):
        matrix = self.studies()
        self.assertEqual(self.phase_gate(3).returncode, 0)
        last = matrix["studies"][-1]
        last["cohort_database_id"] = matrix["studies"][0]["cohort_database_id"]
        self.write(self.matrix, matrix)
        self.assertEqual(self.phase_gate(3).returncode, 1)
        last.update(cohort_database_id="third", primary_outcome_exact="Endpoint at day 30")
        self.write(self.matrix, matrix)
        self.assertEqual(self.phase_gate(3).returncode, 1)

    def test_both_prompt_outputs_lock_once_and_open_phase_five(self):
        self.reviews()
        before = self.registry.read_bytes()
        digest = self.fingerprint()
        self.assertEqual(self.registry.read_bytes(), before)
        first = self.lock()
        self.assertEqual(first.returncode, 0, first.stderr)
        state = json.loads(self.registry.read_bytes())
        self.assertEqual(state["projects"]["trial"]["locked_hypothesis_hash"], digest)
        self.assertEqual(state["projects"]["control"], self.control)
        after = self.registry.read_bytes()
        self.assertEqual(self.lock().returncode, 0)
        self.assertEqual(self.registry.read_bytes(), after)
        self.assertEqual(self.phase_gate(4).returncode, 0)

    def test_the_two_prompt_schemas_match_the_actual_gate(self):
        from src.check_phase_gate import _validate_mentor_review_json
        for mentor in ("hegyi", "garami"):
            with self.subTest(mentor=mentor):
                f = ROOT / "docs/mentor_prompts" / f"{mentor}_task_prompt.md"
                doc = json_pattern(f.read_text(encoding="utf8"))
                for key in ("project", "session_id", "timestamp_utc", "overall_score", "verdict", "reviewed_hypothesis_hash"):
                    self.assertIn(key, doc)
                doc.update(project="trial", session_id=mentor, timestamp_utc="2025-01-01T00:00:00Z",
                           overall_score=24, verdict="APPROVED",
                           socratic_question="How will the proposed outcome be measured in each individual study?")
                doc["scores"] = dict.fromkeys(doc["scores"], 6)
                file = self.project / "docs" / (mentor+".json")
                self.write(file, doc)
                ok, _, why = _validate_mentor_review_json(str(file),mentor,"trial",24)
                self.assertTrue(ok, why)

    def test_flags_do_not_override_rejection_missing_score_or_same_session(self):
        records = self.reviews()
        file = self.project / "docs/mentor_garami_review.json"
        before = self.registry.read_bytes()
        for mismatch in ({"verdict": "REJECTED"}, {"verdict": "REVISION_NEEDED"},
                         {"session_id": records["hegyi"]["session_id"]}, {"overall_score": 27},
                         {"session_id": " " + records["hegyi"]["session_id"]}, {"locked": False},
                         {"timestamp_utc": "2025-06-06T14:00:00"},
                         {"reviewed_hypothesis_hash": "1"*64}):
            with self.subTest(mismatch=mismatch):
                self.write(file, {**records["garami"], **mismatch})
                self.assertEqual(self.lock().returncode, 1)
                self.assertEqual(self.registry.read_bytes(), before)
        self.write(file, records["garami"])
        del self.trial["gates"]["phase_4"]["garami_score"]
        self.save()
        self.assertEqual(self.lock().returncode, 1)

    def test_reviewed_version_and_existing_locks_cannot_be_overwritten(self):
        self.reviews()
        self.trial["inclusion_criteria"] = "Changed after the two packets were issued"
        self.save()
        before = self.registry.read_bytes()
        self.assertEqual(self.lock().returncode, 1)
        self.assertEqual(self.registry.read_bytes(), before)
        self.trial.pop("inclusion_criteria")
        for version in (1, 2):
            with self.subTest(version=version):
                self.trial.update(hypothesis_hash_version=version, locked_hypothesis_hash="0"*64)
                self.save()
                before = self.registry.read_bytes()
                self.assertEqual(self.lock().returncode, 1)
                self.assertEqual(self.registry.read_bytes(), before)

    def test_failed_recheck_leaves_the_hypothesis_unlocked(self):
        self.reviews()
        matrix = json.loads(self.matrix.read_bytes())
        matrix["studies"][2]["survives_phase4_socratic"] = False
        self.write(self.matrix, matrix)
        before = self.registry.read_bytes()
        self.assertEqual(self.phase_gate(3).returncode, 0)
        self.assertEqual(self.lock().returncode, 1)
        self.assertEqual(self.registry.read_bytes(), before)
        self.assertEqual(self.phase_gate(4).returncode, 1)
