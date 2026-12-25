"""Exercise Make's tool selection without requiring installed Homebrew LLVM."""
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
MAKE = shutil.which('make')


class FuzzCompilerTests(unittest.TestCase):
    def check_selection(self, llvm_installed):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/'bin').mkdir()
            llvm = root/'llvm'
            (llvm/'bin').mkdir(parents=True)
            homebrew = root/'bin'/'brew'
            homebrew.write_text(f'#!/bin/sh\nprintf "%s\\n" "{llvm}"\n')
            xcrun = root/'bin'/'xcrun'
            fallback = root/'apple-clang'
            xcrun.write_text(f'#!/bin/sh\nif [ "$1" = "--find" ]; then printf "%s\\n" "{fallback}"; else printf "/sdk\\n"; fi\n')
            for p in (homebrew,xcrun):
                p.chmod(0o755)
            if llvm_installed:
                compiler = llvm/'bin'/'clang'
                compiler.write_text('#!/bin/sh\nexit 0\n')
                compiler.chmod(0o755)
            else:
                compiler = fallback
                compiler.write_text('#!/bin/sh\nexit 0\n')
                compiler.chmod(0o755)
            env = {**os.environ, 'PATH':str(root/'bin')+os.pathsep+os.environ['PATH']}
            env.pop('FUZZ_CC',None)
            run = subprocess.run([MAKE,'-s','-f','Makefile','-f','-','print-fuzz'],
                                 input='print-fuzz:\n\t@printf "%s\\n" "$(FUZZ_CC)"\n',
                                 text=True,capture_output=True,cwd=ROOT,env=env)
            self.assertEqual(run.returncode,0,run.stderr)
            self.assertEqual(run.stdout.strip(),str(compiler))

    def test_brew_prefix_without_executable_uses_xcrun(self):
        self.check_selection(False)

    def test_installed_brew_llvm_is_selected(self):
        self.check_selection(True)

class FuzzCapabilitySelectionTests(unittest.TestCase):
    def test_selection_skips_incompatible_and_does_not_guess(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("select_fuzz_compiler", ROOT / "scripts/select_fuzz_compiler.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        tried = []
        def probe(path):
            tried.append(path)
            return path == "working"
        self.assertEqual(module.select(["broken", "working", "unused"], probe), "working")
        self.assertEqual(tried, ["broken", "working"])
        self.assertIsNone(module.select(["broken"], probe))
        self.assertIsNone(module.select([], probe))

    def test_probe_requires_successful_compile_and_execution(self):
        import importlib.util
        from unittest.mock import patch
        spec = importlib.util.spec_from_file_location("select_fuzz_compiler", ROOT / "scripts/select_fuzz_compiler.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        for compile_code, run_code, expected in ((1, 0, False), (0, 1, False), (0, 0, True)):
            responses = [subprocess.CompletedProcess([], compile_code, "", ""),
                         subprocess.CompletedProcess([], run_code, "", "")]
            with self.subTest(compile_code=compile_code, run_code=run_code), \
                    patch.object(module.shutil, "which", return_value=None), \
                    patch.object(module.subprocess, "run", side_effect=responses) as run:
                self.assertEqual(module.supports_fuzzer("compiler"), expected)
                self.assertEqual(run.call_count, 1 if compile_code else 2)
                self.assertIn("-fsanitize=fuzzer,address,undefined", run.call_args_list[0].args[0])
                if not compile_code:
                    self.assertIn("-runs=1", run.call_args_list[1].args[0])


if __name__=='__main__':
    unittest.main(verbosity=2)
