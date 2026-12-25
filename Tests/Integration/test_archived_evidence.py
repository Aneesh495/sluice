"""The historical evidence must bind to its historical source, never current code."""
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
HISTORICAL_SOURCE = Path(sys.argv[1]).resolve()
sys.argv = sys.argv[:1]
REPORT = ROOT / "verification/2026-10-18/report.json"
COMMAND = [sys.executable, str(ROOT / "scripts/verify_evidence.py"), str(REPORT)]

class ArchivedEvidenceTests(unittest.TestCase):
    def test_historical_and_current_source_cannot_be_confused(self):
        accepted = subprocess.run([*COMMAND, "--source-root", str(HISTORICAL_SOURCE)], capture_output=True)
        self.assertEqual(accepted.returncode, 0, accepted.stderr)
        self.assertTrue(json.loads(accepted.stdout)["verified"])
        rejected = subprocess.run(COMMAND, capture_output=True)
        self.assertNotEqual(rejected.returncode, 0)
        self.assertIn(b"Source manifest is stale", rejected.stderr)

    def test_modified_historical_source_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            cloned = Path(temp) / "source"
            shutil.copytree(HISTORICAL_SOURCE, cloned)
            with (cloned / "Makefile").open("ab") as stream:
                stream.write(b"\n# deliberately altered\n")
            rejected = subprocess.run([*COMMAND, "--source-root", str(cloned)], capture_output=True)
            self.assertNotEqual(rejected.returncode, 0)
            self.assertIn(b"Source manifest is stale", rejected.stderr)

if __name__ == "__main__":
    unittest.main(verbosity=2)
