"""Prepare independent screening sheets and publish reconciled, project-bound decisions."""
import argparse
import csv
import hashlib
import io
import json
import re
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.check_phase_gate import state_write_lock

KEYS = ["project", "round", "source_sha256", "id"]
VOTE = ["reviewer", "decision", "reason"]
BINARY = {"INCLUDE", "EXCLUDE"}


def csv_rows(stream, required):
    reader = csv.DictReader(stream)
    fields = reader.fieldnames or []
    if len(set(fields)) != len(fields) or not set(required).issubset(fields):
        raise ValueError(f"Expected unique CSV columns including {required}")
    rows = list(reader)
    if any(None in row or None in row.values() for row in rows):
        raise ValueError("Incomplete or overlong CSV row")
    return rows


def load_csv(path, required):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return csv_rows(stream, required)


def save_csv(path, rows, fields):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fields, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def by_id(rows):
    result = {row["id"]: row for row in rows}
    if len(result) != len(rows) or "" in result:
        raise ValueError("Missing or duplicate record ID")
    return result


def corpus(folder, project, run):
    flow = json.loads((folder / "PRISMA_FLOW_DATA.json").read_text(encoding="utf-8"))
    source = (folder / "deduplicated_records.csv").read_bytes()
    digest = hashlib.sha256(source).hexdigest()
    rows = csv_rows(io.StringIO(source.decode("utf-8-sig"), newline=""), ["id", "title", "abstract"])
    if (not rows or flow["project"] != project or flow.get("screening_csv_sha256") != digest
            or flow["unique_records"] != len(rows)
            or flow["total_raw"] != len(rows) + flow["duplicates_removed"]):
        raise ValueError("Screening CSV and project PRISMA receipt differ; check the strict import")
    return by_id([dict(row, project=project, round=run, source_sha256=digest) for row in rows])


def votes(path, expected, allowed, require_reason=False):
    rows = by_id(load_csv(path, KEYS + VOTE))
    if rows.keys() != expected.keys():
        raise ValueError(f"{path.name}: record IDs differ from required set")
    reviewers = set()
    for key, row in rows.items():
        if any(row[col] != expected[key][col] for col in KEYS):
            raise ValueError(f"{path.name}: wrong project, round or source for ID {key}")
        row["reviewer"] = row["reviewer"].strip()
        row["decision"] = row["decision"].strip().upper()
        if not row["reviewer"] or row["decision"] not in allowed or (require_reason and not row["reason"].strip()):
            raise ValueError(f"{path.name}: incomplete vote for ID {key}")
        reviewers.add(row["reviewer"].casefold())
    if len(reviewers) > 1:
        raise ValueError(f"{path.name}: expected one assigned reviewer")
    return rows, reviewers


def publish(target, build):
    """Rename a complete bundle; permit a retry only when every published byte matches."""
    with tempfile.TemporaryDirectory(dir=target.parent) as tmp:
        staging = Path(tmp) / "bundle"
        staging.mkdir()
        build(staging)
        if target.exists():
            if ({p.name for p in staging.iterdir()} != {p.name for p in target.iterdir()}
                    or any(p.read_bytes() != (target / p.name).read_bytes() for p in staging.iterdir())):
                raise ValueError(f"Published results differ: use a new round ({target})")
        else:
            staging.rename(target)


def prepare(folder, records):
    if folder.exists():
        raise ValueError(f"Round already exists; reviewer sheets preserved: {folder}")
    def build(stage):
        for name in ("r1.csv", "r2.csv"):
            save_csv(stage / name, records.values(), KEYS + ["title", "abstract"] + VOTE)
    publish(folder, build)


def publish_results(target, records, summary):
    rows = list(records.values())
    fields = list(rows[0])
    candidates = [row for row in rows if row["decision"] == "INCLUDE"]
    def build(stage):
        save_csv(stage / "screening_decisions.csv", rows, fields)
        save_csv(stage / "full_text_candidates.csv", candidates, fields)
        counts = dict(summary, records_screened=len(rows), records_excluded=len(rows) - len(candidates),
                      reports_sought_for_retrieval=len(candidates))
        (stage / "screening_counts.json").write_text(json.dumps(counts, indent=2), encoding="utf-8")
    publish(target, build)


def finalize(folder, records):
    left, r1 = votes(folder / "r1.csv", records, BINARY | {"UNSURE"})
    right, r2 = votes(folder / "r2.csv", records, BINARY | {"UNSURE"})
    if r1 == r2:
        raise ValueError("Two distinct reviewer identifiers required")
    left_counts = Counter(v["decision"] for v in left.values())
    right_counts = Counter(v["decision"] for v in right.values())
    n = len(records)
    agreed = sum(left[k]["decision"] == right[k]["decision"] for k in records)
    expected = sum(count * right_counts[label] for label, count in left_counts.items())
    denominator = n*n - expected
    numerator = agreed*n - expected
    if not denominator or 5*numerator < 3*denominator:
        kappa = str(numerator / denominator) if denominator else "undefined"
        raise ValueError(f"Kappa {kappa}; recalibrate in a new round (minimum 0.60)")
    conflicts = {}
    for key, record in records.items():
        a, b = left[key]["decision"], right[key]["decision"]
        record.update(r1_reviewer=left[key]["reviewer"], r1_vote=a, r2_reviewer=right[key]["reviewer"], r2_vote=b)
        if a != b or a == "UNSURE":
            conflicts[key] = record
    third = {}
    if conflicts:
        path = folder / "r3.csv"
        if not path.exists():
            save_csv(path, conflicts.values(), KEYS + ["title", "abstract", "r1_vote", "r2_vote"] + VOTE)
            raise ValueError(f"{len(conflicts)} conflicts await adjudication: {path}")
        third, r3 = votes(path, conflicts, BINARY, require_reason=True)
        if r3 & (r1 | r2):
            raise ValueError("Adjudication requires a third reviewer")
        for key, row in third.items():
            if any(row.get(col) != conflicts[key][col] for col in ("r1_vote", "r2_vote")):
                raise ValueError("Original votes changed after referral; use a new round")
    elif (folder / "r3.csv").exists():
        raise ValueError("Earlier adjudication exists; use a new round for changed votes")
    for key, row in records.items():
        decision = third.get(key, left[key])
        row.update(decision=decision["decision"], adjudicator=third[key]["reviewer"] if key in third else "",
                   reason=decision["reason"])
    first = next(iter(records.values()))
    summary = {col: first[col] for col in KEYS[:-1]}
    summary.update(kappa=numerator / denominator, conflicts=len(conflicts))
    publish_results(folder / "accepted", records, summary)


def revise(folder, records):
    # Recheck the sealed pair against the current corpus before applying amendments.
    finalize(folder, records)
    receipt = json.loads((folder / "nlp/ranking.json").read_text(encoding="utf-8"))
    decisions_path = folder / "accepted/screening_decisions.csv"
    queue_bytes = (folder / "nlp/tier2_review_queue.csv").read_bytes()
    if (receipt["input_sha256"] != hashlib.sha256(decisions_path.read_bytes()).hexdigest()
            or receipt["queue_sha256"] != hashlib.sha256(queue_bytes).hexdigest()):
        raise ValueError("Ranking receipt differs from current decisions or queue")
    queue = by_id(csv_rows(io.StringIO(queue_bytes.decode("utf-8-sig"), newline=""), KEYS))
    for key, row in queue.items():
        current = records.get(key)
        if not current or current["decision"] != "EXCLUDE" or any(row[k] != current[k] for k in KEYS):
            raise ValueError(f"Stale or foreign queue entry {key}")
    reviewed, _ = votes(folder / "tier2_decisions.csv", queue, BINARY, require_reason=True)
    for key, row in records.items():
        amendment = reviewed.get(key, {})
        row.update(original_decision=row["decision"], tier2_reviewer=amendment.get("reviewer", ""),
                   tier2_reason=amendment.get("reason", ""), decision=amendment.get("decision", row["decision"]))
    summary = json.loads((folder / "accepted/screening_counts.json").read_text(encoding="utf-8"))
    summary["tier2_reviewed"] = len(reviewed)
    publish_results(folder / "reviewed", records, summary)


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "finalize", "revise"))
    parser.add_argument("--project", required=True)
    parser.add_argument("--round", required=True)
    args = parser.parse_args(argv)
    try:
        for name in (args.project, args.round):
            if not re.fullmatch(r"[\w-]+", name) or Path(name).is_reserved():
                raise ValueError(f"Invalid project or round name: {name}")
        project = (root / "projects" / args.project).resolve()
        if project.parent != (root / "projects").resolve():
            raise ValueError("Project must belong to this workspace")
        folder = project / "results/screening" / args.round
        literature = project / "literature"
        with state_write_lock(str(literature / "PRISMA_FLOW_DATA.json")):
            records = corpus(literature, args.project, args.round)
            folder.parent.mkdir(parents=True, exist_ok=True)
            with state_write_lock(str(folder)):
                {"prepare": prepare, "finalize": finalize, "revise": revise}[args.action](folder, records)
        print(f"{args.action}: {len(records)} records, {folder}")
    except (OSError, ValueError, KeyError, TypeError, csv.Error) as exc:
        print(f"Screening stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
