"""Package previews: which packages would Salt install for a choice?

Salt itself answers. ``salt-call --local state.show_low_sls packages`` renders
the package states the current answers select (srv/salt/packages/init.sls
includes them). It queries no installed package database and applies no
states, so it needs no root privileges.

An option's packages are what it adds:
  multi_choice  packages(answers + option) - packages(answers)
  choice        packages(option) - packages shared by all the options.

Packages that come anyway are not repeated under every option.
"""

import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SALT_ROOT = ROOT.parents[1] / "srv" / "salt"
TIMEOUT = 120  # seconds per salt-call
BASELINE = object()  # job key: the answers without the grain being previewed


class PreviewError(Exception):
	"""A render failed; the message is shown to the user."""


def _nested_grains(answers):
	"""Convert OOBE's dotted definition names into Salt's nested grain dict."""
	grains = {}
	for path, value in answers.items():
		parts = path.split(".")
		current = grains
		for part in parts[:-1]:
			child = current.setdefault(part, {})
			if not isinstance(child, dict):
				raise ValueError(
					f"conflicting grain paths: {path!r} overlaps a scalar grain"
				)
			current = child
		leaf = parts[-1]
		if isinstance(current.get(leaf), dict):
			raise ValueError(
				f"conflicting grain paths: {path!r} overlaps a nested grain"
			)
		current[leaf] = value
	return grains


def installed_packages(lowstate):
	"""Names of all packages in the rendered low-state chunks."""
	names = set()
	for chunk in lowstate:
		if chunk.get("fun") != "installed":
			continue
		if chunk.get("state") == "pkg":
			# `pkgs` items are names or {name: version}.
			for item in chunk.get("pkgs") or [chunk.get("name")]:
				names.add(next(iter(item)) if isinstance(item, dict) else item)
		elif chunk.get("state") == "chocolatey":
			names.add(chunk.get("name"))
	names.discard(None)
	return names


def render(salt_root, grains):
	"""Render the package states and return their package names."""
	with tempfile.TemporaryDirectory(prefix="oobe-salt-") as tmp:
		config = {  # JSON is valid YAML, so no quoting to get wrong
			"root_dir": tmp,
			"file_client": "local",
			"file_roots": {"base": [str(salt_root)]},
			"pki_dir": os.path.join(tmp, "pki"),
			"cachedir": os.path.join(tmp, "cache"),
			"sock_dir": os.path.join(tmp, "sock"),
			"log_file": os.path.join(tmp, "log"),
			"grains": grains,
		}
		Path(tmp, "minion").write_text(json.dumps(config), encoding="utf-8")
		command = [
			"salt-call",
			"--local",
			"-c",
			tmp,
			"--out=json",
			"--no-color",
			"state.show_low_sls",
			"packages",
		]
		try:
			run = subprocess.run(
				command, capture_output=True, text=True, timeout=TIMEOUT
			)
		except (OSError, subprocess.TimeoutExpired) as exc:
			raise PreviewError(f"cannot run salt-call: {exc}") from exc

	# Salt logs to stderr. Its state renderer can return an error as a list of
	# strings even when the process exit code is zero, so validate the result.
	try:
		lowstate = json.loads(run.stdout)["local"]
	except (ValueError, KeyError, TypeError):
		tail = (run.stderr.strip().splitlines() or ["no output"])[-1]
		raise PreviewError(f"unreadable salt-call output: {tail}") from None

	if not isinstance(lowstate, list) or not all(
		isinstance(chunk, dict) for chunk in lowstate
	):
		message = str(lowstate[0] if lowstate else lowstate)
		first_line = message.splitlines()[0] if message else "unknown error"
		raise PreviewError(first_line.split("Jinja error: ")[-1])
	if run.returncode:
		tail = (run.stderr.strip().splitlines() or ["unknown Salt error"])[-1]
		raise PreviewError(
			f"salt-call exited with status {run.returncode}: {tail}"
		)

	return installed_packages(lowstate)


class Previewer:
	def __init__(self, salt_root=SALT_ROOT, workers=4):
		self.salt_root = Path(salt_root)
		self.workers = min(workers, os.cpu_count() or 1)
		self._cache = {}

	def _packages(self, answers):
		"""Packages for these dotted OOBE answers, cached when successful."""
		key = json.dumps(answers, sort_keys=True)
		if key not in self._cache:
			try:
				grains = _nested_grains(answers)
				# The map.jinja preview flag disables host-dependent lookups
				# (user.info, file.find, cmd.run) during package rendering.
				grains["oobe_preview"] = True
				self._cache[key] = frozenset(render(self.salt_root, grains))
			except (PreviewError, ValueError) as exc:
				return exc
		return self._cache[key]

	def preview(self, name, values, exclusive, answers):
		"""Return {value: sorted added packages, or PreviewError}.

		``answers`` are the dotted grain answers collected so far.
		``exclusive`` is True for a ``choice`` grain and False for a
		``multi_choice`` grain.
		"""
		base = {key: value for key, value in answers.items() if key != name}
		jobs = {
			value: {**base, name: value if exclusive else [value]}
			for value in values
		}
		if not exclusive:
			jobs[BASELINE] = base

		with ThreadPoolExecutor(self.workers) as pool:
			outcomes = dict(zip(jobs, pool.map(self._packages, jobs.values())))

		if exclusive:
			# The common set is meaningful only if every alternative rendered.
			# Intersecting only successful alternatives silently overstates the
			# additions for those alternatives when another one failed.
			failed = [
				outcome
				for outcome in outcomes.values()
				if isinstance(outcome, PreviewError)
			]
			if failed:
				return {value: failed[0] for value in values}
			good = list(outcomes.values())
			common = frozenset.intersection(*good) if good else frozenset()
		else:
			common = outcomes.pop(BASELINE)
			if isinstance(common, PreviewError):
				return {value: common for value in values}

		return {
			value: outcome
			if isinstance(outcome, PreviewError)
			else sorted(outcome - common)
			for value, outcome in outcomes.items()
		}
