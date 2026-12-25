"""Select an existing compiler only after the actual sanitizer/fuzzer smoke test."""
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile


def query(*args):
    try:
        result = subprocess.run(args, capture_output=True, text=True, timeout=15, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return result.stdout.strip() if result.returncode == 0 else ""


def candidates():
    paths = []
    if shutil.which("brew"):
        names = query("brew", "list", "--formula").splitlines()
        versions = sorted((name for name in names if re.fullmatch(r"llvm@[0-9]+", name)),
                          key=lambda name: int(name.split("@")[1]), reverse=True)
        for name in ["llvm", *versions]:
            prefix = query("brew", "--prefix", name)
            if prefix:
                paths.append(str(Path(prefix) / "bin" / "clang"))
    if shutil.which("xcrun"):
        path = query("xcrun", "--find", "clang")
        if path:
            paths.append(path)
    path = shutil.which("clang")
    if path:
        paths.append(path)
    return [path for path in dict.fromkeys(paths) if os.path.isfile(path) and os.access(path, os.X_OK)]


def supports_fuzzer(compiler):
    # This is only a toolchain capability probe, not a substitute for the
    # complete 20,000-input native acceptance campaign.
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        source = root / "capability.c"
        binary = root / "capability"
        source.write_text("#include <stddef.h>\n#include <stdint.h>\n"
                          "int LLVMFuzzerTestOneInput(const uint8_t *data, size_t size) "
                          "{ (void)data; (void)size; return 0; }\n")
        sdk = query("xcrun", "--show-sdk-path") if shutil.which("xcrun") else ""
        flags = ["-isysroot", sdk] if sdk else []
        commands = [[compiler, *flags, "-O1", "-fsanitize=fuzzer,address,undefined",
                     str(source), "-o", str(binary)], [str(binary), "-runs=1"]]
        for command in commands:
            try:
                result = subprocess.run(command, capture_output=True, text=True, timeout=20, check=False)
            except (OSError, subprocess.TimeoutExpired):
                return False
            if result.returncode != 0:
                return False
        return True


def select(paths, probe=supports_fuzzer):
    for path in paths:
        if probe(path):
            return path
        print(f"Compiler lacks working fuzzer/sanitizers: {path}", file=sys.stderr)
    return None


def main():
    selected = select(candidates())
    if selected is None:
        print("No installed compiler passed the fuzzer/sanitizer probe.", file=sys.stderr)
        return 1
    print(selected)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
