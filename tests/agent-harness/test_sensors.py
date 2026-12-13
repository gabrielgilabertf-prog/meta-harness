"""Pruebas deterministas de los sensores y hooks del Repository Harness."""

from __future__ import annotations

from pathlib import Path
import unittest

from runtime.sensors import run_sensors


class SensorsTest(unittest.TestCase):
    def test_sensors_pass_on_clean_repo(self) -> None:
        repo_root = Path(__file__).resolve().parent.parent.parent
        results = run_sensors(repo_root)
        self.assertTrue(all(r.passed for r in results), f"Fallaron sensores: {results}")


if __name__ == "__main__":
    unittest.main()
