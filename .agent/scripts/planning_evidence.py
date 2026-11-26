"""Create the GP3 planning handoff or assess evidence for one proposed review topic."""
import argparse
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from src.check_phase_gate import atomic_text_writer, state_write_lock
from src.validate_protocol import validate_poolability_matrix


def main(argv=None, root=ROOT):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("plan", "poolability"))
    parser.add_argument("--topic", required=True)
    args = parser.parse_args(argv)
    if not re.fullmatch(r"[\w-]+", args.topic):
        parser.error("Use a single topic or project identifier")
    docs = (root / "docs").resolve()
    try:
        if args.action == "poolability":
            folder = docs / "ideas" / args.topic
            matrix = (folder / "poolability_matrix.json").resolve()
            if not matrix.is_relative_to(folder):
                raise ValueError("Matrix outside the topic directory")
            if not matrix.is_file():
                print(f"PENDING: {matrix}")
                return 1
            status, detail, _, warnings = validate_poolability_matrix(str(matrix))
            print(f"{status}: {detail}")
            for warning in warnings:
                print(warning)
            return 0 if status == "PASS" else 1

        target = docs / f"PLAN-{args.topic}.md"
        if target.resolve().parent != docs:
            raise ValueError("Plan outside the documentation directory")
        docs.mkdir(parents=True, exist_ok=True)
        with state_write_lock(str(target)):
            if target.exists():
                if not target.is_file():
                    raise ValueError(f"Expected a plan file: {target}")
                print(f"Existing plan: {target}")
                return 0
            workflow = (root / ".agent/workflows/plan.md").read_text(encoding="utf-8-sig")
            match = re.search(r"(?ms)^~~~markdown\n(.*?)^~~~\s*$", workflow)
            if not match:
                raise ValueError("Plan template missing from /plan")
            with atomic_text_writer(str(target)) as stream:
                stream.write(match[1].replace("{{topic}}", args.topic))
        print(f"Created plan: {target}")
    except (OSError, ValueError) as exc:
        print(f"Planning stopped: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
