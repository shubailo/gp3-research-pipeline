#!/usr/bin/env python3
"""
audit_data_integrity.py — GP3 Pre-Flight Data & Modeling Integrity Gate (P0 #8)
=================================================================================
Deterministic pre-flight audit for primary cohort/experimental datasets prior to
statistical or machine-learning modeling (TRIPOD+AI compliance).

Checks:
  1. Physiological range & zero-placeholder guard (e.g., 0.0 °C Excel artifacts)
  2. Target leakage detection (|r| > 0.95)
  3. Predictor collinearity / linear-copy detection (|r| >= 0.99)
  4. Provenance & compartment-leakage audit (blocking concurrent same-compartment
     or duplicate physical sensors while permitting shared clinical charts and
     non-blocking ambient environmental exposures)
  5. Cluster count sufficiency (G < 15 -> underpowered exit code 2)

Exit codes:
  0 = PASS (dataset cleared for modeling)
  1 = BLOCK (leakage, collinearity, implausible values, or compartment violation)
  2 = UNDERPOWERED / INCONCLUSIVE (G < 15 clusters; GroupKFold/LOGO + df=G-1 required)
"""

import argparse
import json
import os
import re
import sys
from collections import defaultdict
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

WORKSPACE_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if WORKSPACE_ROOT not in sys.path:
    sys.path.insert(0, WORKSPACE_ROOT)

from src.utils.console import configure_utf8_console

configure_utf8_console()

TEMP_COL_PATTERN = re.compile(r"(?:^|[^a-z0-9])(?:temp(?:erature)?|room_t|t_skin|t_core|skin|core|bt)(?:$|[^a-z0-9])", re.IGNORECASE)


def load_dataset(filepath: str, sheet_name: Optional[str] = None) -> pd.DataFrame:
    """Load a CSV or Excel dataset into a pandas DataFrame."""
    if not os.path.isfile(filepath):
        raise FileNotFoundError(f"Adatfájl nem található: {filepath}")
    low = filepath.lower()
    if low.endswith(".csv"):
        return pd.read_csv(filepath)
    if low.endswith((".xlsx", ".xls")):
        return pd.read_excel(filepath, sheet_name=sheet_name if sheet_name is not None else 0)
    raise ValueError(f"Nem támogatott fájlformátum: {filepath}")


def _safe_abs_corr(a: pd.Series, b: pd.Series) -> Optional[float]:
    pair = pd.DataFrame({"a": a, "b": b}).dropna()
    if len(pair) < 3:
        return None
    if pair["a"].std(ddof=0) == 0 or pair["b"].std(ddof=0) == 0:
        return None
    r = float(np.corrcoef(pair["a"].to_numpy(), pair["b"].to_numpy())[0, 1])
    if np.isnan(r):
        return None
    return abs(r)


def _audit_provenance(
    prov: Dict[str, Any],
    target_col: str,
    predictors: List[str],
) -> Optional[int]:
    """Validate instrument & compartment provenance. Returns 1 on violation or None if clean."""
    pred_meta_map = prov.get("predictors")
    target_map = prov.get("target")
    if not isinstance(pred_meta_map, dict) or not isinstance(target_map, dict):
        print("PROVENANCE HIBA: Hiányzó vagy hibás target/predictors objektum.")
        return 1
    target_meta = target_map.get(target_col)
    if not isinstance(target_meta, dict) or not all(isinstance(target_meta.get(k), str) and target_meta[k].strip() for k in ("compartment", "timing")):
        print(f"PROVENANCE HIBA: Hiányos célváltozó-metaadat: {target_col}")
        return 1

    target_comp = str(target_meta.get("compartment", "")).strip().lower()
    target_timing = str(target_meta.get("timing", "")).strip().lower()

    by_instrument: Dict[str, List[tuple[str, str, str]]] = defaultdict(list)

    for p in predictors:
        meta = pred_meta_map.get(p)
        if not isinstance(meta, dict) or not all(isinstance(meta.get(k), str) and meta[k].strip() for k in ("instrument", "timing")):
            print(f"PROVENANCE HIBA: Hiányos prediktor-metaadat: {p}")
            return 1
        if meta["timing"].strip().lower() == "concurrent" and not (isinstance(meta.get("compartment"), str) and meta["compartment"].strip()):
            print(f"PROVENANCE HIBA: Hiányzó egyidejű mérési kompartment: {p}")
            return 1
        comp = str(meta.get("compartment", "")).strip().lower()
        timing = str(meta.get("timing", "")).strip().lower()
        inst = str(meta.get("instrument", "")).strip().lower()

        if comp and target_comp and comp == target_comp and timing == "concurrent" and target_timing == "concurrent":
            print(
                f"KOMPARTMENT-SZIVÁRGÁS: '{p}' és '{target_col}' azonos kompartmentből "
                f"('{comp}') származik egyidejűleg (concurrent)!"
            )
            return 1

        if comp in ("room_surface", "ambient", "environment") and target_comp == "skin_surface":
            print(
                f"FIGYELMEZTETÉS: KÖRNYEZETI EXPOZÍCIÓ — '{p}' ({comp}) hatása '{target_col}' "
                f"({target_comp}) változóra (nem blokkoló, rögzítendő modellkovariánsként)."
            )

        if inst:
            by_instrument[inst].append((p, comp, timing))

    for inst, entries in by_instrument.items():
        if len(entries) < 2:
            continue
        if inst == "clinical_chart":
            names = ", ".join(e[0] for e in entries)
            print(f"INFO: Közös klinikai dokumentációs forrás (clinical_chart: {names}) — engedélyezett.")
            continue
        concurrent_comps = [e[1] for e in entries if e[2] == "concurrent"]
        if len(concurrent_comps) >= 2 and len(set(concurrent_comps)) < len(concurrent_comps):
            names = ", ".join(e[0] for e in entries)
            print(f"FIZIKAI SZENZOR-ÁTFEDÉS: Azonos műszer ('{inst}') egyidejű mérései ({names})!")
            return 1

    return None


def audit_data(
    df: pd.DataFrame,
    target_col: str,
    predictors: List[str],
    group_col: Optional[str] = None,
    threshold: Optional[float] = None,
    provenance_file: Optional[str] = None,
) -> int:
    """
    Execute pre-flight data & modeling integrity audit on df.
    Returns 0 (PASS), 1 (BLOCK), or 2 (UNDERPOWERED G < 15).
    """
    if target_col not in df.columns:
        print(f"HIBA: Célváltozó nem található az adathalmazban: '{target_col}'")
        return 1

    if not df.columns.is_unique or not predictors or target_col in predictors or len(set(predictors)) != len(predictors):
        print("HIBA: Egyedi oszlopok, különálló célváltozó és legalább egy prediktor szükséges.")
        return 1

    missing_preds = [p for p in predictors if p not in df.columns]
    if missing_preds:
        print(f"HIBA: Hiányzó prediktor oszlop(ok): {', '.join(missing_preds)}")
        return 1

    numeric = df[[target_col, *predictors]].apply(pd.to_numeric, errors="coerce")
    if np.isinf(numeric.to_numpy(dtype=float, na_value=np.nan)).any() or (threshold is not None and not np.isfinite(threshold)):
        print("HIBA: Végtelen mérési érték vagy nem véges küszöb.")
        return 1

    prov_pred_meta: Dict[str, Any] = {}
    if provenance_file:
        try:
            with open(provenance_file, encoding="utf-8-sig") as stream:
                provenance = json.load(stream)
        except (OSError, ValueError) as exc:
            print(f"PROVENANCE HIBA: {exc}")
            return 1
        if not isinstance(provenance, dict):
            print("PROVENANCE HIBA: A gyökérelemnek objektumnak kell lennie.")
            return 1
        predictor_meta = provenance.get("predictors")
        target_meta = provenance.get("target")
        if isinstance(predictor_meta, dict) and isinstance(target_meta, dict):
            prov_pred_meta = {**predictor_meta, target_col: target_meta.get(target_col)}

    # 1. Physiological plausibility / Excel 0.0 placeholder check for temperature columns
    for p in [*predictors, target_col]:
        meta = prov_pred_meta.get(p)
        comp = str(meta.get("compartment", "")).lower() if isinstance(meta, dict) else ""
        is_temp_col = bool(TEMP_COL_PATTERN.search(p)) or comp in ("room_surface", "skin_surface", "core_body")
        if not is_temp_col:
            continue
        vals = numeric[p].dropna()
        if not vals.empty and ((vals <= 0.0).any() or (vals > 45.0).any()):
            bad = vals[(vals <= 0.0) | (vals > 45.0)].iloc[0]
            print(f"TARTOMÁNYHIBA: Fiziológiailag lehetetlen hőmérséklet-érték '{p}' oszlopban ({bad})!")
            return 1

    if provenance_file and _audit_provenance(provenance, target_col, predictors) is not None:
        return 1

    # 2. Target leakage check (continuous and optional thresholded binary target)
    raw_target = numeric[target_col]
    targets_to_check = [raw_target]
    if threshold is not None:
        targets_to_check.append((raw_target >= threshold).astype(float).where(raw_target.notna()))

    for p in predictors:
        for t_series in targets_to_check:
            r_val = _safe_abs_corr(numeric[p], t_series)
            if r_val is None:
                print(f"HIBA: Nem értékelhető célváltozó-korreláció: {p}, {target_col}.")
                return 1
            if r_val > 0.95:
                print(f"CÉLVÁLTOZÓ-SZIVÁRGÁS: '{p}' és '{target_col}' korrelációja |r| = {r_val:.4f} > 0.95!")
                return 1

    # 3. Collinear / copied predictors check
    for i in range(len(predictors)):
        for j in range(i + 1, len(predictors)):
            p1, p2 = predictors[i], predictors[j]
            r_val = _safe_abs_corr(numeric[p1], numeric[p2])
            if r_val is None:
                print(f"HIBA: Nem értékelhető prediktorkorreláció: {p1}, {p2}.")
                return 1
            if r_val >= 0.99:
                print(f"KOLLINEÁRIS / MÁSOLT PREDIKTOR: '{p1}' és '{p2}' |r| = {r_val:.4f} >= 0.99!")
                return 1

    complete = numeric.notna().all(axis=1)
    if complete.sum() < 3:
        print("HIBA: Háromnál kevesebb teljes modellezési adatsor.")
        return 1

    # 5. Cluster sufficiency check (G < 15)
    if group_col:
        if group_col not in df.columns:
            print(f"HIBA: Klaszter oszlop nem található: '{group_col}'")
            return 1
        eligible_groups = df.loc[complete, group_col]
        if eligible_groups.isna().any():
            print("HIBA: Hiányzó klaszterazonosító a teljes adatsorok között.")
            return 1
        g_count = int(eligible_groups.nunique())
        if g_count < 15:
            print(
                f"NEM ELDÖNTHETŐ / ALULMINTÁZOTT: Csak G = {g_count} klaszter (< 15). "
                "GroupKFold/LOGO és kis mintás df = G - 1 t-korrekció kötelező!"
            )
            return 2

    print("PASS: Pre-Flight Adatintegritási Audit sikeres (exit code 0).")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="GP3 Pre-Flight Data & Modeling Integrity Audit (P0 #8)")
    parser.add_argument("--data-file", required=True, help="Path to CSV or Excel dataset")
    parser.add_argument("--sheet-name", default=None, help="Optional Excel sheet name")
    parser.add_argument("--target-col", required=True, help="Target variable column name")
    parser.add_argument("--predictors", required=True, help="Comma-separated predictor column names")
    parser.add_argument("--group-col", default=None, help="Optional clustering/grouping column")
    parser.add_argument("--threshold", type=float, default=None, help="Optional binarization threshold")
    parser.add_argument("--provenance-file", default=None, help="Optional JSON provenance metadata path")
    args = parser.parse_args()

    df = load_dataset(args.data_file, sheet_name=args.sheet_name)
    preds = [p.strip() for p in args.predictors.split(",") if p.strip()]
    code = audit_data(
        df,
        args.target_col,
        preds,
        group_col=args.group_col,
        threshold=args.threshold,
        provenance_file=args.provenance_file,
    )
    sys.exit(code)


if __name__ == "__main__":
    main()
