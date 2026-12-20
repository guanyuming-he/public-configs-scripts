"""Package previews: which packages would Salt install for a choice?

Salt itself answers. `salt-call --local state.show_lowstate` only renders the
states: it queries nothing on the system and needs no root. It runs with a
throwaway config that points at the repository's srv/salt, so the previews
come from the very same logic as the real run, with no second copy of it here.

An option's packages are what it adds:
  multi_choice  packages(answers + option) - packages(answers)
  choice        packages(option) - packages shared by all the options
Packages that come anyway are not repeated under every option.
"""

import json
import os
import subprocess
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SALT_ROOT = Path(__file__).resolve().parents[2] / "srv" / "salt"
TIMEOUT = 120  # seconds per salt-call
BASELINE = object()  # job key: the answers without the grain being previewed


class PreviewError(Exception):
	"""A render failed; the message is shown to the user."""


def installed_packages(lowstate):
	"""Names of all packages that the rendered state chunks install."""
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
	"""Render the states with these grains and return the package names."""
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
			"salt-call", "--local", "-c", tmp,
			"--out=json", "--no-color", "state.show_lowstate",
		]  # fmt: skip
		try:
			run = subprocess.run(
				command, capture_output=True, text=True, timeout=TIMEOUT
			)
		except (OSError, subprocess.TimeoutExpired) as exc:
			raise PreviewError(f"cannot run salt-call: {exc}") from exc

	# stdout is pure JSON (Salt logs to stderr) but the exit code is 0 even
	# when rendering failed, so the shape of the result tells success apart.
	try:
		lowstate = json.loads(run.stdout)["local"]
	except (ValueError, KeyError, TypeError):
		tail = (run.stderr.strip().splitlines() or ["no output"])[-1]
		raise PreviewError(f"unreadable salt-call output: {tail}") from None
	if not isinstance(lowstate, list) or not all(
		isinstance(chunk, dict) for chunk in lowstate
	):
		# A failed render is reported as a list of message strings.
		message = str(lowstate[0] if lowstate else lowstate)
		first_line = message.splitlines()[0] if message else "unknown error"
		raise PreviewError(first_line.split("Jinja error: ")[-1])
	return installed_packages(lowstate)


class Previewer:
	def __init__(self, salt_root=SALT_ROOT, workers=4):
		self.salt_root = salt_root
		self.workers = min(workers, os.cpu_count() or 1)
		self._cache = {}

	def _packages(self, grains):
		"""Packages for these grains, or the PreviewError (cached if fine)."""
		key = json.dumps(grains, sort_keys=True)
		if key not in self._cache:
			try:
				self._cache[key] = frozenset(
					render(self.salt_root, grains)
				)
			except PreviewError as exc:
				return exc
		return self._cache[key]

	def preview(self, name, values, exclusive, answers):
		"""Return {value: sorted package list, or PreviewError}.

		`answers` are the grains given so far; `exclusive` is True for a
		`choice` grain (one option) and False for a `multi_choice` grain.
		"""
		base = {k: v for k, v in answers.items() if k != name}
		jobs = {
			value: {**base, name: value if exclusive else [value]}
			for value in values
		}
		if not exclusive:
			jobs[BASELINE] = base
		with ThreadPoolExecutor(self.workers) as pool:
			outcomes = dict(zip(jobs, pool.map(self._packages, jobs.values())))

		if exclusive:
			good = [o for o in outcomes.values() if isinstance(o, frozenset)]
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
