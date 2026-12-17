"""Run from the directory that contains the `configurator` package:
python -m pytest configurator/tests
"""

import pytest
from configurator import ConfigurationError, from_documents
from configurator.backend import Binding, Plan
from configurator.backends import kde, windows, xfce4
from configurator.engine import apply_configuration
from configurator.keys import NAMED_KEYS, parse_key


def doc(**parts):
	return {"schema_version": 2, **parts}


def launch(key, action, **parameters):
	return {"key": key, "action": action, "parameters": parameters}


# -- loader --


def test_overlay_overrides_and_removes():
	common = doc(
		shortcuts=[
			{"key": "SUPER+D", "action": "desktop.show"},
			{"key": "SUPER+TAB", "action": "overview.toggle"},
		],
		settings={"sound.output_muted": False, "input.key_repeat_rate_hz": 20},
	)
	overlay = doc(
		shortcuts=[
			{"key": "super+d", "action": "window.minimize"},  # same key
			{"key": "SUPER+TAB", "action": None},
		],
		settings={"input.key_repeat_rate_hz": None},
	)
	config = from_documents([("common", common), ("overlay", overlay)])
	assert {str(s.key): s.action for s in config.shortcuts} == {
		"SUPER+D": "window.minimize"
	}
	assert config.settings == {"sound.output_muted": False}


def test_errors_are_collected():
	bad = doc(
		applications={"a": {"launch": {"kde": ["x"], "kdee": ["y"]}}},
		shortcuts=[
			{"key": "SUPER+PAGEUP", "action": "window.maximize"},
			{"key": "SUPER+A", "action": "window.nope"},
			launch("SUPER+B", "application.launch", application="missing"),
			{"key": "SUPER+C", "action": "window.close"},
			{"key": "super+c", "action": "window.close"},
		],
		settings={"input.key_repeat_rate_hz": 999, "nope.nope": 1},
	)
	with pytest.raises(ConfigurationError) as info:
		from_documents([("bad", bad)])
	text = str(info.value)
	for needle in (
		"unknown backend 'kdee'",
		"PAGEUP",
		"unknown action 'window.nope'",
		"unknown application 'missing'",
		"duplicate shortcut key SUPER+C",
		"input.key_repeat_rate_hz",
		"unknown setting",
	):
		assert needle in text


# -- engine --


class FakeBackend:
	name = "kde"
	capabilities = frozenset({"window.maximize", "application.launch"})

	def __init__(self, store):
		self.store = store

	def plan(self, shortcuts, settings):
		plan = Plan()
		for b in shortcuts:
			plan.slots[f"key:{b.key}"] = b.action + "|".join(b.argv)
		return plan

	def read(self, slot):
		return self.store.get(slot)

	def write(self, slot, value):
		if value is None:
			self.store.pop(slot, None)
		else:
			self.store[slot] = value

	def commit(self):
		return []


def test_engine_applies_restores_and_skips(tmp_path):
	ledger = tmp_path / "ledger.json"
	store = {"key:SUPER+PAGE_UP": "foreign"}
	shortcuts = [
		{"key": "SUPER+PAGE_UP", "action": "window.maximize"},
		{"key": "SUPER+PAGE_DOWN", "action": "window.minimize"},  # unsupported
		launch("SUPER+1", "application.launch", application="app"),
		launch("SUPER+2", "application.launch", application="other"),
	]
	apps = {
		"app": {"launch": {"kde": ["run", "it"]}},
		"other": {"launch": {"xfce4": ["x"]}},  # nothing for kde
	}
	config = from_documents(
		[("c", doc(applications=apps, shortcuts=shortcuts))]
	)

	report = apply_configuration(
		config, FakeBackend(store), ledger_path=ledger
	)
	assert not report.errors
	assert store == {
		"key:SUPER+PAGE_UP": "window.maximize",  # the config wins
		"key:SUPER+1": "application.launchrun|it",
	}
	assert sorted(report.skipped) == ["SUPER+2", "SUPER+PAGE_DOWN"]

	# Second run changes nothing.
	again = apply_configuration(config, FakeBackend(store), ledger_path=ledger)
	assert not again.applied

	# Dropping shortcuts restores the original / removes what we added...
	smaller = from_documents([("c", doc(shortcuts=[]))])
	apply_configuration(smaller, FakeBackend(store), ledger_path=ledger)
	assert store == {"key:SUPER+PAGE_UP": "foreign"}

	# ...but a value changed behind our back is left alone.
	apply_configuration(config, FakeBackend(store), ledger_path=ledger)
	store["key:SUPER+1"] = "edited by user"
	report = apply_configuration(
		smaller, FakeBackend(store), ledger_path=ledger
	)
	assert store["key:SUPER+1"] == "edited by user"
	assert any("modified since" in w for w in report.warnings)


# -- backends: planning only, no external tools -------------------------------


def bindings(*pairs):
	return [Binding(parse_key(k), a) for k, a in pairs]


def test_kde_plan_joins_keys_and_displaces_foreign_holders(
	tmp_path, monkeypatch
):
	monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
	(tmp_path / "kglobalshortcutsrc").write_text(
		"[kwin]\n"
		"Window Maximize=Meta+PgUp,Meta+PgUp,Maximize Window\n"
		"Walk Through Activities=Meta+Tab,none,x\n"
		"Window Quick Tile Top=Meta+Up\tCtrl+Alt+Up,Meta+Up,Quick Tile Top\n"
	)
	backend = kde.KdeBackend()
	plan = backend.plan(
		bindings(
			("SUPER+PAGE_UP", "window.maximize"),
			("CTRL+ALT+M", "window.maximize"),  # second key, same action
			("SUPER+TAB", "overview.toggle"),
			("CTRL+ALT+UP", "window.tile_left"),  # held by a tab-list entry
			("SUPER+KP_ADD", "window.close"),  # unmappable
		),
		{},
	)
	slots = plan.slots
	assert slots["kglobalshortcutsrc:[kwin] Window Maximize"] == (
		"Meta+PgUp\tCtrl+Alt+M,Meta+PgUp,Maximize Window"
	)
	assert slots["kglobalshortcutsrc:[kwin] Walk Through Activities"] == (
		"none,none,x"
	)
	assert slots["kglobalshortcutsrc:[kwin] Window Quick Tile Top"] == (
		"Meta+Up,Meta+Up,Quick Tile Top"
	)
	assert "SUPER+KP_ADD" in plan.skipped
	assert (
		backend.read("kglobalshortcutsrc:[kwin] Walk Through Activities")
		== "Meta+Tab,none,x"
	)


def test_xfce_plan_overrides_other_provider_and_spelling(monkeypatch):
	monkeypatch.setattr(
		xfce4.Xfce4Backend,
		"_holders",
		staticmethod(
			lambda: [
				"/xfwm4/default/<Super>Up",  # shadowed by our custom entry
				"/commands/default/<Super>Up",  # other provider: override
				"/commands/custom/<Alt><Primary>t",  # other spelling
				"/xfwm4/custom/override",
			]
		),
	)
	plan = xfce4.Xfce4Backend().plan(
		bindings(
			("SUPER+UP", "window.tile_top"), ("CTRL+ALT+T", "window.close")
		),
		{},
	)
	p = "xfconf:xfce4-keyboard-shortcuts:"
	assert plan.slots[p + "/xfwm4/custom/<Super>Up"] == "tile_up_key"
	assert plan.slots[p + "/commands/custom/<Super>Up"] == ""
	assert plan.slots[p + "/commands/custom/<Alt><Primary>t"] == ""
	assert len(plan.slots) == 4


def test_windows_hotkeys():
	hotkey = windows._hotkey
	assert hotkey(parse_key("SUPER+PAGE_UP")) == "#PgUp"
	assert hotkey(parse_key("CTRL+ALT+MENU")) == "^!AppsKey"
	for combo in ("SUPER+L", "SUPER+BRIGHTNESS_UP"):
		with pytest.raises(ValueError):
			hotkey(parse_key(combo))


# -- key tables --


@pytest.mark.parametrize(
	"translate",
	[
		kde.to_kde_keys,
		xfce4.to_xfce_key,
		lambda combo: windows._hotkey(combo),
	],
)
def test_every_key_translates_or_is_cleanly_unsupported(translate):
	for key in sorted(NAMED_KEYS):
		try:
			assert translate(parse_key(f"CTRL+{key}"))
		except ValueError:
			pass  # unsupported keys must raise ValueError, nothing else



def test_new_window_actions_are_mapped():
	assert kde.NATIVE["window.fullscreen"] == ("kwin", "Window Fullscreen")
	assert "appearance.color_scheme" in kde.SETTINGS
	assert "window.keep_above" in xfce4.WM_ACTIONS
	assert "window.fullscreen" in windows.AHK_ACTIONS
	assert "window.keep_above" in windows.AHK_ACTIONS


def test_failed_setting_step_warns_and_continues(tmp_path):
	class StepBackend(FakeBackend):
		def plan(self, shortcuts, settings):
			plan = Plan()
			plan.steps.extend([
				("unavailable setting", lambda: (_ for _ in ()).throw(
					RuntimeError("not supported here")
				)),
				("another setting", lambda: None),
			])
			return plan

	report = apply_configuration(
		from_documents([("c", doc())]),
		StepBackend({}),
		ledger_path=tmp_path / "ledger.json",
	)
	assert not report.errors
	assert "unavailable setting" in report.skipped
	assert any("not supported here" in warning for warning in report.warnings)
	assert "another setting" in report.applied
