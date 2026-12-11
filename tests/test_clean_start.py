"""Verify a new checkout starts empty and the documented CLI works."""

import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]


class CleanStartTests(unittest.TestCase):
    def test_default_and_template_inputs_are_blank_for_all_93_controls(self):
        catalog = json.loads((ROOT / "iso27001_controls_catalog_2022.json").read_text(encoding="utf-8"))
        expected = {row["id"] for row in catalog}
        required = json.loads((ROOT / "iso27001_required_controls_2022.json").read_text(encoding="utf-8"))
        self.assertEqual(len(expected), 93)
        self.assertEqual(set(required["controls"]), expected)
        for name in ("implemented_controls.json", "iso27001_implemented_template_2022.json"):
            with self.subTest(filename=name):
                data = json.loads((ROOT / name).read_text(encoding="utf-8"))
                self.assertEqual(set(data), expected)
                self.assertTrue(all(value is False for value in data.values()))

    def run_cli(self, *args):
        with TemporaryDirectory(prefix="iso27001-test-") as directory:
            output_json = Path(directory) / "report.json"
            output_md = Path(directory) / "report.md"
            completed = subprocess.run(
                [sys.executable, "-X", "utf8", "gap_analyzer.py", *args,
                 "--out-json", str(output_json), "--out-md", str(output_md)],
                cwd=ROOT, capture_output=True, encoding="utf-8", timeout=15,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertTrue(output_md.read_text(encoding="utf-8").startswith("# ISO 27001 Gap Report"))
            return json.loads(output_json.read_text(encoding="utf-8"))

    def test_default_cli_is_a_fresh_2022_assessment(self):
        report = self.run_cli("--implementation", "implemented_controls.json")
        self.assertEqual(report["summary"], {"total_controls": 93, "implemented": 0, "gaps": 93})

    def test_documented_full_catalog_cli_works(self):
        report = self.run_cli(
            "--controls", "iso27001_required_controls_2022.json",
            "--implementation", "iso27001_implemented_template_2022.json",
        )
        self.assertEqual(report["summary"], {"total_controls": 93, "implemented": 0, "gaps": 93})


if __name__ == "__main__":
    unittest.main()
