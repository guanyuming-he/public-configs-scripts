"""Run from the directory that contains the `configurator` package:
python -m pytest configurator/tests
"""

import json
from pathlib import Path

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
	assert "window.fullscreen" not in windows.AHK_ACTIONS
	assert "window.tile_top" not in windows.AHK_ACTIONS
	assert "window.tile_bottom" not in windows.AHK_ACTIONS
	assert "window.keep_above" in windows.AHK_ACTIONS


def test_failed_setting_step_warns_and_continues(tmp_path):
	class StepBackend(FakeBackend):
		def plan(self, shortcuts, settings):
			plan = Plan()
			plan.steps.extend(
				[
					(
						"unavailable setting",
						lambda: (_ for _ in ()).throw(
							RuntimeError("not supported here")
						),
					),
					("another setting", lambda: None),
				]
			)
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


def test_new_shared_settings_are_validated_and_planned():
	config = from_documents(
		[
			(
				"c",
				doc(
					settings={
						"mouse.double_click_interval_ms": 450,
						"appearance.font_antialiasing": True,
						"appearance.color_scheme": "light",
					}
				),
			)
		]
	)
	assert config.settings["mouse.double_click_interval_ms"] == 450
	kde_plan = kde.KdeBackend().plan([], config.settings)
	assert kde_plan.slots["kdeglobals:[KDE] DoubleClickInterval"] == "450"
	assert kde_plan.slots["kdeglobals:[General] XftAntialias"] == "1"
	assert kde_plan.slots["kdeglobals:[General] ColorScheme"] == "BreezeLight"
	xfce_plan = xfce4.Xfce4Backend().plan([], config.settings)
	assert xfce_plan.slots["xfconf:xsettings:/Net/DoubleClickTime"] == "450"
	assert xfce_plan.slots["xfconf:xsettings:/Xft/Antialias"] == "1"
	windows_plan = windows.WindowsBackend._plan_settings
	plan = Plan()
	windows_plan(plan, config.settings)
	assert [label for label, _ in plan.steps] == [
		"set double-click interval to 450 ms",
		"set font smoothing to True",
	]


def test_xfce_read_only_treats_missing_property_as_absent(monkeypatch):
	def missing(*args):
		raise RuntimeError(
			'Property "/x" does not exist on channel "xsettings"'
		)

	monkeypatch.setattr(xfce4, "run", missing)
	assert xfce4.Xfce4Backend().read("xfconf:xsettings:/x") is None


def test_xfce_read_does_not_hide_connection_failures(monkeypatch):
	def broken(*args):
		raise RuntimeError("xfconf-query not found in PATH")

	monkeypatch.setattr(xfce4, "run", broken)
	with pytest.raises(RuntimeError, match="not found"):
		xfce4.Xfce4Backend().read("xfconf:xsettings:/x")


def test_engine_relinquishes_slot_after_user_edit(tmp_path):
	ledger = tmp_path / "ledger.json"
	store = {}
	backend = FakeBackend(store)
	config = from_documents(
		[
			(
				"c",
				doc(
					shortcuts=[{"key": "SUPER+A", "action": "window.maximize"}]
				),
			)
		]
	)
	apply_configuration(config, backend, ledger_path=ledger)
	store["key:SUPER+A"] = "changed by user"
	smaller = from_documents([("c", doc())])
	report = apply_configuration(smaller, backend, ledger_path=ledger)
	assert store["key:SUPER+A"] == "changed by user"
	assert any("modified since" in warning for warning in report.warnings)
	assert json.loads(ledger.read_text()) == {}


def test_workspace_move_actions_have_backend_mappings():
	assert "window.restore" not in kde.NATIVE
	assert "window.restore" not in xfce4.WM_ACTIONS
	assert "window.move_next_workspace" in windows.AHK_ACTIONS
	assert "window.move_previous_workspace" in windows.AHK_ACTIONS


def test_xfce_conflict_scan_failure_warns_but_keeps_requested_shortcut(
	monkeypatch,
):
	monkeypatch.setattr(
		xfce4.Xfce4Backend, "_holders", staticmethod(lambda: None)
	)
	plan = xfce4.Xfce4Backend().plan(
		bindings(("SUPER+UP", "window.tile_top")), {}
	)
	assert (
		plan.slots["xfconf:xfce4-keyboard-shortcuts:/xfwm4/custom/<Super>Up"]
		== "tile_up_key"
	)
	assert "shortcut conflict scan" in plan.skipped


def test_extra_window_manager_actions_are_mapped_on_linux():
	for action in (
		"window.maximize_horizontal",
		"window.maximize_vertical",
		"window.raise",
		"window.lower",
		"window.shade",
		"window.stick",
	):
		assert action in kde.NATIVE
		assert action in xfce4.WM_ACTIONS
		if action not in ("window.lower", "window.maximize_vertical"):
			assert action not in windows.AHK_ACTIONS


def test_kde_xset_repeat_uses_independent_reversible_slots(monkeypatch):
	calls = []
	monkeypatch.setattr(kde, "_read_xset_repeat", lambda: (500, 30))
	monkeypatch.setattr(
		kde,
		"_write_xset_repeat",
		lambda delay, rate: calls.append((delay, rate)),
	)
	backend = kde.KdeBackend()
	plan = backend.plan([], {"input.key_repeat_delay_ms": 400})
	assert plan.slots["xset:repeat-delay"] == "400"
	assert "xset:repeat-rate" not in plan.slots
	assert backend.read("xset:repeat-delay") == "500"
	backend.write("xset:repeat-delay", "500")
	assert calls == [(500, 30)]


def test_kde_xset_repeat_warns_on_wayland_but_keeps_persistent_setting(
	monkeypatch,
):
	monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
	plan = kde.KdeBackend().plan([], {"input.key_repeat_delay_ms": 400})
	assert plan.slots["kcminputrc:[Keyboard] RepeatDelay"] == "400"
	assert "xset:repeat-delay" not in plan.slots
	assert "input.key_repeat.live" in plan.skipped


def test_generated_launcher_description_cannot_inject_desktop_entries():
	binding = Binding(
		parse_key("SUPER+A"),
		"application.launch",
		("my app", "--flag"),
		"Friendly\nExec=evil",
	)
	launcher = kde.KdeBackend._launcher(binding)
	assert "Name=Friendly Exec=evil\n" in launcher
	assert launcher.count("\nExec=") == 1
	assert 'Exec="my app" --flag\n' in launcher


def test_ahk_string_escapes_control_characters():
	assert windows._ahk_string('a"b\nc') == '"a`"b`nc"'


def test_windows_commit_continues_after_theme_broadcast_failure(monkeypatch):
	class FakeFunction:
		def __call__(self, *args):
			return 0

	class FakeUser32:
		SendMessageTimeoutW = FakeFunction()

	backend = object.__new__(windows.WindowsBackend)
	backend._theme_changed = True
	backend._script_changed = True
	backend._ahk = "AutoHotkey.exe"
	backend._script = Path("shortcuts.ahk")
	launched = []
	monkeypatch.setattr(windows, "_win32", lambda: FakeUser32())
	monkeypatch.setattr(
		windows.subprocess,
		"Popen",
		lambda *args, **kwargs: launched.append(args),
	)
	warnings = backend.commit()
	assert warnings == ["windows: WM_SETTINGCHANGE broadcast failed"]
	assert launched == [(["AutoHotkey.exe", "shortcuts.ahk"],)]


def test_windows_commit_does_not_start_ahk_elevated(monkeypatch):
	backend = object.__new__(windows.WindowsBackend)
	backend._theme_changed = False
	backend._script_changed = True
	backend._ahk = "AutoHotkey.exe"
	launched = []
	monkeypatch.setattr(windows, "_elevated", lambda: True)
	monkeypatch.setattr(windows.subprocess, "Popen", launched.append)
	assert "next login" in backend.commit()[0]
	assert not launched


def test_xfce_resolution_is_skipped_on_wayland(monkeypatch):
	monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
	plan = xfce4.Xfce4Backend().plan(
		[],
		{
			"display.resolution": {
				"width": 1920,
				"height": 1080,
				"device_name": "DP-1",
			}
		},
	)
	assert "display.resolution" in plan.skipped
	assert not plan.steps


def test_windows_key_repeat_delay_rounds_to_nearest_supported_step():
	plan = Plan()
	windows.WindowsBackend._plan_settings(
		plan, {"input.key_repeat_delay_ms": 375}
	)
	assert plan.steps[0][0] == "set key repeat delay (step 1)"


def test_kde_reads_kconfig_escapes(tmp_path, monkeypatch):
	monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
	(tmp_path / "kglobalshortcutsrc").write_text(
		"[kwin]\nWindow Raise=Meta+Up\\tCtrl+Alt+Up,none,Raise Window\n"
	)
	backend = kde.KdeBackend()
	slot = "kglobalshortcutsrc:[kwin] Window Raise"
	assert backend.read(slot) == "Meta+Up\tCtrl+Alt+Up,none,Raise Window"
	plan = backend.plan(bindings(("SUPER+UP", "window.tile_top")), {})
	assert plan.slots[slot] == "Ctrl+Alt+Up,none,Raise Window"


def test_windows_grave_hotkey_is_escaped():
	assert windows._hotkey(parse_key("SUPER+GRAVE")) == "#``"


def test_kde_color_scheme_is_applied_by_plasma_tool(monkeypatch):
	calls = []
	monkeypatch.setattr(kde, "run", lambda *args: calls.append(args))
	backend = kde.KdeBackend()
	backend.write("kdeglobals:[General] ColorScheme", "BreezeDark")
	assert calls == [("plasma-apply-colorscheme", "BreezeDark")]


def test_list_shows_merged_overlay(capsys):
	from configurator.cli import main

	common = Path(__file__).parents[1] / "config" / "common.json"
	assert main(["list", str(common), "--backend", "kde"]) == 0
	out = capsys.readouterr().out
	assert "SUPER+E" in out and "settings:" in out


def test_kde_can_disable_shake_cursor(tmp_path, monkeypatch):
	monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
	plan = kde.KdeBackend().plan([], {"kde.cursor_shake_enlargement": False})
	assert plan.slots["kwinrc:[Plugins] shakecursorEnabled"] == "false"


def test_windows_pointer_acceleration_uses_string_registry_values():
	plan = Plan()
	windows.WindowsBackend._plan_settings(
		plan, {"mouse.acceleration_enabled": False}
	)
	prefix = "reg:HKCU\\Control Panel\\Mouse\\"
	assert plan.slots[prefix + "MouseSpeed"] == "0"
	assert plan.slots[prefix + "MouseThreshold1"] == "0"
	assert plan.slots[prefix + "MouseThreshold2"] == "0"
	assert all(isinstance(value, str) for value in plan.slots.values())


def test_input_and_automount_settings_are_planned(monkeypatch):
	config = from_documents(
		[
			(
				"c",
				doc(
					settings={
						"mouse.acceleration_enabled": False,
						"touchpad.natural_scrolling": False,
						"display.scale_percent": 100,
						"automount.removable_media": False,
					}
				),
			)
		]
	)
	monkeypatch.setattr(kde, "plan_xinput", lambda plan, settings: None)
	monkeypatch.setattr(xfce4, "_plan_pointers", lambda plan, settings: None)
	kp = kde.KdeBackend().plan([], config.settings)
	xp = xfce4.Xfce4Backend().plan([], config.settings)
	assert "kded_device_automounterrc:[General] AutomountEnabled" in kp.slots
	assert "xfconf:thunar-volman:/automount-drives/enabled" in xp.slots
	assert "xfconf:xsettings:/Gdk/WindowScalingFactor" in xp.slots
	assert "mouse.acceleration_enabled" in kde.KdeBackend.capabilities
	assert "touchpad.natural_scrolling" in xfce4.Xfce4Backend.capabilities


def test_windows_mouse_acceleration_registry_plan():
	from configurator.backend import Plan

	p = Plan()
	windows.WindowsBackend._plan_settings(
		p, {"mouse.acceleration_enabled": False}
	)
	assert p.slots[r"reg:HKCU\Control Panel\Mouse\MouseSpeed"] == "0"
	assert p.slots[r"reg:HKCU\Control Panel\Mouse\MouseThreshold1"] == "0"
	assert p.slots[r"reg:HKCU\Control Panel\Mouse\MouseThreshold2"] == "0"


def test_xinput_plans_flat_mouse_and_normal_touchpad(monkeypatch):
	from configurator.backends import _common

	calls = []
	monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
	responses = {
		("xinput", "list", "--short"): (
			"⎜ Logitech USB Mouse id=10 [slave pointer (2)]\n"
			"⎜ Synaptics TouchPad id=11 [slave pointer (2)]"
		),
		(
			"xinput",
			"list-props",
			"10",
		): "libinput Accel Profile Enabled (1): 1, 0, 0",
		(
			"xinput",
			"list-props",
			"11",
		): "libinput Natural Scrolling Enabled (2): 1",
	}

	def fake_run(*argv):
		if argv[0:2] == ("xinput", "set-prop"):
			calls.append(argv)
			return ""
		return responses[argv]

	monkeypatch.setattr(_common, "run", fake_run)
	p = Plan()
	_common.plan_xinput(
		p,
		{
			"mouse.acceleration_enabled": False,
			"touchpad.natural_scrolling": False,
		},
	)
	assert len(p.steps) == 2
	for _description, operation in p.steps:
		operation()
	assert any(call[-3:] == ("0", "1", "0") for call in calls)
	assert any(
		call[-2] == "libinput Natural Scrolling Enabled" and call[-1] == "0"
		for call in calls
	)


def test_named_hotkeys_merge_by_semantic_identifier():
	common = doc(
		applications={"terminal": {"launch": {"kde": ["konsole"]}}},
		hotkeys={
			"terminal": launch(
				"SUPER+T", "application.launch", application="terminal"
			),
			"lock_screen": {"key": "SUPER+L", "action": "system.lock"},
		},
	)
	overlay = doc(
		hotkeys={
			"terminal": launch(
				"CTRL+ALT+T", "application.launch", application="terminal"
			),
			"lock_screen": None,
		}
	)
	config = from_documents([("common", common), ("kde", overlay)])
	assert [(str(s.key), s.action) for s in config.shortcuts] == [
		("CTRL+ALT+T", "application.launch")
	]


def test_named_hotkeys_reject_duplicate_physical_keys():
	with pytest.raises(ConfigurationError, match="duplicate physical hotkey"):
		from_documents(
			[
				(
					"common",
					doc(
						hotkeys={
							"one": {
								"key": "SUPER+A",
								"action": "window.close",
							},
							"two": {
								"key": "SUPER+A",
								"action": "window.minimize",
							},
						}
					),
				)
			]
		)


def test_new_setting_validation_and_backend_plans(monkeypatch):
	config = from_documents(
		[
			(
				"common",
				doc(
					settings={
						"display.orientation": "portrait",
						"display.brightness_percent": 65,
						"touchpad.tap_to_click": True,
						"file_manager.show_hidden": False,
						"file_manager.confirm_delete": True,
						"file_manager.single_click": False,
						"window_manager.focus_policy": "click",
						"workspaces.count": 4,
						"notifications.do_not_disturb": False,
					}
				),
			)
		]
	)
	assert config.settings["display.orientation"] == "portrait"
	monkeypatch.setattr(
		xfce4, "plan_x11_display_controls", lambda plan, settings: None
	)
	plan = xfce4.Xfce4Backend().plan([], config.settings)
	assert plan.slots["xfconf:thunar:/last-show-hidden"] == "false"
	assert plan.slots["xfconf:thunar:/misc-single-click"] == "false"
	assert plan.slots["xfconf:xfwm4:/general/click_to_focus"] == "true"
	assert plan.slots["xfconf:xfwm4:/general/workspace_count"] == "4"
	assert plan.slots["xfconf:xfce4-notifyd:/do-not-disturb"] == "false"


def test_kde_plans_new_persistent_settings(tmp_path, monkeypatch):
	monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
	monkeypatch.setattr(kde, "plan_xinput", lambda plan, settings: None)
	monkeypatch.setattr(
		kde, "plan_x11_display_controls", lambda plan, settings: None
	)
	backend = kde.KdeBackend()
	plan = backend.plan(
		[],
		{
			"notifications.do_not_disturb": True,
			"file_manager.show_hidden": True,
			"file_manager.confirm_delete": True,
			"file_manager.single_click": False,
			"window_manager.focus_policy": "focus_follows_mouse",
			"workspaces.count": 6,
		},
	)
	assert (
		plan.slots["plasmanotifyrc:[DoNotDisturb] Until"] == "2099,1,1,0,0,0"
	)
	assert plan.slots["kiorc:[Confirmations] ConfirmDelete"] == "true"
	assert plan.slots["kwinrc:[Windows] FocusPolicy"] == "FocusFollowsMouse"
	assert plan.slots["kwinrc:[Desktops] Number"] == "6"


def test_kde_numlock_uses_plasma_enum(tmp_path, monkeypatch):
	monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
	plan = kde.KdeBackend().plan([], {"input.numlock_on_login": True})
	assert plan.slots["kcminputrc:[Keyboard] NumLock"] == "0"


def test_later_legacy_shortcut_overrides_named_hotkey():
	common = doc(hotkeys={"a": {"key": "SUPER+A", "action": "window.close"}})
	overlay = doc(shortcuts=[{"key": "super+a", "action": "window.minimize"}])
	config = from_documents([("c", common), ("o", overlay)])
	assert [s.action for s in config.shortcuts] == ["window.minimize"]


def test_engine_retains_slots_of_absent_devices(tmp_path):
	class Retaining(FakeBackend):
		def plan(self, shortcuts, settings):
			return Plan(retain={"/ReverseScrolling"})

	ledger = tmp_path / "ledger.json"
	slot = "xfconf:pointers:/Pad/ReverseScrolling"
	entry = {slot: {"original": None, "applied": "false"}}
	ledger.write_text(json.dumps(entry))
	store = {slot: "false"}
	apply_configuration(
		from_documents([("c", doc())]), Retaining(store), ledger_path=ledger
	)
	assert store == {slot: "false"}


def test_kde_input_slots_are_keyed_by_device_identity(monkeypatch):
	from configurator.backends import _kde_live

	mouse = {
		"vendor": 1,
		"product": 2,
		"name": "A:B Mouse",
		"pointer": True,
		"supportsPointerAccelerationProfileFlat": True,
	}
	monkeypatch.setattr(_kde_live, "_devices", lambda: [("/x", mouse)])
	plan = Plan()
	settings = {"mouse.acceleration_enabled": False}
	_kde_live.plan_input(plan, settings, lambda *a: None)
	slot = "kwin-input:1/2/A:B Mouse:pointerAccelerationProfileFlat"
	assert plan.slots[slot] is True
	assert _kde_live._find(slot)[2] == "pointerAccelerationProfileFlat"


def test_kde_display_uses_json_modes_and_hdr_capability(monkeypatch):
	from configurator.backends import _kde_live

	output = {
		"name": "DP-1",
		"connected": True,
		"priority": 1,
		"scale": 1.25,
		"currentModeId": "1",
		"modes": [
			{
				"id": str(i),
				"size": {"width": 2560, "height": 1440},
				"refreshRate": rate,
			}
			for i, rate in ((1, 60), (2, 144))
		],
	}
	monkeypatch.setattr(
		_kde_live, "run", lambda *a: json.dumps({"outputs": [output]})
	)
	plan = Plan()
	_kde_live.plan_display(
		plan,
		{
			"display.resolution": {"width": 2560, "height": 1440},
			"display.scale_percent": 100,
			"display.hdr": True,
		},
	)
	assert [label for label, _ in plan.steps] == [
		"output.DP-1.mode.2",
		"output.DP-1.scale.1",
	]
	assert "display.hdr" in plan.skipped


def test_windows_scale_steps_are_relative_to_recommended():
	from configurator.backends._win_extra import relative_scale

	assert relative_scale(-2, 3, 100) == -2  # recommended is 150%
	assert relative_scale(-2, 3, 150) == 0
	assert relative_scale(0, 2, 200) is None


def test_taskbar_pins_resolve_per_backend(tmp_path):
	class Pinning(FakeBackend):
		capabilities = frozenset({"taskbar.pinned"})

		def plan(self, shortcuts, settings):
			return Plan(slots={"pins": settings["taskbar.pinned"]})

	apps = {"a": {"pin": {"kde": ["a.desktop"]}}, "b": {}}
	config = from_documents(
		[
			(
				"c",
				doc(
					applications=apps,
					settings={"taskbar.pinned": ["a", "b"]},
				),
			)
		]
	)
	store = {}
	report = apply_configuration(
		config, Pinning(store), ledger_path=tmp_path / "l.json"
	)
	assert store["pins"] == [["a.desktop"]]
	assert "taskbar.pinned:b" in report.skipped
