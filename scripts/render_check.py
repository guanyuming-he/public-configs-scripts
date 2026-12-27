#!/usr/bin/env python3
"""Render the highstate for many grain choices and report what breaks.

Nothing is applied. Each render must succeed and every requisite must point at
a state that exists. Run on Linux; Windows is rendered in preview mode.

  render_check.py        nothing selected, everything per desktop, Windows
  render_check.py --all  also each grain choice on its own
"""

import argparse
import getpass
import json
import os
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from fnmatch import fnmatch
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent
SALT_ROOT = SCRIPTS.parent / "srv" / "salt"
sys.path.insert(0, str(SCRIPTS / "oobe"))

from common import discover_groups, nest_grains  # noqa: E402

# Salt 3008 reports these itself; 3007 renders them without complaint.
REQUISITES = ("require", "watch", "onchanges", "onfail", "prereq")
DESKTOP = "desktop.environment"  # a single choice, unlike the other groups
SYSTEM = {"system.timezone": "Etc/UTC", "system.locale": "en_US.UTF-8"}


def scenarios(full):
	groups = discover_groups(SALT_ROOT)
	linux = {
		"os_family": "Debian",
		"main_user": os.environ.get("SUDO_USER") or getpass.getuser(),
	}
	everything = {k: v for k, v in groups.items() if k != DESKTOP}

	yield "linux, nothing selected", linux
	for desktop in groups[DESKTOP]:
		choice = nest_grains({**everything, **SYSTEM, DESKTOP: desktop})
		yield f"linux, everything, {desktop}", {**linux, **choice}
	yield (
		"windows, everything",
		{
			**nest_grains({**everything, **SYSTEM}),
			"os_family": "Windows",
			"main_user": "check",
			"oobe_preview": True,
		},
	)
	if not full:
		return
	for group, values in groups.items():
		for value in values:
			choice = value if group == DESKTOP else [value]
			grains = {**linux, **nest_grains({group: choice})}
			yield f"linux, {group}={value}", grains


def missing_requisites(chunks):
	for chunk in chunks:
		for kind in REQUISITES:
			for requisite in chunk.get(kind, []):
				if isinstance(requisite, dict):
					[(module, target)] = requisite.items()
				else:
					module, target = None, requisite
				if module == "sls":
					found = any(fnmatch(c["__sls__"], target) for c in chunks)
				else:
					found = any(
						module in (None, c["state"])
						and target in (c["__id__"], c["name"])
						for c in chunks
					)
				if not found:
					name = f"{module}: {target}" if module else target
					yield f"{chunk['__id__']} {kind}s missing {name}"


def check(scenario):
	"""Return the problems found when rendering one scenario."""
	_, grains = scenario
	with tempfile.TemporaryDirectory(prefix="render-check-") as tmp:
		config = {
			"root_dir": tmp,
			"file_client": "local",
			"file_roots": {"base": [str(SALT_ROOT)]},
			"pki_dir": os.path.join(tmp, "pki"),
			"cachedir": os.path.join(tmp, "cache"),
			"sock_dir": os.path.join(tmp, "sock"),
			"log_file": os.path.join(tmp, "log"),
			"grains": grains,
		}
		Path(tmp, "minion").write_text(json.dumps(config), encoding="utf-8")
		command = ["salt-call", "--local", "-c", tmp, "--out=json"]
		command += ["--no-color", "state.show_lowstate"]
		# desktop/windows.sls compares USERNAME with main_user.
		env = {**os.environ, "USERNAME": grains["main_user"]}
		try:
			run = subprocess.run(
				command, capture_output=True, text=True, timeout=300, env=env
			)
			chunks = json.loads(run.stdout)["local"]
		except (OSError, subprocess.TimeoutExpired) as exc:
			return [f"cannot run salt-call: {exc}"]
		except (ValueError, KeyError, TypeError):
			return [(run.stderr or run.stdout)[-2000:] or "no output"]
	# Render errors come back as a list of strings.
	if not all(isinstance(chunk, dict) for chunk in chunks):
		return [str(chunk) for chunk in chunks]
	return list(missing_requisites(chunks))


def main():
	parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
	parser.add_argument(
		"--all", action="store_true", help="also each grain choice on its own"
	)
	todo = list(scenarios(parser.parse_args().all))
	failed = 0
	with ThreadPoolExecutor(os.cpu_count() or 1) as pool:
		for (name, _), problems in zip(todo, pool.map(check, todo)):
			if problems:
				failed += 1
				print(f"FAIL {name}", *problems[:10], sep="\n  ")
	print(f"render: {len(todo) - failed} of {len(todo)} scenarios ok")
	return 1 if failed else 0


if __name__ == "__main__":
	sys.exit(main())
