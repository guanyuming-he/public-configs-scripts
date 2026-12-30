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
	``devel.languages``. Arbitrary scalar/list leaves remain deliberately
	restricted; dictionaries are recursively checked rather than accepted as
	opaque values.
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
