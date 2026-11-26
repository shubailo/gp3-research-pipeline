#!/usr/bin/env python3
"""
ai_screener.py — GP3 Hybrid NLP Screener (Tier 1: TF-IDF Relevance Engine)
========================================================================
Szisztematikus irodalmi szűrés (Title & Abstract Screening) segédeszköz.
A manuálisan / kanonikusan beválogatott (INCLUDE) tanulmányok szövegeiből
(cím + absztrakt) TF-IDF reprezentációt és centroidot képez, majd rangsorolja
az összes EXCLUDE (vagy szűrendő) rekordot koszinusz-hasonlóság alapján.

Ez lehetővé teszi, hogy a határeseteket (boundary cases) a kutató / LLM
tételesen, de célzottan tekintse át (Tier 2 review), kizárva a téves kizárásokat
(false negative bias megelőzése).

Használat:
    # 1. Automatikus feloldás a projekt mappájából:
    python src/ai_screener.py --project meta_hyperglycaemia --threshold 0.15

    # 2. Egyedi CSV közvetlen megadásával:
    python src/ai_screener.py --input projects/meta_hyperglycaemia/data/CTM_Screening_Decisions_2981.csv --threshold 0.10

    # 3. Régi kompatibilis hívás:
    python src/ai_screener.py 0.10

Függőségek: scikit-learn, pandas, numpy
"""

import os
import sys
import argparse
import hashlib
import json
import tempfile
from pathlib import Path
from typing import Optional, List, Tuple
import pandas as pd
import numpy as np

# Windows UTF-8 kódolás beállítása
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

try:
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.metrics.pairwise import cosine_similarity
except ImportError:
    print("[ERROR] A scikit-learn csomag nem található! Telepítés: pip install scikit-learn", file=sys.stderr)
    sys.exit(1)


def find_project_csv(project_slug: str) -> Optional[str]:
    """Megkeresi a projekt screening döntési CSV fájlját a kanonikus könyvtárakban."""
    candidates = [
        os.path.join(PROJECT_ROOT, "projects", project_slug, "screening_results.csv"),
        os.path.join(PROJECT_ROOT, "projects", project_slug, "data", "CTM_Screening_Decisions_2981.csv"),
        os.path.join(PROJECT_ROOT, "projects", project_slug, "data", f"screening_decisions_{project_slug}.csv"),
        os.path.join(PROJECT_ROOT, "projects", project_slug, "data", "screening_decisions.csv"),
        os.path.join(PROJECT_ROOT, "projects", project_slug, "literature", "screening_results.csv"),
    ]
    data_dir = os.path.join(PROJECT_ROOT, "projects", project_slug, "data")
    if os.path.exists(data_dir):
        for f in os.listdir(data_dir):
            if f.endswith(".csv") and ("screening" in f.lower() or "decisions" in f.lower()):
                cand = os.path.join(data_dir, f)
                if cand not in candidates:
                    candidates.append(cand)

    proj_dir = os.path.join(PROJECT_ROOT, "projects", project_slug)
    if os.path.exists(proj_dir):
        for f in os.listdir(proj_dir):
            if f.endswith(".csv") and ("screening" in f.lower() or "decisions" in f.lower()):
                cand = os.path.join(proj_dir, f)
                if cand not in candidates:
                    candidates.append(cand)

    for p in candidates:
        if os.path.exists(p):
            return p
    return None


def run_screener(csv_path: str, threshold: float = 0.10, out_dir: Optional[str] = None, *,
                 expected_project: Optional[str] = None) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Végrehajtja a Tier 1 TF-IDF rangsorolást a megadott CSV fájlon.
    """
    if not 0 <= threshold <= 1:
        raise ValueError("Threshold must be between 0 and 1")
    if not os.path.exists(csv_path):
        raise FileNotFoundError(f"A megadott CSV nem található: {csv_path}")

    if out_dir is None:
        out_dir = os.path.join(PROJECT_ROOT, "scratch")
    os.makedirs(out_dir, exist_ok=True)

    out_all_path = os.path.join(out_dir, "ranked_exclude_candidates.csv")
    out_queue_path = os.path.join(out_dir, "tier2_review_queue.csv")

    print("=" * 70)
    print("  GP3 MEDICAL RESEARCH PIPELINE | HYBRID NLP SCREENER (TIER 1)")
    print(f"  Bemeneti CSV:   {csv_path}")
    print(f"  Küszöbérték:    {threshold:.2f}")
    print(f"  Kimeneti mappa: {out_dir}")
    print("=" * 70)

    # 1. Betöltés
    print("\n[1/5] Adatbázis betöltése...")
    df = pd.read_csv(csv_path, encoding="utf-8-sig", dtype={"id": str, "project": str, "round": str, "source_sha256": str})
    print(f"      Sorok száma: {len(df)}")

    if expected_project and "project" in df and not df["project"].eq(expected_project).all():
        raise ValueError("Screening decisions belong to a different project")

    # Oszlop-azonosítás rugalmasan
    cols = df.columns.tolist()
    decision_col = next((c for c in cols if "gomb" in c.lower() or "döntés" in c.lower() or "decision" in c.lower()), None)
    title_col = next((c for c in cols if "cím" in c.lower() or "title" in c.lower()), None)
    abstract_col = next((c for c in cols if "absztrakt" in c.lower() or "abstract" in c.lower()), None)

    if not abstract_col:
        # Check if deduplicated_records.csv exists in same or parent directory to join abstract
        csv_dir = os.path.dirname(csv_path)
        dedup_cand = [
            os.path.join(csv_dir, "deduplicated_records.csv"),
            os.path.join(csv_dir, "literature", "deduplicated_records.csv"),
            os.path.join(csv_dir, "..", "deduplicated_records.csv"),
        ]
        found_dedup = next((c for c in dedup_cand if os.path.exists(c)), None)
        if found_dedup:
            print(f"      [i] Absztrakt oszlop pótlása {os.path.basename(found_dedup)} állományból...")
            df_dedup = pd.read_csv(found_dedup, encoding="utf-8-sig")
            if "abstract" in df_dedup.columns and title_col in df.columns:
                from src.deduplicate_exports import clean_title
                df["_clean_t"] = df[title_col].apply(clean_title)
                t_col_dedup = next((c for c in df_dedup.columns if "title" in c.lower()), "title")
                df_dedup["_clean_t"] = df_dedup[t_col_dedup].apply(clean_title)
                dedup_map = df_dedup.drop_duplicates("_clean_t").set_index("_clean_t")["abstract"].to_dict()
                df["abstract"] = df["_clean_t"].map(dedup_map).fillna("")
                df.drop(columns=["_clean_t"], inplace=True)
                abstract_col = "abstract"
        if not abstract_col:
            print("      [!] Figyelem: 'abstract' oszlop nem található, kizárólag a cím szövege lesz használva.")
            df["abstract"] = ""
            abstract_col = "abstract"

    if not decision_col or not title_col:
        raise ValueError(f"Nem sikerült azonosítani a kötelező oszlopokat! Talált oszlopok: {cols}")

    print(f"      Azonosított oszlopok: Döntés='{decision_col}', Cím='{title_col}', Absztrakt='{abstract_col}'")
    decision_counts = df[decision_col].value_counts().to_dict()
    print(f"      Döntések megoszlása: {decision_counts}")

    # 2. Szövegek előkészítése
    df["_text"] = (df[title_col].fillna("").astype(str) + " " + df[abstract_col].fillna("").astype(str)).str.strip()

    include_mask = df[decision_col].str.contains("include|zöld pipa", case=False, na=False)
    exclude_mask = df[decision_col].str.contains("exclude|piros x", case=False, na=False)

    include_df = df[include_mask].copy()
    exclude_df = df[exclude_mask].copy()

    if len(include_df) == 0:
        raise ValueError("Nem található INCLUDE rekord az adatbázisban, nem lehet referenciamodellt tanítani!")

    print(f"\n[2/5] Korpusz megoszlás:")
    print(f"      INCLUDE (referencia profil): {len(include_df)} rekord")
    print(f"      EXCLUDE (rangsorolandó):     {len(exclude_df)} rekord")

    # Empty reductions and a zero-row cosine matrix are undefined.
    if exclude_df.empty:
        scores = np.array([], dtype=float)
    else:
        texts = df["_text"].tolist()
        vectorizer = TfidfVectorizer(ngram_range=(1, 2), min_df=2, max_df=0.95,
                                     sublinear_tf=True, max_features=15000)
        try:
            matrix = vectorizer.fit_transform(texts)
        except ValueError as exc:
            if not any(reason in str(exc) for reason in ("max_df corresponds", "After pruning", "empty vocabulary")):
                raise
            vectorizer.set_params(min_df=1, max_df=1.0)
            matrix = vectorizer.fit_transform(texts)
        centroid = np.asarray(matrix[include_df.index].mean(axis=0))
        scores = cosine_similarity(matrix[exclude_df.index], centroid).ravel()

    exclude_df["TF_IDF_Score"] = scores
    exclude_df_sorted = exclude_df.sort_values("TF_IDF_Score", ascending=False, kind="stable").reset_index(drop=True)
    exclude_df_sorted.insert(0, "Rank", range(1, len(exclude_df_sorted) + 1))

    # 5. Mentés
    print(f"\n[5/5] Eredmények mentése...")
    save_cols = [c for c in ["Rank", "TF_IDF_Score", "project", "round", "source_sha256", "id", "Rayyan ID (Sorszám)", "Első Szerző & Év", title_col, "Folyóirat", decision_col, "Rayyan Kizárási Ok (Reason)", "Rövid Orvosi Indoklás (HU)", abstract_col] if c in exclude_df_sorted.columns]
    
    exclude_df_sorted[save_cols].to_csv(out_all_path, index=False, encoding="utf-8-sig")
    print(f"      ✅ Teljes rangsor mentve: {out_all_path}")

    tier2_df = exclude_df_sorted[exclude_df_sorted["TF_IDF_Score"] >= threshold].copy()
    tier2_df[save_cols].to_csv(out_queue_path, index=False, encoding="utf-8-sig")
    print(f"      ✅ Tier 2 Queue mentve:   {out_queue_path} ({len(tier2_df)} rekord >= {threshold:.2f})")

    # Top 5 előnézet
    print("\n" + "-" * 70)
    print("  TOP 5 HATÁRESET (Tier 2 prioritás):")
    print("-" * 70)
    for _, row in tier2_df.head(5).iterrows():
        t = str(row.get(title_col, ""))[:55]
        s = row.get("Első Szerző & Év", "N/A")
        print(f"  Rank {int(row['Rank']):>2} | Score: {row['TF_IDF_Score']:.4f} | {s} | {t}...")

    print("=" * 70)
    return exclude_df_sorted, tier2_df


def main():
    parser = argparse.ArgumentParser(description="GP3 Hybrid NLP Screener — Tier 1 TF-IDF Relevance Engine")
    parser.add_argument("--project", type=str, default="meta_hyperglycaemia", help="Projekt azonosító (pl. meta_hyperglycaemia)")
    parser.add_argument("--input", type=str, default=None, help="Közvetlen elérési út a screening CSV fájlhoz")
    parser.add_argument("--threshold", type=float, default=0.10, help="Tier 2 review küszöbérték (alapértelmezett: 0.10)")
    parser.add_argument("--output-dir", type=str, default=None, help="Kimeneti könyvtár (alapértelmezett: scratch/)")

    parser.add_argument("--fresh-output", action="store_true", help="Publish both CSVs together in a new output directory")

    if len(sys.argv) == 2 and not sys.argv[1].startswith("-"):
        try:
            th = float(sys.argv[1])
            args = parser.parse_args([])
            args.threshold = th
        except ValueError:
            args = parser.parse_args()
    else:
        args = parser.parse_args()

    if args.project and not args.output_dir:
        args.output_dir = os.path.join(PROJECT_ROOT, "projects", args.project, "results")

    csv_path = args.input
    if not csv_path:
        csv_path = find_project_csv(args.project)
        if not csv_path:
            parser.exit(1, f"Missing screening decisions for project {args.project}\n")

    try:
        if args.fresh_output:
            target = Path(args.output_dir)
            target.parent.mkdir(parents=True, exist_ok=True)
            if target.exists():
                raise FileExistsError(f"Choose a new ranking directory: {target}")
            with tempfile.TemporaryDirectory(dir=target.parent) as staging:
                result = Path(staging) / "ranking"
                snapshot = Path(staging) / "screening_decisions.csv"
                snapshot.write_bytes(Path(csv_path).read_bytes())
                run_screener(str(snapshot), args.threshold, str(result), expected_project=args.project)
                receipt = {"project": args.project, "threshold": args.threshold,
                           "input_sha256": hashlib.sha256(snapshot.read_bytes()).hexdigest(),
                           "queue_sha256": hashlib.sha256((result / "tier2_review_queue.csv").read_bytes()).hexdigest()}
                (result / "ranking.json").write_text(json.dumps(receipt, indent=2), encoding="utf-8")
                result.rename(target)
        else:
            run_screener(csv_path=csv_path, threshold=args.threshold, out_dir=args.output_dir)
    except Exception as e:
        print(f"[ERROR] Hiba a szűrés futtatása során: {e}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
