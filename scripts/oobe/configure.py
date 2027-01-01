#!/usr/bin/env python3
"""Interactive, unprivileged wizard that generates a Salt grains document.

    ./configure.py ask > grains.json
    sudo ./apply.py [--dry-run] < grains.json

The question engine uses config/schema.json and config/grains/*.json. The
privileged installer is deliberately a separate, dependency-free program.
"""

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from common import (
	loads_json,
	nest_grains,
	validate_grains_document,
)
from lint_grains import check as check_grains
from preview import PreviewError, Previewer
from tree import OS_FAMILY, Tree

ROOT = Path(__file__).resolve().parent
CONFIG_DIR = ROOT / "config"
SALT_ROOT = ROOT.parents[1] / "srv" / "salt"
# Conditions can ask for the platform the wizard runs on.
PLATFORM = "windows" if os.name == "nt" else "linux"


class DefinitionError(Exception):
	pass


def die(message):
	print(f"configure.py: {message}", file=sys.stderr)
	raise SystemExit(1)


def read_json(path):
	try:
		return loads_json(path.read_bytes())
	except (OSError, UnicodeError, ValueError) as exc:
		raise DefinitionError(f"{path}: {exc}") from exc


def load_definitions(config_dir):
	"""Return [(title, [grain definition, ...]), ...] in asking order."""
	try:
		from jsonschema import validators
		from jsonschema.exceptions import best_match
	except ImportError:
		raise DefinitionError(
			"the 'jsonschema' Python package is required to validate question definitions"
		)

	schema = read_json(config_dir / "schema.json")
	validator_class = validators.validator_for(schema)
	validator_class.check_schema(schema)
	validator = validator_class(schema)
	files = sorted((config_dir / "grains").glob("*.json"))
	if not files:
		raise DefinitionError(
			f"no definition files in {config_dir / 'grains'}"
		)

	groups, earlier = [], {}
	for path in files:
		document = read_json(path)
		error = best_match(validator.iter_errors(document))
		if error is not None:
			where = (
				"/".join(str(p) for p in error.absolute_path) or "(top level)"
			)
			raise DefinitionError(f"{path.name}: at {where}: {error.message}")
		for definition in document["grains"]:
			if definition["type"] in ("choice", "multi_choice") and "choices" not in definition:
				raise DefinitionError(
					f"{path.name}: grain {definition['name']!r} needs 'choices'"
				)
			check_definition(definition, earlier, path.name)
			earlier[definition["name"]] = definition
		groups.append((document["title"], document["grains"]))
	return groups


def choice_values(d):
	return [
		item["value"] if isinstance(item, dict) else item
		for item in d.get("choices", [])
	]


def choice_label(item):
	return item["label"] if isinstance(item, dict) else item


def check_definition(d, earlier, where):
	name = d["name"]

	def fail(message):
		return DefinitionError(f"{where}: grain {name!r}: {message}")

	if not re.fullmatch(
		r"[a-z][a-z0-9_]{0,63}(?:\.[a-z][a-z0-9_]{0,63})*", name
	):
		raise fail("name must be a grain path using dot-separated identifiers")
	if name in earlier:
		raise fail("duplicate name")
	if "choices" in d:
		values = choice_values(d)
		if len(set(values)) != len(values):
			raise fail("choice values must be unique")
	if "pattern" in d:
		try:
			re.compile(d["pattern"])
		except re.error as exc:
			raise fail(f"bad pattern: {exc}") from exc
	if "default" in d:
		problem = validate_value(d, d["default"])
		if problem:
			raise fail(f"default {problem}")
	if "when" in d:
		check_condition(d["when"], earlier, fail)


def check_condition(cond, earlier, fail):
	for key in ("all", "any"):
		if key in cond:
			for sub in cond[key]:
				check_condition(sub, earlier, fail)
			return
	if "not" in cond:
		check_condition(cond["not"], earlier, fail)
		return
	if "platform" in cond:
		return
	ref = cond["grain"]
	target = earlier.get(ref)
	if target is None:
		raise fail(f"'when' refers to {ref!r}, which is not defined earlier")
	kind = target["type"]
	if "is_set" in cond:
		return
	if "contains" in cond:
		if kind not in ("multi_choice", "string_list"):
			raise fail(
				f"'contains' needs a multi_choice or string_list grain, {ref!r} is {kind}"
			)
		if kind == "multi_choice" and cond["contains"] not in choice_values(
			target
		):
			raise fail(f"{cond['contains']!r} is not a choice of {ref!r}")
		return
	expected = cond["equals"]
	if kind == "boolean":
		fits = isinstance(expected, bool)
	elif kind == "choice":
		fits = expected in choice_values(target)
	elif kind in ("string", "user"):
		fits = isinstance(expected, str)
	else:
		fits = False
	if not fits:
		raise fail(
			f"'equals' value {expected!r} does not fit {ref!r} ({kind})"
		)


def evaluate(cond, answers):
	if "all" in cond:
		return all(evaluate(sub, answers) for sub in cond["all"])
	if "any" in cond:
		return any(evaluate(sub, answers) for sub in cond["any"])
	if "not" in cond:
		return not evaluate(cond["not"], answers)
	if "platform" in cond:
		return cond["platform"] == PLATFORM
	value = answers.get(cond["grain"])
	if "is_set" in cond:
		# An empty list is an answer, but nothing selected.
		return (value is not None and value != []) == cond["is_set"]
	if value is None:
		return False
	if "equals" in cond:
		return value == cond["equals"]
	return cond["contains"] in value


def windows_profile(name):
	"""Profile directory of a Windows account, or None.

	The profile list in the registry is where Windows itself records them.
	An account is found by the name of its profile folder, which is the
	account name, plus a suffix such as .000 or .DOMAIN when the name was
	taken before.
	"""
	import getpass
	import winreg

	if name.casefold() == getpass.getuser().casefold():
		profile = os.environ.get("USERPROFILE")
		if profile:
			return profile
	wanted = name.casefold()
	key = r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\ProfileList"
	try:
		with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as profiles:
			for index in range(winreg.QueryInfoKey(profiles)[0]):
				with winreg.OpenKey(
					profiles, winreg.EnumKey(profiles, index)
				) as entry:
					try:
						path = winreg.QueryValueEx(entry, "ProfileImagePath")[
							0
						]
					except OSError:
						continue
				path = os.path.expandvars(path)
				folder = os.path.basename(path.rstrip("\\/")).casefold()
				if folder == wanted or folder.startswith(wanted + "."):
					return path
	except OSError:
		pass
	return None


def lookup_user(name):
	"""Platform-specific account lookup; return (uid, home) or None.

	uid is None where the platform has no such number (Windows).
	"""
	if os.name == "posix":
		try:
			import pwd

			# NSS-aware (not necessarily /etc/passwd only)
			entry = pwd.getpwnam(name)
			return entry.pw_uid, entry.pw_dir
		except (KeyError, ValueError):
			return None
	if os.name == "nt":
		if name.startswith(("/", "-")):
			return None  # would be taken for an option by `net user`
		try:
			result = subprocess.run(
				["net", "user", name],
				capture_output=True,
				text=True,
				check=False,
			)
		except OSError:
			return None
		if result.returncode != 0:
			return None
		return None, windows_profile(name) or ""
	return None


def check_user(name):
	account = lookup_user(name)
	if account is None:
		return f"no resolvable system account named {name!r}"
	uid, home = account
	if uid == 0:
		return "must not be root"
	if not home or not os.path.isdir(home):
		return (
			f"home directory {home or '(not found)'} does not exist; "
			"has the account logged in once?"
		)
	return None


def validate_value(d, value):
	kind = d["type"]
	if kind == "boolean":
		return None if isinstance(value, bool) else "must be true or false"
	if kind == "choice":
		return (
			None
			if value in choice_values(d)
			else f"must be one of: {', '.join(choice_values(d))}"
		)
	if kind in ("multi_choice", "string_list"):
		if not isinstance(value, list) or not all(
			isinstance(v, str) and bool(v) for v in value
		):
			return "must be a list of non-empty strings (an empty list is allowed)"
		if len(set(value)) != len(value):
			return "contains duplicates"
		if kind == "string_list":
			if len(value) > d["max_items"]:
				return f"must contain at most {d['max_items']} items"
			if any(len(item) > 1024 for item in value):
				return "each item must be at most 1024 characters"
		if kind == "multi_choice":
			unknown = [v for v in value if v not in choice_values(d)]
			return (
				f"unknown choices: {', '.join(unknown)}" if unknown else None
			)
		return None
	if not isinstance(value, str) or not value:
		return "must be a non-empty string"
	if kind == "user":
		return check_user(value)
	if len(value) > d["max_length"]:
		return f"must be at most {d['max_length']} characters"
	if "pattern" in d and not re.fullmatch(d["pattern"], value):
		return f"must match {d['pattern']}"
	return None


def validate_answers(groups, answers):
	problems, known = [], set()
	for _title, grains in groups:
		for d in grains:
			name = d["name"]
			known.add(name)
			if "when" in d and not evaluate(d["when"], answers):
				if name in answers:
					problems.append(
						f"{name}: present although its condition is false"
					)
				continue
			if name not in answers:
				if d.get("required"):
					problems.append(f"{name}: required but missing")
				continue
			problem = validate_value(d, answers[name])
			if problem:
				problems.append(f"{name}: {problem}")
	problems.extend(
		f"{name}: unknown grain" for name in answers if name not in known
	)
	return problems


class Terminal:
	"""Read prompts from the controlling terminal, leaving stdin/stdout for JSON."""

	def __init__(self):
		try:
			if os.name == "nt":
				self._in = open(
					"CONIN$", "r", encoding="utf-8", errors="replace"
				)
				self._out = open("CONOUT$", "w", encoding="utf-8")
			else:
				self._in = open(
					"/dev/tty", "r", encoding="utf-8", errors="replace"
				)
				self._out = open("/dev/tty", "w", encoding="utf-8")
		except OSError as exc:
			die(
				f"cannot open controlling terminal ({exc}); run from an interactive terminal"
			)

	def say(self, text=""):
		self._out.write(text + "\n")
		self._out.flush()

	def read(self, prompt):
		self._out.write(prompt)
		self._out.flush()
		line = self._in.readline()
		if not line:
			raise EOFError
		return line.strip()


def default_for(d):
	default = d.get("default")
	return list(default) if isinstance(default, list) else default


def _pick(token, choices):
	if not token.isdecimal() or not 1 <= int(token) <= len(choices):
		raise ValueError(f"{token!r} is not a number from 1 to {len(choices)}")
	return choices[int(token) - 1]


def parse_boolean(line, _d):
	answer = line.lower()
	if answer in ("y", "yes"):
		return True
	if answer in ("n", "no"):
		return False
	raise ValueError("please answer y or n")


def parse_choice(line, d):
	return _pick(line, d["choices"])["value"]


def parse_multi_choice(line, d):
	tokens = line.replace(",", " ").split()
	picked = [_pick(token, d["choices"]) for token in tokens]
	if len({item["value"] for item in picked}) != len(picked):
		raise ValueError("duplicate selections are not allowed")
	selected = {item["value"] for item in picked}
	return [
		item["value"] for item in d["choices"] if item["value"] in selected
	]


def parse_text(line, _d):
	return line


def parse_string_list(line, _d):
	"""Parse comma-separated arbitrary strings, trimming surrounding spaces."""
	items = [item.strip() for item in line.split(",")]
	if any(not item for item in items):
		raise ValueError(
			"empty list items are not allowed; separate values with commas"
		)
	if len(set(items)) != len(items):
		raise ValueError("duplicate items are not allowed")
	return items


PARSERS = {
	"boolean": parse_boolean,
	"choice": parse_choice,
	"multi_choice": parse_multi_choice,
	"string_list": parse_string_list,
	"string": parse_text,
	"user": parse_text,
}


def parse_answer(line, d):
	"""None omits a grain; [] explicitly supplies an empty list."""
	if line == "":
		value = default_for(d)
	elif line.lower() == "none":
		value = None
	elif d["type"] in ("multi_choice", "string_list") and line == "[]":
		value = []
	else:
		value = PARSERS[d["type"]](line, d)
	if value is None and d.get("required"):
		raise ValueError("an answer is required")
	return value


def prompt_hint(d):
	"""Describe the accepted input and the meaning of special answers."""
	default = default_for(d)
	parts = {
		"boolean": ["y/n"],
		"choice": ["one choice number"],
		"multi_choice": ["choice numbers separated by commas or spaces", "[] = none"],
		"string": ["text"],
		"user": ["text"],
		"string_list": ["comma-separated values", "[] = empty list"],
	}[d["type"]]
	if default is not None:
		if isinstance(default, list):
			shown = ", ".join(default) if default else "[]"
		elif isinstance(default, bool):
			shown = "yes" if default else "no"
		else:
			shown = str(default)
		parts.append(f"Enter = default ({shown})")
	elif d.get("required"):
		parts.append("Enter = invalid (required)")
	else:
		parts.append("Enter = omit")
	if not d.get("required"):
		parts.append("none = omit")
	return f"  [{'; '.join(parts)}] > "


def preview_choices(term, d, previewer, answers):
	"""Return package additions for each option, without blocking the wizard."""
	if previewer is None:
		return None
	if d["type"] == "boolean":
		values = [True, False]
		exclusive = True
	elif d["type"] in ("choice", "multi_choice"):
		values = choice_values(d)
		exclusive = d["type"] == "choice"
	else:
		return None
	if not values:
		return None
	try:
		return previewer.preview(d["name"], values, exclusive, answers)
	except Exception as exc:
		term.say(f"  Package preview unavailable: {exc}")
		return None


def ask_one(term, d, previewer=None, answers=None, previews=None):
	term.say()
	term.say(d["prompt"])
	if "description" in d:
		term.say("  " + d["description"])
	# Package previews used to invoke Salt for every answer. Keep the helper
	# above for possible future use, but do not run it during the wizard.
	# if previews is None:
	#	previews = preview_choices(term, d, previewer, answers or {})
	if d["type"] == "boolean":
		options = [(True, "Yes (y)"), (False, "No (n)")]
	else:
		options = [
			(
				item["value"] if isinstance(item, dict) else item,
				choice_label(item),
			)
			for item in d.get("choices", [])
		]
	if previews == {}:
		previews = None
	for number, (value, label) in enumerate(options, 1):
		prefix = f"  {number}) " if d["type"] != "boolean" else "  "
		term.say(f"{prefix}{label}")
		if previews is not None and value in previews:
			packages = previews[value]
			if isinstance(packages, PreviewError):
				term.say(f"       Packages: preview unavailable ({packages})")
			elif packages:
				term.say(f"       Packages: {', '.join(packages)}")
			else:
				term.say("       Packages: no additional packages")

	prompt = prompt_hint(d)
	while True:
		try:
			value = parse_answer(term.read(prompt), d)
			if value is not None:
				problem = validate_value(d, value)
				if problem:
					raise ValueError(problem)
			return value
		except ValueError as exc:
			term.say(f"  ! {exc}")


def _multi(name, prompt, values, default, labels=None):
	return {
		"name": name,
		"type": "multi_choice",
		"prompt": prompt,
		"choices": [
			{"label": (labels or {}).get(v, v), "value": v} for v in values
		],
		"default": [v for v in default if v in values],
	}


def _grain(path, value):
	"""The grains that choose `value` in the category at `path`."""
	names = path.split("/")
	for name in reversed(names[1:]):
		value = [{name: value}]
	return {names[0]: value}


def _previews(previewer, grains):
	"""{option: packages it installs beyond what every machine gets}."""
	base = previewer._packages({})
	found = {}
	for option, chosen in grains.items():
		packages = previewer._packages(chosen)
		if isinstance(base, PreviewError) or isinstance(packages, PreviewError):
			found[option] = packages if isinstance(packages, PreviewError) else base
		else:
			found[option] = sorted(packages - base)
	return found


def describe_defaults(tree, path, os_family):
	"""What the defaults of a category come to, such as "browser (firefox)"."""
	parts = []
	for name in tree.default(path, os_family):
		if not tree.available(path, name, os_family):
			continue
		if name in tree.subs[path]:
			inner = describe_defaults(tree, f"{path}/{name}", os_family)
			if inner:
				parts.append(f"{name} ({inner})")
		else:
			parts.append(name)
	return ", ".join(parts)


def is_default(chosen, default):
	"""Whether a list of grains says no more than `{}`, the defaults."""
	names = []
	for item in chosen:
		if isinstance(item, str):
			names.append(item)
			continue
		[(name, value)] = item.items()
		if value != {}:
			return False
		names.append(name)
	return sorted(names) == sorted(default)


def ask_category(term, tree, path, previewer):
	"""Return a category's grain: {} for its defaults, else the list of what
	is chosen, or None when nothing is chosen."""
	os_family = OS_FAMILY[PLATFORM]
	node = tree.nodes[path]
	values = [
		n for n in tree.members(path) if tree.available(path, n, os_family)
	]
	default = [n for n in tree.default(path, os_family) if n in values]
	title = path.replace("/", " > ").replace("_", " ")
	if default:
		use = {
			"name": path,
			"type": "boolean",
			"prompt": f"{title}: use the defaults?",
			"description": describe_defaults(tree, path, os_family),
			"default": True,
		}
		if ask_one(term, use):
			return {}
	labels = {n: f"{n} (category)" for n in tree.subs[path]}
	question = _multi(
		path,
		node.get("prompt") or f"{title}: what do you want?",
		values,
		default,
		labels,
	)
	previews = None
	# _previews() remains available for development, but invoking it here
	# starts multiple salt-call processes and adds little value for leaf names.
	# if previewer:
	#	previews = _previews(previewer, {n: _grain(path, n) for n in values if n not in labels})
	picked = ask_one(term, question, previews=previews) or []
	result = []
	for name in picked:
		if name in tree.subs[path]:
			inner = ask_category(term, tree, f"{path}/{name}", previewer)
			if inner is not None:
				result.append({name: inner})
		else:
			result.append(name)
	if not result:
		return None
	return {} if is_default(result, default) else result


def ask_software(term, tree, previewer=None):
	"""Ask what to install; return the grains of the chosen categories."""
	os_family = OS_FAMILY[PLATFORM]
	tops = [
		t
		for t in tree.tops
		if any(tree.available(t, n, os_family) for n in tree.members(t))
	]
	term.say("\n=== Software ===")
	essential = [
		name for name in tree.default("essential", os_family)
		if tree.available("essential", name, os_family)
	]
	term.say("Always installed: " + (", ".join(essential) if essential else "(none)"))
	chosen = ask_one(
		term,
		_multi("categories", "Which categories of software do you want?", tops, []),
		previews={},
	)
	grains = {}
	for top in chosen or []:
		value = ask_category(term, tree, top, previewer)
		if value is not None:
			grains[top] = value
	return grains


def ask_questions(term, groups):
	answers = {}
	for title, grains in groups:
		heading_shown = False
		for d in grains:
			if "when" in d and not evaluate(d["when"], answers):
				continue
			if not heading_shown:
				term.say(f"\n=== {title} ===")
				heading_shown = True
			value = ask_one(term, d, answers=answers)
			if value is not None:
				answers[d["name"]] = value
	return answers


def cmd_ask(_args):
	if check_grains():
		print("Grain consistency check passed.", file=sys.stderr)
	else:
		print(
			"Continuing with the questions; lint findings must be fixed "
			"before applying.",
			file=sys.stderr,
		)
	if os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() == 0:
		die("run 'ask' as a normal user; only the apply step needs root")
	try:
		groups = load_definitions(CONFIG_DIR)
		tree = Tree(SALT_ROOT)
	except (DefinitionError, RuntimeError, OSError) as exc:
		die(f"invalid definitions: {exc}")
	term = Terminal()
	term.say(
		"Configuration wizard. Ctrl-C aborts; nothing is installed by this step."
	)
	software = ask_software(term, tree)
	answers = ask_questions(term, groups)
	problems = validate_answers(groups, answers)
	if problems:
		die("answers failed final validation:\n  " + "\n  ".join(problems))
	try:
		document = {"grains": {**nest_grains(answers), **software}}
		validate_grains_document(document)
	except ValueError as exc:
		die(f"generated invalid grains document: {exc}")
	sys.stdout.write(json.dumps(document, indent=2, ensure_ascii=True) + "\n")
	sys.stdout.flush()
	if sys.stdout.isatty():
		term.say(
			"\nTo install: ./configure.py ask > grains.json; sudo ./apply.py < grains.json"
		)


def main():
	parser = argparse.ArgumentParser(
		description=__doc__,
		formatter_class=argparse.RawDescriptionHelpFormatter,
	)
	commands = parser.add_subparsers(dest="command", required=True)
	commands.add_parser(
		"ask", help="ask questions and print the grains document"
	)
	args = parser.parse_args()
	try:
		cmd_ask(args)
	except (EOFError, KeyboardInterrupt):
		print(file=sys.stderr)
		die("aborted")


if __name__ == "__main__":
	main()
