"""Small, dependency-free helpers shared by the unprivileged and root CLIs."""

import json
import re

MAX_DOCUMENT_BYTES = 64 * 1024
_GRAIN_NAME = re.compile(r"[a-z][a-z0-9_]{0,63}\Z")


def _no_duplicate_keys(pairs):
	result = {}
	for key, value in pairs:
		if key in result:
			raise ValueError(f"duplicate JSON key {key!r}")
		result[key] = value
	return result


def _reject_constant(name):
	raise ValueError(f"invalid JSON constant {name}")


def loads_json(data):
	"""Decode strict JSON, rejecting duplicate keys and NaN/Infinity."""
	if isinstance(data, bytes):
		if len(data) > MAX_DOCUMENT_BYTES:
			raise ValueError(f"document exceeds {MAX_DOCUMENT_BYTES} bytes")
		data = data.decode("utf-8")
	elif len(data.encode("utf-8")) > MAX_DOCUMENT_BYTES:
		raise ValueError(f"document exceeds {MAX_DOCUMENT_BYTES} bytes")
	return json.loads(
		data,
		object_pairs_hook=_no_duplicate_keys,
		parse_constant=_reject_constant,
	)


def nest_grains(answers):
	"""Convert dotted definition names into Salt's nested grain dict."""
	grains = {}
	for path, value in answers.items():
		*parents, leaf = path.split(".")
		current = grains
		for part in parents:
			current = current.setdefault(part, {})
			if not isinstance(current, dict):
				raise ValueError(f"grain path {path!r} overlaps a scalar grain")
		if leaf in current:
			raise ValueError(f"grain path {path!r} overlaps another grain")
		current[leaf] = value
	return grains


def validate_grains_document(document):
	"""Validate the narrow data contract accepted by the privileged installer.

	Nested dictionaries are allowed for hierarchical grains such as
	``devel.languages``. Most scalar/list leaves remain deliberately
	restricted; ``packages.override`` and ``devel.git.config`` have dedicated
	validators because their keys are package names and Git setting names, not
	Salt grain identifiers.
	"""
	if not isinstance(document, dict) or set(document) != {"grains"}:
		raise ValueError(
			"top level must be an object containing only 'grains'"
		)
	grains = document["grains"]
	if not isinstance(grains, dict):
		raise ValueError("'grains' must be an object")
	if "oobe_preview" in grains:
		raise ValueError(
			"'oobe_preview' is reserved for the temporary preview configuration"
		)

	def validate_mapping(mapping, prefix=""):
		for name, value in mapping.items():
			if not isinstance(name, str) or not _GRAIN_NAME.fullmatch(name):
				raise ValueError(f"invalid grain name: {prefix + str(name)!r}")
			path = f"{prefix}{name}"
			if path == "packages.override":
				validate_package_overrides(value, path)
				continue
			if path == "devel.git.config":
				validate_git_config(value, path)
				continue
			if isinstance(value, dict):
				validate_mapping(value, path + ".")
			elif isinstance(value, bool):
				continue
			elif isinstance(value, str):
				if not value:
					raise ValueError(
						f"{path}: string values must not be empty"
					)
			elif isinstance(value, list):
				validate_list(value, path)
			else:
				raise ValueError(f"{path}: unsupported grain value type")

	def validate_package_overrides(value, path):
		"""Validate the package-map-shaped escape hatch without treating its
		OS/package names as Salt grain identifiers."""
		if not isinstance(value, dict):
			raise ValueError(f"{path}: must be an object keyed by OS family")
		logical_name = re.compile(r"[a-z0-9][a-z0-9_+.-]*\Z")
		for os_name, packages in value.items():
			if os_name not in ("Debian", "Windows") or not isinstance(packages, dict):
				raise ValueError(f"{path}.{os_name}: expected an object for Debian or Windows")
			for name, spec in packages.items():
				where = f"{path}.{os_name}.{name}"
				if not isinstance(name, str) or not logical_name.fullmatch(name):
					raise ValueError(f"{where}: invalid logical package name")
				validate_package_spec(spec, where)

	def validate_package_spec(spec, path):
		if spec is None:
			return
		if isinstance(spec, str) and spec:
			return
		if isinstance(spec, list) and spec:
			for index, item in enumerate(spec):
				if isinstance(item, str) and item:
					continue
				if isinstance(item, dict):
					validate_package_spec(item, f"{path}[{index}]")
					continue
				raise ValueError(f"{path}[{index}]: invalid package specification")
			return
		if isinstance(spec, dict):
			if (set(spec) - {"name", "version", "opts"} or
				not isinstance(spec.get("name"), str) or not spec["name"] or
				("version" in spec and not isinstance(spec["version"], str)) or
				("opts" in spec and not isinstance(spec["opts"], dict))):
				raise ValueError(f"{path}: invalid package specification")
			return
		raise ValueError(f"{path}: invalid package specification")

	def validate_git_config(value, path):
		if not isinstance(value, dict):
			raise ValueError(f"{path}: must be an object of Git sections")
		for section, settings in value.items():
			if not isinstance(section, str) or not section or not isinstance(settings, dict):
				raise ValueError(f"{path}.{section}: expected a section object")
			for key, item in settings.items():
				if not isinstance(key, str) or not key or not isinstance(item, (str, bool)):
					raise ValueError(f"{path}.{section}.{key}: expected a string or boolean")

	def validate_list(items, path):
		"""Strings, and {name: value} objects for subcategories."""
		seen = []
		for item in items:
			if isinstance(item, dict) and item:
				validate_mapping(item, path + ".")
				seen.extend(item)
			elif isinstance(item, str) and item:
				seen.append(item)
			else:
				raise ValueError(
					f"{path}: lists hold non-empty strings and objects only"
				)
		if len(set(seen)) != len(seen):
			raise ValueError(f"{path}: list contains duplicates")

	validate_mapping(grains)
	return grains
