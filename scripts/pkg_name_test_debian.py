#!/usr/bin/env python3
"""Report names in the Debian package map that apt does not know."""

import json
import subprocess
from pathlib import Path

MAP = Path(__file__).resolve().parents[1] / "srv" / "salt" / "package_map.json"

# package_map.json is the source of truth shared by Salt and the OOBE tools.
package_map = json.loads(MAP.read_text(encoding="utf-8"))
packages = []
for value in package_map["Debian"].values():
	items = value if isinstance(value, list) else [value]
	for item in items:
		if item is None:
			continue
		if isinstance(item, str):
			packages.append(item)
		else:
			packages.append(item["name"])

for p in sorted(set(packages)):
	out = subprocess.run(
		["apt-cache", "show", p], capture_output=True, text=True
	).stdout
	if f"Package: {p}\n" not in out:
		print(f"NOT FOUND: {p}")
