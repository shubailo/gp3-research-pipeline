"""Fourth GP3 audit: input-to-artifact regression cases using temporary research fixtures."""
import copy
import csv
import hashlib
import io
import json
import math
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import fitz
from openpyxl import Workbook

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from src import template_prompt_generator as template
from src import extraction_assistant as assistant
from src import figure_digitizer as figure


class Round4(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.dir = Path(temp.name)

    def cli(self, script, *args):
        return subprocess.run([sys.executable, "-X", "utf8", "-B", str(ROOT/"src"/script), *map(str,args)],
                              cwd=self.dir, capture_output=True, encoding="utf8", timeout=45)

    def payload(self, value=38, **changes):
        row = dict(field_key="basic_layout.col_10_mean", variable_name="Gestational age", is_numeric=True,
                   verbatim_quote="Gestational age 38 weeks", location="Table 1", page=1,
                   value=value, category="POPULATION_DEMO", confidence="HIGH")
        row.update(changes)
        return dict(project="fixture", study_id="Study_A", extractions=[row])

    def test_schema_enforces_template_type_and_column(self):
        validator = template.ExtractionResponseValidator("fixture")
        for changes in (dict(is_numeric=False, value="about forty"), dict(field_key="no_such_field"),
                        dict(sheet="other sheet"), dict(value=True), dict(value=float("nan"))):
            with self.subTest(changes=changes):
                self.assertFalse(validator.validate(self.payload(**changes))["is_valid"])
        for payload in ({}, [], {"extractions": [None]}):
            with self.subTest(payload=payload):
                self.assertFalse(validator.validate(payload)["is_valid"])

    def test_schema_keeps_input_and_normalizes_export(self):
        validator = template.ExtractionResponseValidator("fixture")
        data = self.payload(value="38,5")
        original = copy.deepcopy(data)
        first = validator.validate(data)
        self.assertEqual(data, original)
        self.assertEqual(first, validator.validate(data))
        self.assertEqual(first["highlights"][0]["extracted_value"], "38.5")

    def test_schema_detects_missing_sheet_and_rightmost_column(self):
        path = self.dir/"custom.xlsx"
        wb = Workbook()
        wb.active.title = "Custom"
        wb.active["AA3"] = "Local outcome"
        wb.save(path)
        with self.assertRaises(ValueError):
            template.ExtractionTemplateParser(str(path)).parse(["Custom","Missing"])
        fields = template.ExtractionTemplateParser(str(path)).parse(["Custom"])["Custom"]
        self.assertIn(27, [f["col_idx"] for f in fields])

    def test_prompt_example_only_contains_selected_sheet(self):
        generator = template.TemplatePromptGenerator("fixture","Study_A",selected_sheets=["QUIPS"])
        prompt = generator.generate_user_prompt("Fixture source")
        schema = json.loads(prompt.split("```json\n")[1].split("\n```")[0])
        self.assertEqual({row["sheet"] for row in schema["extractions"]},{"QUIPS"})

    def test_schema_ratio_metadata_and_dispersion_types(self):
        fields = template.ExtractionTemplateParser().parse(["ORs - RRs"])["ORs - RRs"]
        types = {v["col_idx"]:v["data_type"] for v in fields}
        self.assertEqual((types[8],types[19],types[29]), ("numeric","string","string"))

    def test_missing_quote_is_not_replaced_with_variable_name(self):
        result = template.ExtractionResponseValidator("fixture").validate(self.payload(verbatim_quote=""))
        h = result["highlights"][0]
        self.assertEqual(h["search_span"], "")
        self.assertEqual(h["status"], "REQUIRES_VERIFICATION")

    def test_validation_cli_rejects_without_overwriting(self):
        source, target = self.dir/"input.json", self.dir/"highlights.json"
        target.write_text("previous")
        for data in (self.payload(value="broken"), dict(self.payload(), study_id="Other")):
            source.write_text(json.dumps(data))
            run = self.cli("template_prompt_generator.py", "--project", "fixture", "--study", "Study_A",
                           "--validate-response", source, "--output-highlights", target)
            self.assertNotEqual(run.returncode,0)
            self.assertEqual(target.read_text(), "previous")

    def test_explicit_missing_source_and_invalid_project_rules_block(self):
        target = self.dir/"prompt.md"
        result = self.cli("template_prompt_generator.py","--study","A","--project","fixture",
                          "--text-file",self.dir/"missing.txt","--output-prompt",target)
        self.assertNotEqual(result.returncode,0)
        self.assertFalse(target.exists())
        rules = self.dir/"data/wiki/fixture/plausibility_ranges.json"
        rules.parent.mkdir(parents=True)
        rules.write_text('{"ranges":{"age":{"min":40,"max":20}}}')
        with patch.object(template,"WORKSPACE_DIR",str(self.dir)), self.assertRaises(ValueError):
            template.PlausibilityManager("fixture")

    def source(self, lines=("Gestational age 38 weeks",)):
        path = self.dir/"projects/fixture/pdfs/Study_A.pdf"
        path.parent.mkdir(parents=True,exist_ok=True)
        with fitz.open() as pdf:
            page = pdf.new_page()
            for n, line in enumerate(lines):
                page.insert_text((40,60+30*n),line)
            pdf.save(path)
        return path

    def ingest(self, data, interactive=False, auto=False):
        file = self.dir/"input.json"
        file.write_text(json.dumps(data))
        with patch.object(assistant, "WORKSPACE_DIR", str(self.dir)), redirect_stdout(io.StringIO()):
            return assistant.run_highlight_pipeline("Study_A","fixture",interactive,auto,str(file))

    @property
    def folder(self):
        return self.dir/"data/wiki/fixture/studies"

    def test_missing_or_invalid_ingest_never_creates_sample_data(self):
        self.source()
        self.folder.mkdir(parents=True)
        dossier = self.folder/"Study_A.md"
        for args in (None, {"study_id":"Other","extractions":[]}, self.payload(value="bad")):
            dossier.write_text("Existing researcher notes.", encoding="utf8")
            with patch.object(assistant, "WORKSPACE_DIR", str(self.dir)), redirect_stdout(io.StringIO()):
                with self.subTest(payload=args), self.assertRaises((ValueError,FileNotFoundError)):
                    if args is None:
                        assistant.run_highlight_pipeline("Study_A","fixture",False,False,None)
                    else:
                        self.ingest(args)
            self.assertEqual(dossier.read_text(encoding="utf8"),"Existing researcher notes.")
            self.assertFalse((self.folder/"_resolutions/Study_A.json").exists())

    def test_pdf_resolution_is_scoped_and_unambiguous(self):
        wrong = self.dir/"data/pdfs/other/Study_A.pdf"
        wrong.parent.mkdir(parents=True)
        wrong.touch()
        with patch.object(assistant,"WORKSPACE_DIR",str(self.dir)):
            self.assertEqual(assistant.check_source_availability(None,"fixture","Study_A")[0],"MISSING")
            right = self.source()
            self.assertEqual(Path(assistant.check_source_availability(None,"fixture","Study_A")[1]),right)
            duplicate = right.parent/"another"/right.name
            duplicate.parent.mkdir()
            shutil.copy(right,duplicate)
            with self.assertRaises(ValueError):
                assistant.check_source_availability(None,"fixture","Study_A")

    def test_pdf_resolution_alphanumeric_master_id(self):
        source = self.source()
        named = source.with_name("publication.pdf")
        source.rename(named)
        master = self.dir/"results/fixture/fulltext_screening_master_325.xlsx"
        master.parent.mkdir(parents=True)
        book = Workbook()
        for r, sid in enumerate(("Unrelated_ID","Study_A"),2):
            book.active.cell(r,1,sid)
            book.active.cell(r,14,named.name)
        book.save(master)
        with patch.object(assistant,"WORKSPACE_DIR",str(self.dir)):
            hit = assistant.check_source_availability(None,"fixture","Study_A")
        self.assertEqual(Path(hit[1]),named)

    def test_batch_leaves_ambiguities_for_human(self):
        self.source()
        self.ingest(self.payload(confidence="LOW"), auto=True)
        self.assertFalse((self.folder/"_resolutions/Study_A.json").exists())
        self.assertIn("REQUIRES_VERIFICATION",(self.folder/"Study_A.md").read_text(encoding="utf8"))

    def test_human_decision_bound_to_current_evidence(self):
        self.source()
        with patch("builtins.input",return_value="confirmed 38"):
            self.ingest(self.payload(confidence="LOW"),interactive=True)
        ledger = self.folder/"_resolutions/Study_A.json"
        first = ledger.read_bytes()
        self.ingest(self.payload(confidence="LOW"))
        self.assertIn("confirmed 38",(self.folder/"Study_A.md").read_text(encoding="utf8"))
        self.ingest(self.payload(value=39,confidence="LOW"))
        self.assertNotIn("confirmed 38",(self.folder/"Study_A.md").read_text(encoding="utf8"))
        self.assertEqual(ledger.read_bytes(),first)

    def test_corrupt_decision_ledger_survives_retry(self):
        self.source()
        ledger = self.folder/"_resolutions/Study_A.json"
        ledger.parent.mkdir(parents=True)
        ledger.write_text("incomplete")
        with self.assertRaises(ValueError):
            self.ingest(self.payload(confidence="LOW"),auto=True)
        self.assertEqual(ledger.read_text(),"incomplete")

    def test_partial_or_repeated_quote_cannot_be_high_confidence(self):
        src = self.source(["Gestational age 25 weeks","Gestational age 25 weeks"])
        for quote in ("Gestational age 38 weeks", "Gestational age 25 weeks"):
            self.ingest(self.payload(verbatim_quote=quote))
            note = (self.folder/"Study_A.md").read_text(encoding="utf8")
            self.assertIn("REQUIRES_VERIFICATION",note)
            with fitz.open(self.folder/"annotated_pdfs/Study_A_annotated.pdf") as doc:
                self.assertEqual(list(doc[0].annots() or ()),[])
        self.assertTrue(src.is_file())

    def axis(self):
        return figure.AxisCalibration("linear", [{"value":v,"coord":v*1000} for v in (0,1,2)])

    def point(self, values, text=None, page=1):
        axis=self.axis()
        spec=dict(study_id="Study_A",variable_canonical="effect",figure_label="F1",page_number=page,
                  figure_bbox=[0,0,50,50],series="A")
        return figure.extract_forest_plot_datapoint(spec,axis,*(axis.value_to_coord(v) for v in values),
                                                   reported_text=text)

    def test_axis_requires_three_distinct_finite_ticks(self):
        for values in ((0,0,2),(0,float("nan"),2)):
            with self.subTest(values=values),self.assertRaises(figure.FigureDigitizerError):
                figure.AxisCalibration("linear",[dict(coord=i*10,value=v) for i,v in enumerate(values)],100)
        with self.assertRaises(figure.FigureDigitizerError):
            figure.AxisCalibration("linear",[dict(coord=i,value=i) for i in (1,2,3)],float("nan"))

    def test_axis_rejects_zero_page(self):
        with fitz.open() as doc:
            doc.new_page()
            with self.assertRaises(ValueError):
                figure.render_digitizer_crop(doc,0,[0,0,50,50],self.axis(),{})

    def test_crosscheck_interval_endpoints_and_full_precision(self):
        with self.assertRaises(figure.CrossCheckMismatchError):
            self.point((1,0.8,1.2),"1.00 (0.10 - 4.00)")
        with self.assertRaises(figure.InconsistentConfidenceIntervalError):
            self.point((1.003,1.004,2))
        self.assertGreater(self.point((0.002,0.001,0.003))["estimate"]["point"],0)

    def test_crosscheck_signed_and_zero_estimates(self):
        for values,text in (((-1,-2,-0.5),"-1 (-2 to -0.5)"),((0,-1,1),"0 (-1 to 1)")):
            with self.subTest(text=text):
                result=self.point(values,text)["cross_check"]
                self.assertEqual(result["status"],"VERIFIED_AGAINST_TEXT")
                self.assertEqual(result["parsed_point"],values[0])
        self.assertNotEqual(self.point((1,0.8,1.2),page=1)["context_sha256"],
                            self.point((1,0.8,1.2),page=2)["context_sha256"])

    def wiki_sources(self, screening=(), rob_rows=(), primary=None):
        scripts=self.dir/"src"
        scripts.mkdir(exist_ok=True)
        shutil.copy(ROOT/"src/generate_study_wiki.py",scripts)
        inputs=self.dir/"results/neonatal_antibiotics"
        inputs.mkdir(parents=True,exist_ok=True)
        book=Workbook()
        book.active.title="Primary_Data_Extraction"
        headers=["Study_ID","First_Author","Year","DOI","Title","Fungal_Prolonged_c_N","Reviewer_1"]
        book.active.append(headers)
        for row in primary or [("A","Allen",2020,"10.1234/a","Original title",42,"Dr Reviewer")]:
            book.active.append(row)
        ratings=book.create_sheet("Risk_of_Bias_Assessment")
        ratings.append(["Study_ID","Tool_Used","OVERALL_RISK_OF_BIAS"])
        for row in rob_rows:
            ratings.append(row)
        book.save(inputs/"Data_Extraction_Template_Neonatal_ABX.xlsx")
        records=Workbook()
        records.active.title="All_Screened_Records"
        records.active.append(["DOI","Title","PMID"])
        for row in screening:
            records.active.append(row)
        records.save(inputs/"full_screening_review.xlsx")

    def wiki(self, name="__main__", hits=()):
        response=json.dumps({"esearchresult":{"count":str(len(hits)),"idlist":list(hits)}}).encode()
        with patch("urllib.request.urlopen",side_effect=lambda *a,**k:io.BytesIO(response)), \
                patch.object(sys,"argv",["generate_study_wiki.py"]), patch.object(sys,"path",list(sys.path)), \
                redirect_stdout(io.StringIO()):
            runpy.run_path(str(self.dir/"src/generate_study_wiki.py"),run_name=name)
        return self.dir/"data/wiki/neonatal_antibiotics/studies/Allen_2020.md"

    def test_wiki_import_has_no_output(self):
        self.wiki_sources()
        self.assertFalse(self.wiki("library_import").exists())

    def test_wiki_regeneration_preserves_reviewed_provenance(self):
        self.wiki_sources()
        file=self.wiki()
        with file.open("a",encoding="utf8") as out:
            out.write("\n## 8. Provenance Log\nHuman-reviewed passage.\n")
        self.wiki()
        self.assertIn("Human-reviewed passage.",file.read_text(encoding="utf8"))
        modified = file.read_text(encoding="utf8").replace("Original title","Manually corrected title")
        file.write_text(modified,encoding="utf8")
        with self.assertRaises(ValueError):
            self.wiki()
        self.assertEqual(file.read_text(encoding="utf8"),modified)
        file.write_text("Researcher's independent draft.",encoding="utf8")
        with self.assertRaises(ValueError):
            self.wiki()
        self.assertEqual(file.read_text(encoding="utf8"),"Researcher's independent draft.")

    def test_wiki_missing_rob_never_inherits_neighbour_or_clinical_default(self):
        self.wiki_sources(rob_rows=[("X","OTHER TOOL","OTHER VERDICT")])
        text=self.wiki().read_text(encoding="utf8")
        self.assertNotIn("OTHER VERDICT",text)
        self.assertNotIn("Culture-Negative",text)
        self.assertIn("Original title",text)
        self.assertNotIn("Dr Reviewer",text)
        self.assertIn("**NR**",text)

    def test_wiki_rob_source_is_actual_sheet_row(self):
        self.wiki_sources(rob_rows=[("X","OTHER TOOL","OTHER VERDICT"),("A","QUIPS","A verdict")])
        text=self.wiki().read_text(encoding="utf8")
        self.assertIn("A verdict",text)
        self.assertIn("Risk_of_Bias_Assessment!Row3",text)
        self.wiki_sources(rob_rows=[("A","QUIPS","low"),("A","QUIPS","high")])
        with self.assertRaises(ValueError):
            self.wiki()

    def test_wiki_conflicting_pmid_is_unresolved(self):
        self.wiki_sources(screening=[("10.1234/a","Original title","111"),("10.1234/a","Other","222")])
        text=self.wiki().read_text(encoding="utf8")
        self.assertNotIn("[PMID:",text)
        self.wiki_sources(screening=[("10.9999/b","Original title","333")])
        text=self.wiki(hits=["444","555"]).read_text(encoding="utf8")
        self.assertNotIn("[PMID:",text)

    def test_wiki_doi_url_resolves_without_network(self):
        self.wiki_sources(screening=[("https://doi.org/10.1234/A","Canonical","12345")])
        text=self.wiki().read_text(encoding="utf8")
        self.assertIn("[PMID: 12345]",text)
        self.assertIn("Canonical",text)

    def submodule(self):
        # Historical module creates a results directory on import. Keep it in the fixture.
        with patch.object(sys,"path",list(sys.path)):
            previous=os.getcwd()
            try:
                os.chdir(self.dir)
                return runpy.run_path(str(ROOT/"src/run_subgroup_analysis.py"),run_name="stats_fixture")
            finally:
                os.chdir(previous)

    def test_subgroup_double_zero_contributes_no_rr(self):
        fn=self.submodule()["pool_rr_subgroup"]
        neutral=dict(e_i=0,t_i=15,e_c=0,t_c=100)
        informative=dict(e_i=2,t_i=10,e_c=4,t_c=10)
        with self.assertRaises(ValueError):
            fn([neutral])
        self.assertEqual(fn([neutral,informative]),fn([informative]))
        with self.assertRaises(ValueError):
            fn([dict(e_i=1.5,t_i=10,e_c=2,t_c=10)])

    def test_subgroup_single_study_inference(self):
        stats=self.submodule()
        estimate,interval,i2,p=stats["pool_md_subgroup"]([dict(m_i=2,sd_i=1,n_i=20,m_c=5,sd_c=1,n_c=20)])
        self.assertEqual(estimate,-3)
        self.assertLess(interval[1],0)
        self.assertLess(p,0.001)
        self.assertIsNone(i2)
        with self.assertRaises(ValueError):
            stats["pool_md_subgroup"]([dict(m_i=2,sd_i=-1,n_i=20,m_c=5,sd_c=1,n_c=20)])

    def exports(self, duplicate=False):
        base=self.dir/"inputs"
        base.mkdir(exist_ok=True)
        def write(name,headers,rows):
            with (base/name).open("w",newline="",encoding="utf8") as f:
                writer=csv.writer(f)
                writer.writerow(headers.split(","))
                writer.writerows(rows)
        m=[[str(n),"Biomarker","Preterm","EOS",1,20,2,20] for n in range(1,4)]
        m.append(["1" if duplicate else "4","Biomarker","Preterm","EOS",0,500,0,500])
        write("meta_analysis_mortality.csv","study_id,strategy_subgroup,maturity_subgroup,infection_subgroup,events_i,total_i,events_c,total_c",m)
        d=[["1","Biomarker","Preterm","Total duration","days",2,1,20,4,1,20],
           ["2","Biomarker","Preterm","Total duration","hours",48,24,20,96,24,20],
           ["3","Biomarker","Preterm","Total duration","days",2,1,20,4,1,20],
           ["4","Biomarker","Preterm","IV duration","days",2,1,20,4,1,20]]
        write("meta_analysis_duration.csv","study_id,strategy_subgroup,maturity_subgroup,outcome,unit,mean_i,sd_i,n_i,mean_c,sd_c,n_c",d)
        return base

    def test_subgroup_report_uses_source_units_ids_and_outcomes(self):
        base=self.exports()
        out=self.dir/"results/neonatal_ab_stewardship"
        run=self.cli("run_subgroup_analysis.py","--input-dir",base,"--output-dir",out)
        self.assertEqual(run.returncode,0,run.stderr)
        report=(out/"SUBGROUP_ANALYSIS_REPORT.md").read_text(encoding="utf8")
        self.assertIn("Pooled MD (days): -2 ",report)
        self.assertIn("Estimable study IDs: 1, 2, 3",report)
        self.assertIn("Participants in estimable studies: 120.",report)
        self.assertIn("Below the GP3 minimum",report)
        self.assertIn("infection_subgroup · EOS",report)
        self.assertIn("IV duration",report)
        self.assertIn(hashlib.sha256((base/"meta_analysis_duration.csv").read_bytes()).hexdigest(),report)

    def test_subgroup_invalid_export_keeps_previous_report(self):
        base=self.exports(duplicate=True)
        out=self.dir/"results/neonatal_ab_stewardship"
        out.mkdir(parents=True)
        file=out/"SUBGROUP_ANALYSIS_REPORT.md"
        file.write_text("Last verified report.")
        run=self.cli("run_subgroup_analysis.py","--input-dir",base,"--output-dir",out)
        self.assertNotEqual(run.returncode,0)
        self.assertIn("row",run.stderr)
        self.assertEqual(file.read_text(),"Last verified report.")


if __name__ == "__main__":
    unittest.main()
