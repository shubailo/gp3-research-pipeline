"""Run a named Python regression from a workflow, detecting empty and skipped-only runs."""
import argparse
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file", type=Path, required=True)
    parser.add_argument("--case", help="Exact TestCase.test_method in this file")
    args = parser.parse_args()
    file = args.file.resolve()
    if not file.is_file() or file.suffix != ".py" or not file.stem.isidentifier():
        parser.error("Select an existing Python test module")
    if args.case and (len(args.case.split(".")) != 2 or not all(part.isidentifier() for part in args.case.split("."))):
        parser.error("Expected TestCase.test_method")
    sys.path[:0] = [str(file.parent), str(ROOT)]
    loader = unittest.TestLoader()
    spec = importlib.util.spec_from_file_location("_gp3_selected_test", file)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    try:
        spec.loader.exec_module(module)
    except (ImportError, SyntaxError, OSError) as exc:
        print(f"Cannot load {file}: {exc}", file=sys.stderr)
        return 2
    suite = loader.loadTestsFromName(args.case, module) if args.case else loader.loadTestsFromModule(module)
    if loader.errors:
        print("\n".join(loader.errors), file=sys.stderr)
        return 2
    if not suite.countTestCases():
        print(f"No tests selected in {file}", file=sys.stderr)
        return 2
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    if not result.wasSuccessful():
        return 1
    if result.testsRun <= len(result.skipped) + len(result.expectedFailures):
        print("No passing regression case executed", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
