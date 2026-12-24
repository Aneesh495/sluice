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

if __name__=='__main__':
    unittest.main(verbosity=2)
