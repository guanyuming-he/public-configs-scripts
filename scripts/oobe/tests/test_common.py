"""Validation tests for the privileged grains-file boundary."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from common import validate_grains_document  # noqa: E402


def test_package_overrides_accept_package_map_shapes():
	document = {"grains": {"packages": {"override": {
		"Debian": {
			"my_tool": "my-tool",
			"optional": None,
			"multi": ["one", {"name": "two", "version": "1", "opts": {"refresh": True}}],
		},
		"Windows": {"my_tool": {"name": "my-tool", "version": "2"}},
	}}}}
	validate_grains_document(document)


def test_git_config_accepts_camel_case_setting_names():
	document = {"grains": {"devel": {"git": {"config": {
		"init": {"defaultBranch": "main"},
		"core": {"autocrlf": False},
	}}}}}
	validate_grains_document(document)


def test_invalid_package_override_is_rejected():
	document = {"grains": {"packages": {"override": {
		"Debian": {"bad_name": {"version": "1"}},
	}}}}
	try:
		validate_grains_document(document)
	except ValueError as exc:
		assert "invalid package specification" in str(exc)
	else:
		raise AssertionError("invalid package override was accepted")


def test_package_overrides_reject_nested_package_lists():
	document = {"grains": {"packages": {"override": {
		"Debian": {"tool": [["nested"]]},
	}}}}
	try:
		validate_grains_document(document)
	except ValueError as exc:
		assert "invalid package specification" in str(exc)
	else:
		raise AssertionError("nested package list was accepted")
