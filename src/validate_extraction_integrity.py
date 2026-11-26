"""Automated data extraction and integrity auditor for CTM extraction workbooks."""
import os
import sys
import argparse
import math
import re
from datetime import date
from typing import Dict, Any, List, Tuple, Set, Optional

# Ensure workspace root is in sys.path
WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

import openpyxl

from src.utils.console import configure_utf8_console
from src.utils.math_stats import calculate_or_from_ci

# Known valid country names and common aliases in dataset
VALID_COUNTRIES: Set[str] = {
    'Canada', 'China', 'United States', 'USA', 'US', 'Norway', 'France',
    'Netherlands', 'Ireland', 'Saudi Arabia', 'Egypt', 'Australia',
    'United Kingdom', 'UK', 'Germany', 'Italy', 'Spain', 'Sweden', 'Denmark',
    'Japan', 'India', 'Thailand', 'Chile', 'Switzerland', 'Brazil', 'Iran',
    'Romania', 'Greece', 'Taiwan', 'Qatar'
}

FORBIDDEN_PLACEHOLDERS: Set[str] = {
    'pdf', 'author', 'unknown', 'tbd', 'none_specified', 'sample_author',
    'preterm', 'vlbw', 'infant', 'elbw'
}

DEFAULT_WORKBOOK = 'data/Data_extraction_neonatal_antibiotics_v9.xlsx'


class BasicLayoutCols:
    NUM = 1
    AUTHOR = 2
    YEAR = 3
    DOI = 4
    DESIGN = 5
    START_YEAR = 6
    END_YEAR = 7
    COUNTRY = 8
    CENTERS = 9
    TOTAL_N = 18
    EXP_N = 21
    COMP_N = 33


class OrsRrsCols:
    OUTCOME = 1
    DEFINITION = 2
    STUDY_ID = 3
    A = 13
    TOTAL_I = 14
    C = 15
    TOTAL_C = 16
    EST_TYPE = 24
    PE = 25
    CI_MIN = 27
    CI_MAX = 28
    P_VAL = 30
    CONFOUNDERS = 32


def study_key(value):
    return " ".join(str(value or "").replace("_", " ").casefold().split())


class ExtractionIntegrityAuditor:
    """Audits CTM extraction workbook for structural and mathematical validity."""

    def __init__(self, wb_path: str):
        self.wb_path = wb_path
        self.wb: Optional[openpyxl.Workbook] = None
        self.errors: List[str] = []
        self.warnings: List[str] = []

    def load_workbook(self) -> bool:
        try:
            self.wb = openpyxl.load_workbook(self.wb_path, data_only=True, read_only=True)
            return True
        except Exception as exc:
            self.errors.append(f"FATAL: Unable to load workbook at '{self.wb_path}': {exc}")
            return False

    def audit_basic_layout(self) -> Dict[str, Dict[str, Any]]:
        if not self.wb or 'Basic layout' not in self.wb.sheetnames:
            self.errors.append("Missing required worksheet: 'Basic layout'")
            return {}

        ws = self.wb['Basic layout']
        studies: Dict[str, Dict[str, Any]] = {}

        for r, row in enumerate(ws.iter_rows(min_row=4, max_col=BasicLayoutCols.COMP_N, values_only=True), 4):
            num = row[BasicLayoutCols.NUM - 1]
            if num is None:
                if any(row[i - 1] for i in (BasicLayoutCols.AUTHOR, BasicLayoutCols.YEAR, BasicLayoutCols.DOI)):
                    self.errors.append(f"Basic layout row {r}: missing study number.")
                continue

            author = row[BasicLayoutCols.AUTHOR - 1]
            year = row[BasicLayoutCols.YEAR - 1]
            doi = row[BasicLayoutCols.DOI - 1]
            country = row[BasicLayoutCols.COUNTRY - 1]
            centers = row[BasicLayoutCols.CENTERS - 1]
            exp_n = row[BasicLayoutCols.EXP_N - 1]
            comp_n = row[BasicLayoutCols.COMP_N - 1]

            study_tag = f"Row {r} (ID #{num}: {author} {year})"

            if not author or not isinstance(author, str):
                self.errors.append(f"{study_tag}: First Author is missing or non-string.")
            else:
                author_clean = author.strip().lower()
                if author_clean in FORBIDDEN_PLACEHOLDERS:
                    self.errors.append(f"{study_tag}: First Author '{author}' is a FORBIDDEN PLACEHOLDER!")
                if not author[0].isupper():
                    self.errors.append(f"{study_tag}: First Author '{author}' must be capitalized.")

            if type(year) is not int or not 1000 <= year <= date.today().year:
                self.errors.append(f"{study_tag}: Year '{year}' is invalid.")

            if not doi or not str(doi).startswith("10."):
                self.warnings.append(f"{study_tag}: DOI '{doi}' format non-standard or missing.")

            if not isinstance(country, str) or not country.strip():
                self.errors.append(f"{study_tag}: Country '{country}' is invalid or misplaced demography!")

            elif country.strip() not in VALID_COUNTRIES:
                self.warnings.append(f"{study_tag}: Verify country name: {country}.")

            if type(centers) is not int or centers < 1:
                self.errors.append(f"{study_tag}: Centers count '{centers}' must be integer >= 1.")

            if type(exp_n) is not int or exp_n < 1:
                self.errors.append(f"{study_tag}: Exposure N '{exp_n}' must be integer >= 1.")
            if type(comp_n) is not int or comp_n < 1:
                self.errors.append(f"{study_tag}: Comparator N '{comp_n}' must be integer >= 1.")

            key = study_key(f"{author} {year}")
            if key in studies:
                self.errors.append(f"{study_tag}: Duplicate study ID also present in row {studies[key]['row']}.")
            studies[key] = {
                'row': r,
                'author': author,
                'year': year,
                'country': country,
                'exp_n': exp_n,
                'comp_n': comp_n
            }
        return studies

    def audit_ors_rrs(self, studies=None) -> int:
        if self.wb is None:
            self.errors.append("No workbook loaded.")
            return 0
        sheet_name = 'ORs - RRs' if 'ORs - RRs' in self.wb.sheetnames else 'ORs and RRs'
        if not self.wb or sheet_name not in self.wb.sheetnames:
            self.errors.append(f"Missing required worksheet: '{sheet_name}'")
            return 0

        ws = self.wb[sheet_name]
        outcomes_checked = 0

        for r, row in enumerate(ws.iter_rows(min_row=4, max_col=OrsRrsCols.CONFOUNDERS, values_only=True), 4):
            outcome = row[OrsRrsCols.OUTCOME - 1]
            if outcome is None:
                if row[OrsRrsCols.STUDY_ID - 1] is not None:
                    self.errors.append(f"ORs-RRs row {r}: missing outcome.")
                continue

            outcomes_checked += 1
            study_id = row[OrsRrsCols.STUDY_ID - 1]
            a = row[OrsRrsCols.A - 1]
            total_i = row[OrsRrsCols.TOTAL_I - 1]
            c = row[OrsRrsCols.C - 1]
            total_c = row[OrsRrsCols.TOTAL_C - 1]
            pe = row[OrsRrsCols.PE - 1]
            ci_min = row[OrsRrsCols.CI_MIN - 1]
            ci_max = row[OrsRrsCols.CI_MAX - 1]
            p_val = row[OrsRrsCols.P_VAL - 1]
            confounders = row[OrsRrsCols.CONFOUNDERS - 1] or row[28]

            row_tag = f"ORs-RRs Row {r} ({study_id} - {outcome})"

            if not study_id or any(fp in str(study_id).lower() for fp in ['pdf', 'unknown', 'author_']):
                self.errors.append(f"{row_tag}: Study ID contains forbidden placeholder: '{study_id}'.")

            if studies is not None and study_key(study_id) not in studies:
                self.errors.append(f"{row_tag}: Study ID absent from Basic layout.")

            counts = (a, total_i, c, total_c)
            for events, total in ((a, total_i), (c, total_c)):
                vals = [v for v in (events, total) if v is not None]
                if any(type(v) not in (int, float) or not math.isfinite(v) or not float(v).is_integer() for v in vals):
                    self.errors.append(f"{row_tag}: Counts must be finite integers.")
                elif ((total is not None and total <= 0) or (events is not None and
                      (events < 0 or (total is not None and events > total)))):
                    self.errors.append(f"{row_tag}: Events outside denominator.")

            has_estimate = False
            for effect, lower, upper in ((pe, ci_min, ci_max), (row[19], row[21], row[22])):
                if any(v is not None for v in (effect, lower, upper)):
                    try:
                        calculate_or_from_ci(effect, lower, upper)
                        has_estimate = True
                    except ValueError as exc:
                        self.errors.append(f"{row_tag}: {exc}")
            if not has_estimate and not all(v is not None for v in counts):
                self.errors.append(f"{row_tag}: No complete count table or effect with confidence interval.")

            if p_val is not None:
                text = str(p_val).strip()
                match = re.fullmatch(r"(?:p\s*)?(?:[<>=≤≥]{1,2}\s*)?([0-9.eE+-]+)", text, re.I)
                try:
                    if not match or not 0 <= float(match[1]) <= 1:
                        raise ValueError
                except ValueError:
                    self.errors.append(f"{row_tag}: Invalid p-value {p_val!r}.")

            if not confounders or len(str(confounders).strip()) < 5:
                self.warnings.append(f"{row_tag}: Confounder adjustments empty or sparse.")

        return outcomes_checked

    def run(self) -> Dict[str, Any]:
        self.errors = []
        self.warnings = []
        if not self.load_workbook():
            return {
                'passed': False,
                'errors': self.errors,
                'warnings': self.warnings,
                'studies_count': 0,
                'outcomes_count': 0
            }

        try:
            studies = self.audit_basic_layout()
            outcomes_checked = self.audit_ors_rrs(studies)
            if not studies or not outcomes_checked:
                self.errors.append("No auditable study/outcome rows in the CTM odds-ratio workbook.")
        finally:
            self.wb.close()
            self.wb = None
        passed = (len(self.errors) == 0)

        return {
            'passed': passed,
            'errors': self.errors,
            'warnings': self.warnings,
            'studies_count': len(studies),
            'outcomes_count': outcomes_checked
        }


def main(wb_path: Optional[str] = None) -> int:
    configure_utf8_console()
    target_wb = wb_path or DEFAULT_WORKBOOK

    print("=" * 80)
    print("     AUTOMATED DATA EXTRACTION & INTEGRITY AUDITOR (ZERO-HALLUCINATION)        ")
    print("=" * 80)
    print(f"Target Workbook: {target_wb}\n")

    auditor = ExtractionIntegrityAuditor(target_wb)
    summary = auditor.run()

    print(f"Checked {summary['studies_count']} studies in 'Basic layout'.")
    print(f"Checked {summary['outcomes_count']} outcome records in 'ORs - RRs'.")

    print("\n--- Cross-Integrity & Quality Verdict ---")
    print(f"Total Warnings: {len(summary['warnings'])}")
    for w in summary['warnings']:
        print(f"  [WARNING] {w}")

    print(f"\nTotal Fatal Integrity Errors: {len(summary['errors'])}")
    if summary['errors']:
        for e in summary['errors']:
            print(f"  [ERROR] {e}")
        print("\nVERDICT: [FAIL] - Quality gates violated. Correct errors immediately!")
        return 1

    print("VERDICT: [PASS 100%] - Workbook structure and numerical checks passed.")
    print("Source-level verification requires comparison with the original studies.")
    return 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description="Audit CTM extraction workbook integrity.")
    parser.add_argument('--workbook', type=str, default=DEFAULT_WORKBOOK, help="Path to extraction workbook")
    args = parser.parse_args()
    sys.exit(main(wb_path=args.workbook))
