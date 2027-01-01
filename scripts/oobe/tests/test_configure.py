\
"""The wizard writes {} wherever the answers equal the defaults."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import configure  # noqa: E402
from test_tree import make_tree  # noqa: E402


class Script:
	"""A terminal that types the given answers."""

	def __init__(self, *answers):
		self.answers = list(answers)

	def say(self, text=""):
		pass

	def read(self, prompt):
		return self.answers.pop(0)


def ask(tmp_path, *answers):
	tree = make_tree(
		tmp_path,
		{
			"utility": {"pkgs": ["foo", "bar"], "default": ["foo", "editor"]},
			"utility/editor": {"pkgs": ["foo", "bar"], "default": ["foo"]},
		},
		{"Debian": {"foo": "foo", "bar": "bar"}, "Windows": {"foo": "foo", "bar": "bar"}},
	)
	term = Script(*answers)
	result = configure.ask_category(term, tree, "utility", None)
	assert term.answers == []
	return result


# Options are listed as 1) foo  2) bar  3) editor (category).


def test_accepting_the_defaults_asks_nothing_further(tmp_path):
	assert ask(tmp_path, "y") == {}


def test_picking_exactly_the_defaults_is_still_the_defaults(tmp_path):
	assert ask(tmp_path, "n", "1 3", "y") == {}


def test_a_changed_subcategory_is_listed(tmp_path):
	assert ask(tmp_path, "n", "1 3", "n", "2") == ["foo", {"editor": ["bar"]}]


def test_an_unchanged_subcategory_stays_short(tmp_path):
	assert ask(tmp_path, "n", "2 3", "y") == ["bar", {"editor": {}}]


def test_nothing_chosen(tmp_path):
	assert ask(tmp_path, "n", "[]") is None
