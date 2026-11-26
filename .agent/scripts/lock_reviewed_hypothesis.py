"""Fingerprint a GP3 review packet or lock the hypothesis that both mentors approved."""
import argparse
from contextlib import nullcontext
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT = Path(__file__).absolute().parents[2]
sys.path.insert(0, str(ROOT))
from src.check_phase_gate import (
    _validate_mentor_review_json, check_target_phase, load_state,
    project_hypothesis_hash, save_state, state_write_lock,
)


def lock_review(registry, slug, project, root, state_file, digest):
    locked = project.get("locked_hypothesis_hash")
    if locked and (project.get("hypothesis_hash_version", 1) != 2 or locked != digest):
        raise ValueError("An existing hypothesis lock differs or is legacy. Review via the amendment workflow.")

    phase = project.get("gates", {}).get("phase_4", {})
    folder = (root / "projects" / slug).resolve()
    sessions = set()
    for mentor in ("hegyi", "garami"):
        reference = phase.get(f"{mentor}_review_file") or folder / "docs" / f"mentor_{mentor}_review.json"
        path = (root / reference).resolve()
        if not path.is_relative_to(folder):
            raise ValueError(f"{mentor}: review must belong to the selected project")
        score = phase.get(f"{mentor}_score")
        if type(score) is not int:
            raise ValueError(f"{mentor}: missing locked score in project state")
        ok, review, detail = _validate_mentor_review_json(str(path), mentor, slug, score)
        if not ok:
            raise ValueError(detail)
        session = review["session_id"]
        if not isinstance(session, str) or session.strip() in sessions:
            raise ValueError(f"{mentor}: an independent review session is required")
        sessions.add(session.strip())
        when = datetime.fromisoformat(review["timestamp_utc"].replace("Z", "+00:00"))
        if when.tzinfo is None or when.utcoffset().total_seconds() != 0:
            raise ValueError(f"{mentor}: timestamp_utc must have a UTC offset of zero")
        if not all(type(value) is int for value in review["scores"].values()) or review.get("locked") is not True:
            raise ValueError(f"{mentor}: expected four locked integer scores")
        if str(review["verdict"]).strip().upper() not in {"APPROVED", "ACCEPTED"}:
            raise ValueError(f"{mentor}: approval is outstanding")
        if review.get("reviewed_hypothesis_hash") != digest:
            raise ValueError(f"{mentor}: reviewed hypothesis differs from current project state")

    proposed = {**project, "hypothesis_hash_version": 2, "locked_hypothesis_hash": digest}
    passed, groups = check_target_phase(proposed, 5, project_id=slug, strict_artifacts=True,
                                        workspace_root=str(root))
    if not passed:
        details = [f"{group}: {check} — {reason}" for group, checks in groups
                   for ok, check, reason in checks if not ok]
        raise ValueError("\n".join(details))
    if not locked:
        registry["projects"][slug] = proposed
        registry["last_updated"] = datetime.now(timezone.utc).isoformat()
        save_state(str(state_file), registry)
    print(digest)


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("fingerprint", "lock"))
    parser.add_argument("--project", required=True)
    args = parser.parse_args(argv)
    state_file = root / "data/project_state.json"
    try:
        with state_write_lock(str(state_file)) if args.action == "lock" else nullcontext():
            registry = load_state(str(state_file))
            project = registry["projects"].get(args.project)
            if not isinstance(project, dict) or str(project.get("status", "")).upper() == "ARCHIVED_BROKEN":
                raise ValueError(f"Unknown or archived project: {args.project}")
            digest = project_hypothesis_hash(project, version=2)
            if args.action == "fingerprint":
                print(digest)
            else:
                lock_review(registry, args.project, project, root, state_file, digest)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
