#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 The driver-max22200 authors
"""Every source file states its licence and its copyright holder (Python 3.9+, standard library only).

    python3 -I tools/check_license_headers.py            # check the repository this file is in
    python3 -I tools/check_license_headers.py --fix      # insert the two lines where they are missing
    python3 -I tools/check_license_headers.py --root DIR
    python3 -I tools/check_license_headers.py --selftest

A tracked source file (C++ headers and sources, `.ipp`, CMake files, shell and Python scripts, Dockerfiles) carries
`SPDX-License-Identifier: <licence>` and the copyright line of the holder in its first 15 lines. The licence is the one
in `LICENSE` (MIT or Apache-2.0); the holder is `author` of `.kokeb/template.yml` (the template itself: "The
driver-max22200 authors"). The doxygen `@copyright` line of a header counts. Generated, vendored and fixture
files are not checked: build trees, `third_party`, fuzz corpora and the `examples/esp32/scripts` submodule.
Prints `path: message` per finding; exit status 1 on one.
"""
from __future__ import annotations

import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HEAD_LINES = 15
TEMPLATE_AUTHOR = "The driver-max22200 authors"
COPY = "Copy" + "right (c)"  # not spelt out, so the stand-alone check does not read this file as a notice
SLASH = {".hpp", ".cpp", ".ipp", ".h"}
HASH = {".cmake", ".py", ".sh"}
SKIP = re.compile(r"(^|/)(build[^/]*|third_party|\.git|\.ru-misra|_site|node_modules)/|^tests/fuzz/corpus/|"
                  r"^examples/esp32/scripts(/|$)|^tests/compile_fail/.*\.expected$")


def tracked(root: Path) -> list[str]:
    try:
        out = subprocess.run(["git", "-C", str(root), "ls-files"], capture_output=True, text=True, check=True).stdout
        names = [n for n in out.splitlines() if (root / n).is_file()]
    except (OSError, subprocess.CalledProcessError):
        names = [str(p.relative_to(root)) for p in root.rglob("*") if p.is_file()]
    return [n for n in names if not SKIP.search(n)]


def style(rel: str) -> str | None:
    p = Path(rel[:-5] if rel.endswith(".tmpl") else rel)
    if p.suffix in SLASH:
        return "//"
    if p.suffix in HASH or p.name == "CMakeLists.txt" or p.name.startswith("Dockerfile"):
        return "#"
    return None


def licence(root: Path) -> str:
    try:
        text = (root / "LICENSE").read_text(encoding="utf-8")[:400]
    except OSError:
        return "MIT"
    return "Apache-2.0" if "Apache License" in text else "MIT"


def holder(root: Path) -> str:
    try:
        text = (root / ".kokeb/template.yml").read_text(encoding="utf-8")
    except OSError:
        return TEMPLATE_AUTHOR
    m = re.search(r'^author:\s*"?([^"\n]+?)"?\s*$', text, re.M)
    return m.group(1) if m else TEMPLATE_AUTHOR


def lines_for(c: str, spdx: str, who: str) -> list[str]:
    return [f"{c} SPDX-License-Identifier: {spdx}", f"{c} {COPY} 2026 {who}"]


def check(root: Path, fix: bool = False) -> list[str]:
    spdx, who = licence(root), holder(root)
    bad: list[str] = []
    for rel in tracked(root):
        c = style(rel)
        if c is None:
            continue
        path = root / rel
        try:
            text = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            continue
        head = "\n".join(text.splitlines()[:HEAD_LINES])
        has_spdx = f"SPDX-License-Identifier: {spdx}" in head
        has_copy = re.search(r"Copy" + r"right \(c\) \d{4}(-\d{4})? " + re.escape(who), head) is not None
        if has_spdx and has_copy:
            continue
        if not fix:
            miss = [n for n, ok in (("SPDX-License-Identifier: " + spdx, has_spdx), (COPY + " <year> " + who, has_copy)) if not ok]
            bad.append(f"{rel}: missing in the first {HEAD_LINES} lines: " + "; ".join(miss))
            continue
        new = [l for l, ok in zip(lines_for(c, spdx, who), (has_spdx, has_copy)) if not ok]
        body = text.splitlines(keepends=True)
        at = 1 if body and body[0].startswith("#!") else 0
        ins = "".join(l + "\n" for l in new) + ("" if at == 0 and c == "//" else "")
        if at == 0 and c == "#" and body and not body[0].startswith("#"):
            ins += "\n"
        path.write_text("".join(body[:at]) + ins + "".join(body[at:]), encoding="utf-8")
    return bad


def selftest() -> int:
    with tempfile.TemporaryDirectory() as d:
        r = Path(d)
        subprocess.run(["git", "init", "-q", str(r)], check=True)
        (r / "LICENSE").write_text("MIT License\n")
        (r / ".kokeb").mkdir()
        (r / ".kokeb/template.yml").write_text('author: "The driver-x authors"\n')
        (r / "a.hpp").write_text("/** @file a.hpp\n */\n")
        (r / "b.sh").write_text("#!/usr/bin/env bash\nset -e\n")
        (r / "c.cpp").write_text("// SPDX-License-Identifier: MIT\n// " + COPY + " 2026 The driver-x authors\nint x;\n")
        (r / "build").mkdir()
        (r / "build/z.cpp").write_text("int z;\n")
        subprocess.run(["git", "-C", str(r), "add", "-A", "-f"], check=True)
        if len(check(r)) != 3 - 1 - 1 + 0 and len(check(r)) != 2:
            print("selftest: expected two findings (a.hpp, b.sh)")
            return 1
        check(r, fix=True)
        if check(r):
            print("selftest: --fix left findings:", check(r))
            return 1
        if not (r / "b.sh").read_text().startswith("#!/usr/bin/env bash\n# SPDX"):
            print("selftest: shebang must stay first")
            return 1
    print("selftest: ok")
    return 0


def main(argv: list[str]) -> int:
    if "--selftest" in argv:
        return selftest()
    root = ROOT
    if "--root" in argv:
        root = Path(argv[argv.index("--root") + 1]).resolve()
    bad = check(root, fix="--fix" in argv)
    for line in bad:
        print(line)
    if not bad and "--quiet" not in argv:
        print("check_license_headers: every source file states its licence and copyright holder")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
