"""Run the suite and write TEST_REPORT.md.   python tests/run_tests.py [--report PATH]"""
from __future__ import annotations

import sys
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import argparse
import datetime as dt
import platform
import time
import unittest


class Recorder(unittest.TextTestResult):
    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.rows = []

    def _row(self, test, status, detail=""):
        self.rows.append((test.id().replace("tests.", ""), status, detail.strip().splitlines()[-1] if detail.strip() else ""))

    def addSuccess(self, test): super().addSuccess(test); self._row(test, "PASS")
    def addFailure(self, test, err): super().addFailure(test, err); self._row(test, "FAIL", self._exc_info_to_string(err, test))
    def addError(self, test, err): super().addError(test, err); self._row(test, "ERROR", self._exc_info_to_string(err, test))
    def addSkip(self, test, reason): super().addSkip(test, reason); self._row(test, "SKIP", reason)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--report", default=str(ROOT / "TEST_REPORT.md"))
    a = ap.parse_args()
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py", top_level_dir=str(ROOT))
    t0 = time.time()
    res = unittest.TextTestRunner(resultclass=Recorder, verbosity=1).run(suite)
    dur = time.time() - t0
    passed = sum(1 for r in res.rows if r[1] == "PASS")
    lines = [f"# CaseFlow AI - test report", "",
             f"- Run: {dt.datetime.now(dt.timezone.utc):%Y-%m-%d %H:%M UTC}, Python {platform.python_version()}, {platform.system()}",
             f"- Result: **{passed}/{res.testsRun} passed**, {len(res.failures)} failed, {len(res.errors)} errors, {len(res.skipped)} skipped ({dur:.0f}s)", "",
             "Test kinds: tests whose class docstring says SIMULATED use hand-written analysis fixtures (decision logic only);",
             "RealImage*/pipeline tests process real generated images and render real PDFs. No test proves AI-vision accuracy.", "",
             "| Test | Status | Note |", "|---|---|---|"]
    lines += [f"| `{n}` | {s} | {d.replace('|', '/')[:90]} |" for n, s, d in sorted(res.rows)]
    pathlib.Path(a.report).write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\nreport -> {a.report}")
    return 0 if res.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
