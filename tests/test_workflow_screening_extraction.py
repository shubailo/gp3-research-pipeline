"""Run the five published workflows on temporary projects, including their negative gates."""
import csv
import io
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import fitz
from src import citation_verifier, deduplicate_exports
from test_pipeline_hardening import _valid_prospero_draft_text

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / ".agent/workflows"
HELPER = ".agent/scripts/screening_handoff.py"


def instruction(name, prefix, marker="", **tokens):
    source = (WF / (name + ".md")).read_text(encoding="utf-8-sig")
    for line in source.splitlines():
        line = line.strip()
        if line.startswith("python " + prefix) and marker in line:
            for key, value in tokens.items():
                line = line.replace("<" + key + ">", value)
            return shlex.split(line)[1:]
    raise AssertionError(f"Missing executable instruction: {name}, {prefix}, {marker}")


def read_csv(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def save_csv(path, rows, fields=None):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fields or list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


class WorkflowAudit(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.project = self.root / "projects/alpha"
        self.lit = self.project / "literature"
        self.exports = self.lit / "exports"
        self.exports.mkdir(parents=True)
        self.round = self.project / "results/screening/r01"
        shutil.copytree(ROOT / "src", self.root / "src",
                        ignore=shutil.ignore_patterns("archive", "__pycache__", "*.pyc"))
        if (ROOT / HELPER).exists():
            (self.root / HELPER).parent.mkdir(parents=True)
            shutil.copyfile(ROOT / HELPER, self.root / HELPER)
        (self.root / "data").mkdir()
        self.tokens = dict(slug="alpha", round="r01", study_id="Study_A", revision="rev1",
                           project_slug="alpha", projekt_slug="alpha", project="alpha")

    def run_cli(self, args, ok=True):
        run = subprocess.run([sys.executable, "-X", "utf8", "-B", *args], cwd=self.root,
                             env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1", PYTHONUTF8="1"),
                             capture_output=True, encoding="utf-8", timeout=60)
        if ok:
            self.assertEqual(run.returncode, 0, run.stdout + run.stderr)
        else:
            self.assertNotEqual(run.returncode, 0, run.stdout + run.stderr)
        return run.stdout + run.stderr

    def step(self, name, prefix, ok=True, marker="", **tokens):
        args = instruction(name, prefix, marker, **(self.tokens | tokens))
        return self.run_cli(args, ok)

    def dedup(self, ok=True):
        return self.step("phase-6-dedup", "src/run_pipeline.py deduplicate", ok)

    def handoff(self, action, ok=True):
        name = "screening-nlp" if action == "revise" else "phase-7-screening"
        return self.step(name, HELPER + " " + action, ok)

    def records(self, count=10):
        titles = ["Blue bird census", "Blue lake survey", "Green forest map", "Golden stone",
                  "Winter field notes", "River crossing", "Summer weather", "Cloud layers",
                  "Water sample", "Ocean current"]
        with (self.exports / "scopus.ris").open("w", encoding="utf-8") as stream:
            for title in titles[:count]:
                stream.write(f"TY  - JOUR\nTI  - {title}\nAB  - Field notes for {title}.\nER  - \n\n")
        self.dedup()

    def ballots(self, left, right):
        self.records(len(left))
        self.handoff("prepare")
        for file, labels in (("r1", left), ("r2", right)):
            path = self.round / (file + ".csv")
            rows = read_csv(path)
            self.assertEqual(len(rows), len(labels))
            for row, label in zip(rows, labels):
                row.update(reviewer=file, decision={"I":"INCLUDE","E":"EXCLUDE","U":"UNSURE"}[label])
            save_csv(path, rows)

    def ranking(self, ok=True):
        return self.step("screening-nlp", "src/ai_screener.py", ok)

    def test_protocol_generation_preserves_manually_approved_draft(self):
        protocol = self.project / "protocol"
        protocol.mkdir()
        (self.project / "PROJECT.md").write_text("P: Survey sites\nE: Spring visits\nO: Recorded observations\n")
        draft = protocol / "PROSPERO_DRAFT.md"
        original = _valid_prospero_draft_text()
        draft.write_text(original, encoding="utf-8")
        self.step("phase-5-protocol", "src/run_pipeline.py compile-prospero")
        self.assertEqual(draft.read_text(encoding="utf-8"), original)
        self.assertTrue((protocol / "candidates/rev1.md").is_file())
        self.step("phase-5-protocol", "src/run_pipeline.py validate-prospero")

    def test_protocol_claim_gate_rejects_mismatched_effect(self):
        (self.project / "PROTOCOL.md").write_text("OR = 2.50 (PMID: 12345678)\n")
        args = instruction("phase-5-protocol", "src/citation_verifier.py", **self.tokens)
        old_cwd = Path.cwd()
        try:
            os.chdir(self.root)
            with (patch.object(citation_verifier, "WORKSPACE_ROOT", str(self.root)),
                  patch.object(citation_verifier, "fetch_pubmed_summary", return_value={"title":"Fixture"}),
                  patch.object(citation_verifier, "fetch_pubmed_abstracts", return_value={"12345678":"OR 1.30"}),
                  patch.object(sys, "argv", args + ["--delay", "0"]), redirect_stdout(io.StringIO()),
                  self.assertRaises(SystemExit) as result):
                citation_verifier.main()
        finally:
            os.chdir(old_cwd)
        self.assertEqual(result.exception.code, 1)
        receipt = json.loads((self.project / "protocol/citation_audit_all.json").read_text(encoding="utf-8"))
        self.assertEqual(receipt["results"][0]["status"], "MISMATCH")

    def test_release_rechecks_disk_even_for_legacy_project(self):
        state = {"projects":{"alpha":{"current_phase":5, "gates":{}}}}
        (self.root / "data/project_state.json").write_text(json.dumps(state))
        output = self.step("phase-5-protocol", "src/check_phase_gate.py", ok=False)
        self.assertIn("Current protocol validation", output)
        (self.project / "PROTOCOL.md").write_text("# Protocol\n")
        self.step("phase-5-protocol", "src/prisma_trace_reporter.py")
        self.assertIn("protocol", (self.project / "PRISMA_trAIce_REPORT.md").read_text(encoding="utf-8"))
        output = self.step("phase-5-protocol", "src/validate_protocol.py", ok=False)
        self.assertIn("FAIL", output)

    def test_mixed_or_truncated_exports_do_not_replace_receipt(self):
        self.records(2)
        receipt = self.lit / "PRISMA_FLOW_DATA.json"
        before = receipt.read_bytes()
        for name, body in (("other.csv", "title\nExtra\n"), ("empty.ris", ""),
                           ("cut.ris", "TY  - JOUR\nTI  - A title\n"), ("bad.nbib", "garbage\n")):
            path = self.exports / name
            path.write_text(body)
            self.assertIn(name, self.dedup(ok=False))
            self.assertEqual(before, receipt.read_bytes())
            path.unlink()
        (self.exports / "pubmed.nbib").write_text("PMID- 12345678\nTI  - Blue bird census\n")
        self.dedup()
        receipt = json.loads(receipt.read_text())
        self.assertEqual(receipt["input_files"], {"pubmed.nbib":1, "scopus.ris":2})
        self.assertEqual(receipt["total_raw"], 3)

    def test_partial_publish_restores_previous_bundle_and_report_handoff(self):
        self.records(2)
        names = ("deduplicated_records.ris", "deduplicated_records.csv", "PRISMA_2020_FLOW_REPORT.md",
                 "PRISMA_FLOW_DATA.json")
        before = {name:(self.lit / name).read_bytes() for name in names}
        self.assertIn(b"phase-7-screening.md", before["PRISMA_2020_FLOW_REPORT.md"])
        (self.exports / "extra.ris").write_text("TY  - JOUR\nTI  - Extra site\nER  - \n")
        replace = os.replace
        def locked_destination(source, target):
            if Path(source).name == "PRISMA_FLOW_DATA.json":
                raise PermissionError("Receipt temporarily locked")
            return replace(source, target)
        with patch.object(deduplicate_exports.os, "replace", side_effect=locked_destination), redirect_stdout(io.StringIO()):
            code = deduplicate_exports.run_deduplication_pipeline(self.exports, self.lit, "alpha", strict_input=True)
        self.assertEqual(code, 1)
        self.assertEqual(before, {name:(self.lit / name).read_bytes() for name in names})

    def test_required_benchmark_identity_and_parse_failure_block_publication(self):
        self.records(2)
        bench = self.lit / "benchmarks.json"
        receipt = self.lit / "PRISMA_FLOW_DATA.json"
        before = receipt.read_bytes()
        for data in ("?", "[]", json.dumps([{"pmid":"99999999", "title":"Blue bird census"}])):
            bench.write_text(data)
            self.dedup(ok=False)
            self.assertEqual(receipt.read_bytes(), before)
        bench.write_text(json.dumps([{"title":"Blue bird census"}]))
        self.dedup()
        self.assertEqual(json.loads(receipt.read_text())["benchmark_recovery"]["recovered"], 1)

    def test_changed_corpus_and_repeated_prepare_preserve_votes(self):
        self.ballots("IE", "IE")
        path = self.round / "r1.csv"
        before = path.read_bytes()
        self.handoff("prepare", ok=False)
        self.assertEqual(path.read_bytes(), before)
        source = self.lit / "deduplicated_records.csv"
        source.write_bytes(source.read_bytes().replace(b"Blue bird", b"Grey bird"))
        self.assertIn("receipt", self.handoff("finalize", ok=False))
        self.assertFalse((self.round / "accepted").exists())

    def test_missing_duplicate_foreign_or_same_reviewer_ballots_block(self):
        self.ballots("IE", "IE")
        path = self.round / "r2.csv"
        rows = read_csv(path)
        for change in ({"decision":""}, {"id":rows[1]["id"]}, {"project":"beta"},
                       {"round":"r99"}, {"source_sha256":"wrong"}):
            save_csv(path, [dict(rows[0], **change), rows[1]])
            self.handoff("finalize", ok=False)
        save_csv(path, rows[:1])
        self.handoff("finalize", ok=False)
        save_csv(path, [dict(row, reviewer="R1") for row in rows])
        self.assertIn("distinct", self.handoff("finalize", ok=False))
        self.assertFalse((self.round / "accepted").exists())

    def test_kappa_low_and_undefined_do_not_release_candidates(self):
        self.ballots("IE", "EI")
        self.assertIn("Kappa -1", self.handoff("finalize", ok=False))
        for name in ("r1.csv", "r2.csv"):
            path = self.round / name
            save_csv(path, [dict(r, decision="INCLUDE") for r in read_csv(path)])
        self.assertIn("undefined", self.handoff("finalize", ok=False))
        self.assertFalse((self.round / "accepted").exists())

    def test_adjudication_publishes_once_and_preserves_both_votes(self):
        self.ballots("IIIIIEEEEE", "IIIIEEEEEE")
        self.handoff("finalize", ok=False)
        self.assertFalse((self.round / "accepted").exists())
        path = self.round / "r3.csv"
        rows = read_csv(path)
        self.assertEqual(len(rows), 1)
        rows[0].update(reviewer="r1", decision="INCLUDE", reason="Verified against criteria")
        save_csv(path, rows)
        self.assertIn("third", self.handoff("finalize", ok=False))
        rows[0]["reviewer"] = "r3"
        save_csv(path, rows)
        self.handoff("finalize")
        out = self.round / "accepted"
        first = {p.name:p.read_bytes() for p in out.iterdir()}
        self.handoff("finalize")
        self.assertEqual(first, {p.name:p.read_bytes() for p in out.iterdir()})
        counts = json.loads((out / "screening_counts.json").read_text())
        self.assertAlmostEqual(counts["kappa"], .8)
        self.assertEqual((counts["records_screened"], counts["records_excluded"],
                          len(read_csv(out / "full_text_candidates.csv"))), (10, 5, 5))
        row = next(r for r in read_csv(out / "screening_decisions.csv") if r["adjudicator"] == "r3")
        self.assertEqual((row["r1_vote"], row["r2_vote"], row["decision"]), ("INCLUDE","EXCLUDE","INCLUDE"))

    def test_ranking_and_tier2_update_keep_ids_counts_and_original_votes(self):
        self.ballots("IE", "IE")
        self.handoff("finalize")
        self.ranking()
        queue = self.round / "nlp/tier2_review_queue.csv"
        original = queue.read_bytes()
        self.ranking(ok=False)
        self.assertEqual(original, queue.read_bytes())
        rows = read_csv(queue)
        self.assertEqual([r["id"] for r in rows], ["2"])
        rows[0].update(reviewer="reviewer3", reason="Full text needed", decision="INCLUDE")
        save_csv(self.round / "tier2_decisions.csv", rows)
        self.handoff("revise")
        summary = json.loads((self.round / "reviewed/screening_counts.json").read_text())
        self.assertEqual((summary["records_excluded"], summary["reports_sought_for_retrieval"]), (0, 2))
        self.assertEqual(summary["kappa"], 1)
        decisions = read_csv(self.round / "reviewed/screening_decisions.csv")
        self.assertEqual(decisions[1]["original_decision"], "EXCLUDE")
        queue.write_bytes(original + b"\n")
        self.assertIn("receipt", self.handoff("revise", ok=False))

    def test_nlp_missing_project_cannot_fall_back_to_another_study(self):
        elsewhere = self.root / "projects/meta_hyperglycaemia/data/CTM_Screening_Decisions_2981.csv"
        elsewhere.parent.mkdir(parents=True)
        save_csv(elsewhere, [dict(title="Reference", decision="INCLUDE", abstract="shared word"),
                             dict(title="Candidate", decision="EXCLUDE", abstract="shared word")])
        msg = self.run_cli(["src/ai_screener.py", "--project", "alpha"], ok=False)
        self.assertIn("alpha", msg)
        self.assertNotIn(str(elsewhere), msg)
        self.assertFalse((self.project / "results/ranked_exclude_candidates.csv").exists())

    def test_nlp_handles_empty_queue_and_missing_reference(self):
        out = self.round / "accepted"
        out.mkdir(parents=True)
        path = out / "screening_decisions.csv"
        row = dict(project="alpha", round="r01", source_sha256="fixture", id="01",
                   title="Ocean field notes", abstract="Field trip", decision="EXCLUDE")
        save_csv(path, [row])
        self.ranking(ok=False)
        self.assertFalse((self.round / "nlp").exists())
        save_csv(path, [dict(row, decision="INCLUDE")])
        self.ranking()
        self.assertEqual(read_csv(self.round / "nlp/tier2_review_queue.csv"), [])

    def test_extraction_gate_rejects_pending_then_accepts_page_verified_quote(self):
        path = self.project / "pdfs/Study_A.pdf"
        path.parent.mkdir()
        with fitz.open() as doc:
            page = doc.new_page()
            page.insert_text((50, 60), "Observation count 38")
            doc.save(path)
        template = Path("data/wiki/templates/Data_extraction_template_v9.xlsx")
        (self.root / template).parent.mkdir(parents=True)
        shutil.copyfile(ROOT / template, self.root / template)
        study = self.root / "data/wiki/alpha/studies"
        payload = study / "_extractions/Study_A.json"
        payload.parent.mkdir(parents=True)
        item = dict(field_key="basic_layout.col_10_mean", variable_name="Observation count", is_numeric=True,
                    page=1, location="Table 1", value=38, category="POPULATION_DEMO", confidence="HIGH",
                    verbatim_quote="Absent quote")
        data = dict(project="alpha", study_id="Study_A", extractions=[item])
        self.step("extraction-ai-read", "src/extraction_assistant.py")
        def ingest(ok):
            payload.write_text(json.dumps(data))
            return self.step("extraction-ai-read", "src/extraction_assistant.py", ok, marker="--ingest-extraction")
        self.assertIn("pending review", ingest(False))
        self.assertIn("REQUIRES_VERIFICATION", (study / "Study_A.md").read_text(encoding="utf-8"))
        item["verbatim_quote"] = "Observation count 38"
        ingest(True)
        with fitz.open(study / "annotated_pdfs/Study_A_annotated.pdf") as annotated:
            self.assertEqual(len(list(annotated[0].annots())), 1)
        previous = (study / "Study_A.md").read_bytes()
        for key in ("project", "study_id"):
            original = data[key]
            data[key] = "different"
            ingest(False)
            data[key] = original
            self.assertEqual((study / "Study_A.md").read_bytes(), previous)
        del data["project"]
        ingest(False)
        data["project"] = "alpha"
        path.unlink()
        ingest(False)

    def test_ingest_without_highlight_cannot_silently_create_a_template(self):
        args = ["src/extraction_assistant.py", "--project", "alpha", "--study", "Study_A",
                "--ingest-extraction", "missing.json"]
        self.run_cli(args, ok=False)
        self.assertFalse((self.root / "data/wiki/alpha/studies/Study_A.md").exists())
