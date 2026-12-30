#!/usr/bin/env python3
"""Statically compare Salt grain usage with the OOBE grain definitions.

This tool is deliberately read-only. It does not evaluate Jinja, execute Salt
or modify JSON. Run from any working directory:

    python scripts/oobe/lint_grains.py

What to install is asked from the node tree (see tree.py), which is checked for
mistakes here; the other grains the Salt files read need a question each.
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

import tree
from common import loads_json

HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[1]
DEFAULT_SALT_ROOT = REPO_ROOT / "srv" / "salt"
DEFAULT_GRAINS_DIR = HERE / "config" / "grains"

# Salt's built-in grains are not user-defined inputs for this configurator.
BUILTIN_GRAINS = {
	"os", "os_family", "osfullname", "osrelease", "osrelease_info",
	"oscodename", "osarch", "kernel", "kernelrelease", "kernelversion",
	"cpuarch", "num_cpus", "num_gpus", "mem_total", "host", "fqdn",
	"domain", "localhost", "id", "nodename", "manufacturer", "productname",
	"serialnumber", "biosversion", "biosreleasedate", "pythonversion",
}  # fmt: skip
INTERNAL_GRAINS = {"oobe_preview"}
# security.allow_remote_access is left out of OOBE on purpose.
EXTERNAL_GRAINS = {
	"devel.git.config",
	"packages.override",
	"security.allow_remote_access",
}
GRAIN_PATH = r"[a-z][a-z0-9_]*(?:[.:][a-z][a-z0-9_]*)*"
# Grain access patterns. A small static recognizer, not a Jinja parser.
# Dynamic access (a variable instead of a literal) is invisible to it; the
# discovered groups are the dynamic part that is known to be read.
GRAIN_PATTERNS = (
	re.compile(rf"\bgrains\s*\.\s*get\s*\(\s*(['\"])({GRAIN_PATH})\1"),
	re.compile(rf"\bgrains\s*\[\s*(['\"])({GRAIN_PATH})\1\s*\]"),
	re.compile(rf"\bgrains\.get'\]\s*\(\s*(['\"])({GRAIN_PATH})\1"),
)
GRAIN_ATTRIBUTE = re.compile(r"\bgrains\s*\.\s*([a-z][a-z0-9_]*)\b")
JINJA_COMMENT = re.compile(r"\{#.*?#\}", re.S)


@dataclass(frozen=True)
class Finding:
	severity: str
	code: str
	message: str
	details: tuple[str, ...] = ()


def _without_comments(source: str) -> str:
	"""Remove Jinja comments and full-line YAML/SLS comments."""
	source = JINJA_COMMENT.sub("", source)
	return "\n".join(
		line
		for line in source.splitlines()
		if not line.lstrip().startswith("#")
	)


def scan_salt(salt_root: Path):
	"""Return {grain path: locations} for the grains the Salt files read."""
	references: dict[str, set[str]] = defaultdict(set)
	for path in sorted(salt_root.rglob("*")):
		relative = path.relative_to(salt_root)
		if not path.is_file() or "files" in relative.parts:
			continue
		if path.suffix not in {".sls", ".jinja", ".j2"}:
			continue
		try:
			raw = path.read_text(encoding="utf-8")
		except (OSError, UnicodeError) as exc:
			raise RuntimeError(f"cannot read {path}: {exc}") from exc
		source = _without_comments(raw)

		def location(offset: int, source=source, name=relative.as_posix()):
			return f"{name}:{source.count(chr(10), 0, offset) + 1}"

		for pattern in GRAIN_PATTERNS:
			for match in pattern.finditer(source):
				grain = match.group(2).replace(":", ".")
				references[grain].add(location(match.start()))
		for match in GRAIN_ATTRIBUTE.finditer(source):
			if match.group(1) not in {"get", "items", "keys", "values"}:
				references[match.group(1)].add(location(match.start()))
	# map.jinja reads these through a loop.
	for grain in ("packages.extra", "packages.exclude"):
		references[grain].add("map.jinja")
	return dict(references)


def _related(a: str, b: str) -> bool:
	"""True if one grain path is the other or a parent of it."""
	return a == b or a.startswith(b + ".") or b.startswith(a + ".")


def load_oobe_definitions(grains_dir: Path):
	definitions: dict[str, dict] = {}
	locations: dict[str, Path] = {}
	findings: list[Finding] = []

	files = sorted(grains_dir.glob("*.json"))
	if not files:
		raise RuntimeError(f"no grain JSON files found in {grains_dir}")

	for path in files:
		try:
			document = loads_json(path.read_text(encoding="utf-8"))
		except (OSError, UnicodeError, ValueError) as exc:
			findings.append(
				Finding(
					"ERROR", "JSON001", f"{path.name}: cannot load JSON: {exc}"
				)
			)
			continue
		if not isinstance(document, dict) or not isinstance(
			document.get("grains"), list
		):
			findings.append(
				Finding(
					"ERROR",
					"JSON002",
					f"{path.name}: expected an object with a 'grains' array",
				)
			)
			continue

		for item in document["grains"]:
			if not isinstance(item, dict) or not isinstance(
				item.get("name"), str
			):
				findings.append(
					Finding(
						"ERROR",
						"JSON003",
						f"{path.name}: malformed grain definition (missing string 'name')",
					)
				)
				continue
			name = item["name"]
			if not re.fullmatch(GRAIN_PATH.replace("[.:]", r"\."), name):
				findings.append(
					Finding(
						"ERROR",
						"JSON003",
						f"{path.name}: invalid grain path {name!r}",
					)
				)
				continue
			if name in definitions:
				findings.append(
					Finding(
						"ERROR",
						"JSON004",
						f"grain {name!r} is defined more than once",
						(locations[name].name, path.name),
					)
				)
				continue
			definitions[name] = item
			locations[name] = path
	return definitions, locations, findings


def _condition_grains(value) -> set[str]:
	found: set[str] = set()
	if isinstance(value, dict):
		if isinstance(value.get("grain"), str):
			found.add(value["grain"])
		for child in value.values():
			found.update(_condition_grains(child))
	elif isinstance(value, list):
		for child in value:
			found.update(_condition_grains(child))
	return found


def lint(salt_root: Path, grains_dir: Path) -> list[Finding]:
	references = scan_salt(salt_root)
	definitions, locations, findings = load_oobe_definitions(grains_dir)

	# Valid Salt inputs that are not questions of the wizard.
	read = {
		grain
		for grain in references
		if grain.split(".")[0] not in BUILTIN_GRAINS | INTERNAL_GRAINS
		and grain not in EXTERNAL_GRAINS
	}

	for grain in sorted(read):
		if not any(_related(grain, name) for name in definitions):
			findings.append(
				Finding(
					"WARNING",
					"GRAIN001",
					f"Salt reads grain {grain!r}, but OOBE has no definition",
					tuple(sorted(references[grain])),
				)
			)
	for name in sorted(definitions):
		if not any(_related(name, grain) for grain in read | EXTERNAL_GRAINS):
			findings.append(
				Finding(
					"WARNING",
					"GRAIN002",
					f"OOBE defines grain {name!r}, but no Salt reference was found",
					(locations[name].name,),
				)
			)

	for name, definition in definitions.items():
		for condition_name in sorted(
			_condition_grains(definition.get("when"))
		):
			if condition_name not in definitions:
				findings.append(
					Finding(
						"ERROR",
						"GRAIN003",
						f"grain {name!r} has a condition referencing undefined OOBE grain {condition_name!r}",
						(locations[name].name,),
					)
				)

	findings.extend(
		Finding("ERROR", "TREE001", message)
		for message in tree.Tree(salt_root).problems()
	)
	return sorted(
		findings, key=lambda item: (item.severity, item.code, item.message)
	)


def check(
	salt_root: Path = DEFAULT_SALT_ROOT,
	grains_dir: Path = DEFAULT_GRAINS_DIR,
	out=sys.stderr,
) -> bool:
	"""Print the findings to `out`; True when none needs action."""
	findings = lint(salt_root, grains_dir)
	if findings:
		print("Grain consistency check:", file=out)
	for finding in findings:
		print(
			f"{finding.severity:7} {finding.code}: {finding.message}", file=out
		)
		for detail in finding.details:
			print(f"         - {detail}", file=out)
	return not any(f.severity in ("ERROR", "WARNING") for f in findings)


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(description=__doc__)
	parser.add_argument("--salt-root", type=Path, default=DEFAULT_SALT_ROOT)
	parser.add_argument("--grains-dir", type=Path, default=DEFAULT_GRAINS_DIR)
	args = parser.parse_args(argv)

	if not args.salt_root.is_dir():
		parser.error(
			f"Salt root does not exist or is not a directory: {args.salt_root}"
		)
	if not args.grains_dir.is_dir():
		parser.error(
			f"grain definitions directory does not exist: {args.grains_dir}"
		)

	try:
		clean = check(args.salt_root, args.grains_dir, out=sys.stdout)
	except (OSError, RuntimeError) as exc:
		print(f"lint_grains.py: {exc}", file=sys.stderr)
		return 2
	if clean:
		print("No grain inconsistencies found.")
	return 0 if clean else 1


if __name__ == "__main__":
	raise SystemExit(main())
