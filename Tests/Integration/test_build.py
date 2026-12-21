"""Exercise content signatures independently of filesystem modification times."""
from pathlib import Path
import os
import runpy
import sys
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]


class CachePublicationTests(unittest.TestCase):
    def test_interrupted_marker_publication_cannot_reuse_new_object_as_old(self):
        from unittest.mock import patch

        helper = runpy.run_path(str(ROOT / "scripts" / "compile.py"))
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder)
            source, output = directory / "probe.c", directory / "probe.o"
            marker = output.with_suffix(".o.sha256")
            source.write_bytes(b"original")
            args = ["compile.py", str(output), str(source), "fake", "cc"]

            def compile_object(command, *, check):
                self.assertTrue(check)
                Path(command[-1]).write_bytes(source.read_bytes())

            replace = Path.replace

            def interrupted(path, destination):
                if destination == marker:
                    raise OSError("marker publication interrupted")
                return replace(path, destination)

            with patch.object(sys, "argv", args), \
                 patch.object(subprocess, "check_output", return_value=b"fake cc 1"), \
                 patch.object(subprocess, "run", side_effect=compile_object) as compiler:
                helper["main"]()
                self.assertEqual(output.read_bytes(), b"original")
                source.write_bytes(b"modified")
                with patch.object(Path, "replace", interrupted), self.assertRaisesRegex(OSError, "interrupted"):
                    helper["main"]()
                source.write_bytes(b"original")
                helper["main"]()
                self.assertEqual(output.read_bytes(), b"original")
                self.assertEqual(compiler.call_count, 3)
                helper["main"]()
                self.assertEqual(compiler.call_count, 3)


class BuildTests(unittest.TestCase):
    def test_same_timestamp_source_change_invalidates_object(self):
        with tempfile.TemporaryDirectory(dir=ROOT / "build") as folder:
            directory = Path(folder)
            source, output, executable = directory / "probe.m", directory / "probe.o", directory / "probe"
            source.write_text("int main(void) { return 3; }\n")
            original = source.stat()
            command = ["python3", "scripts/compile.py", str(output), str(source), "xcrun", "clang", "-x", "objective-c"]
            subprocess.run(command, cwd=ROOT, check=True)
            before = output.read_bytes()
            source.write_text("int main(void) { return 4; }\n")
            os.utime(source, ns=(original.st_atime_ns, original.st_mtime_ns))
            subprocess.run(command, cwd=ROOT, check=True)
            self.assertNotEqual(before, output.read_bytes())
            subprocess.run(["xcrun", "clang", str(output), "-o", str(executable)], check=True)
            self.assertEqual(subprocess.run([str(executable)]).returncode, 4)
            unchanged = output.stat().st_mtime_ns
            subprocess.run(command, cwd=ROOT, check=True)
            self.assertEqual(output.stat().st_mtime_ns, unchanged)


if __name__ == "__main__":
    unittest.main(verbosity=2)
