"""The seven bad inputs from docs/03-data-rules.md, through the script used in the demo."""

import subprocess
import sys

from clinical_platform.config import ROOT


def test_all_seven_bad_inputs_are_handled():
    run = subprocess.run([sys.executable, "scripts/show_bad_inputs.py"], cwd=ROOT,
                         capture_output=True, text=True, timeout=60)
    assert run.returncode == 0, run.stderr
    replies = [line.strip() for line in run.stdout.splitlines() if "->" in line]
    expected = ["Removed line 2. The value is impossible", "Converted to 6.5 %",
                "Removed line 4. A date is not a real", "Removed line 5. The patient is not in",
                "Removed line 7. Every column is identical", "Removed line 8. The date is before the patient",
                "First: 50. Second: refused."]
    assert len(replies) == len(expected)
    for reply, start in zip(replies, expected):
        assert reply.startswith("-> " + start)
