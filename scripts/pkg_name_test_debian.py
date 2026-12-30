#!/usr/bin/env python3
"""Report names in the Debian package map that apt does not know."""

import ast
import re
import subprocess
from pathlib import Path

MAP = Path(__file__).resolve().parents[1] / "srv" / "salt" / "map.jinja"

# Only the Debian block is a literal; 'Windows' refers to another file.
block = re.search(r"'Debian': (\{.*?\})", MAP.read_text(encoding="utf-8"), re.S)
packages = [
	name
	for value in ast.literal_eval(block[1]).values()
	for name in ([value] if isinstance(value, str) else value)
]

for p in sorted(set(packages)):
	out = subprocess.run(
		["apt-cache", "show", p], capture_output=True, text=True
	).stdout
	if f"Package: {p}\n" not in out:
		print(f"NOT FOUND: {p}")
