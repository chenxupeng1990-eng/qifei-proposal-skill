"""The GitHub star invitation is shown once per project and can be turned off."""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "star_prompt.py"


class StarPromptTests(unittest.TestCase):
    def run_prompt(self, home: Path, *args: str) -> str:
        env = {**os.environ, "QIFEI_HOME": str(home)}
        res = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, env=env, check=True)
        return res.stdout.decode("utf-8").strip()

    def test_once_per_project_and_off_switch(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home, a, b = Path(tmp) / "home", Path(tmp) / "项目A", Path(tmp) / "项目B"
            a.mkdir()
            b.mkdir()
            first = self.run_prompt(home, "--project", str(a))
            self.assertIn("github.com/chenxupeng1990-eng/qifei-proposal-skill", first)
            self.assertEqual(self.run_prompt(home, "--project", str(a)), "")
            self.assertEqual(list(a.iterdir()), [])  # the project folder is not touched
            self.run_prompt(home, "off")
            self.assertEqual(self.run_prompt(home, "--project", str(b)), "")
            self.run_prompt(home, "on")
            self.assertIn("⭐", self.run_prompt(home, "--project", str(b)))


if __name__ == "__main__":
    unittest.main()
