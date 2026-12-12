"""CLI tests: exit codes 0/2/1. Demo/bench need the core; without it, 2."""

import importlib.util
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CORE_PRESENT = importlib.util.find_spec("palace") is not None


def run_cli(*args):
    return subprocess.run(
        [sys.executable, str(ROOT / "bin" / "palace"), *args],
        cwd=ROOT, capture_output=True, text=True,
    )


class TestCli(unittest.TestCase):
    def test_no_args_is_usage_error(self):
        proc = run_cli()
        self.assertEqual(proc.returncode, 1)
        self.assertIn("usage", proc.stderr)

    def test_unknown_command_is_usage_error(self):
        proc = run_cli("frobnicate")
        self.assertEqual(proc.returncode, 1)

    @unittest.skipIf(CORE_PRESENT, "core merged; demo should succeed instead")
    def test_demo_exits_2_without_core(self):
        proc = run_cli("demo")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("not available", proc.stderr)

    @unittest.skipIf(CORE_PRESENT, "core merged; bench should succeed instead")
    def test_bench_exits_2_without_core(self):
        proc = run_cli("bench")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("not available", proc.stderr)


if __name__ == "__main__":
    unittest.main()
