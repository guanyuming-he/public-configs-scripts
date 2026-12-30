"""Tests for the category tree's formal data model."""

import json
import sys
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tree import Tree  # noqa: E402


def make_tree(tmp_path, nodes, package_map=None):
	root = tmp_path / "salt"
	(root / "tree").mkdir(parents=True)
	for path, node in nodes.items():
		folder = root / "tree" / path
		folder.mkdir(parents=True)
		(folder / "node.yaml").write_text(
			yaml.safe_dump(node, sort_keys=False), encoding="utf-8"
		)
	(root / "package_map.json").write_text(
			json.dumps(
				package_map
				or {"Debian": {"foo": "foo"}, "Windows": {"foo": None}}
			),
			encoding="utf-8",
		)
	return Tree(root)


def test_package_and_same_named_sls_are_one_member(tmp_path):
	tree = make_tree(tmp_path, {"utility": {"pkgs": ["foo"]}})
	(tree.root / "tree/utility/foo.sls").write_text("", encoding="utf-8")
	tree = Tree(tree.root)
	assert tree.members("utility") == ["foo"]
	assert tree.problems() == []


def test_category_and_package_can_be_mixed(tmp_path):
	tree = make_tree(
		tmp_path,
		{
			"utility": {"pkgs": ["foo"], "default": ["foo", "editor"]},
			"utility/editor": {"pkgs": ["foo"]},
		},
	)
	assert tree.problems() == []


def test_duplicate_package_is_rejected(tmp_path):
	tree = make_tree(tmp_path, {"utility": {"pkgs": ["foo", "foo"]}})
	assert any("duplicate package 'foo'" in p for p in tree.problems())


def test_unknown_package_is_rejected(tmp_path):
	tree = make_tree(tmp_path, {"utility": {"pkgs": ["missing"]}})
	assert any("'missing' is in no package map" in p for p in tree.problems())


def test_package_category_collision_is_rejected(tmp_path):
	tree = make_tree(
		tmp_path,
		{
			"utility": {"pkgs": ["editor"]},
			"utility/editor": {"pkgs": ["foo"]},
		},
	)
	assert any("'editor' is a package and a folder" in p for p in tree.problems())


def test_default_must_name_an_immediate_member(tmp_path):
	tree = make_tree(
		tmp_path,
		{
			"utility": {"default": ["foo"]},
			"utility/editor": {"pkgs": ["foo"]},
		},
	)
	assert any("default 'foo' is not in it" in p for p in tree.problems())


def test_os_specific_defaults_are_checked(tmp_path):
	tree = make_tree(
		tmp_path,
		{"utility": {"pkgs": ["foo"], "default": {"Other": ["foo"]}}},
	)
	assert any("unknown OS family 'Other'" in p for p in tree.problems())


def test_node_field_types_are_checked(tmp_path):
	tree = make_tree(
		tmp_path,
		{
			"utility": {
				"pkgs": "foo",
				"default": "foo",
				"prompt": 1,
				"skip_if_command": ["foo"],
			}
		},
	)
	problems = "\n".join(tree.problems())
	assert "'pkgs' must be a list" in problems
	assert "default values must be lists" in problems
	assert "'prompt' must be a non-empty string" in problems
	assert "'skip_if_command' must be an object" in problems


def test_skip_command_must_reference_a_package(tmp_path):
	tree = make_tree(
		tmp_path,
		{"utility": {"pkgs": ["foo"], "skip_if_command": {"bar": "bar"}}},
	)
	assert any(
		"skip_if_command names unknown package 'bar'" in p
		for p in tree.problems()
	)


def test_invalid_package_map_value_is_rejected(tmp_path):
	root = tmp_path / "salt"
	(root / "tree/utility").mkdir(parents=True)
	(root / "tree/utility/node.yaml").write_text("pkgs: []\n", encoding="utf-8")
	(root / "package_map.json").write_text(
		'{"Debian": {"foo": 42}, "Windows": {}}', encoding="utf-8"
	)
	try:
		Tree(root)
	except RuntimeError as exc:
		assert "invalid package specification" in str(exc)
	else:
		raise AssertionError("invalid package specification was accepted")


def test_duplicate_package_map_keys_are_rejected(tmp_path):
	root = tmp_path / "salt"
	(root / "tree/utility").mkdir(parents=True)
	(root / "tree/utility/node.yaml").write_text("pkgs: []\n", encoding="utf-8")
	(root / "package_map.json").write_text(
		'{"Debian": {}, "Debian": {}, "Windows": {}}', encoding="utf-8"
	)
	try:
		Tree(root)
	except RuntimeError as exc:
		assert "duplicate JSON key 'Debian'" in str(exc)
	else:
		raise AssertionError("duplicate JSON key was accepted")
