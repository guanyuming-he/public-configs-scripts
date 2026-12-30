# configurator

Describe your desktop once, apply it on KDE, XFCE or Windows.
Anything a desktop cannot do is skipped with a warning.

```
python -m configurator validate configurator/config/common.json
python -m configurator list configurator/config/common.json --backend kde
python -m configurator apply configurator/config/common.json --backend kde --dry-run
python -m configurator apply configurator/config/common.json --backend kde
```

(run from the directory that contains the `configurator` package)

Salt installs it as `~/.local/opt/desktop-configurator` and applies it to the
running session (KDE, XFCE). On Windows it applies when Salt is run by
main_user; shortcuts then start at the next login.

## Files

| File | Role |
|---|---|
| `common.json` | The unified configuration: applications, shortcuts, settings. |
| `<backend>.json` | Optional overlay, merged automatically when it sits next to the unified file (or pass `--overlay`). Same format; only platform-specific tricks belong here. |

Merge rules: overlay entries override unified ones by *shortcut key*,
*setting key* and *application id* (`launch` maps merge per backend).
`"action": null` / `"settings": {"x": null}` removes an entry.

## Format (schema_version 2)

```json
{
  "schema_version": 2,
  "applications": {"terminal": {"launch": {"kde": ["konsole"], "windows": ["wt.exe"]}}},
  "shortcuts": [
    {"key": "SUPER+1", "action": "application.launch", "parameters": {"application": "terminal"}},
    {"key": "SUPER+UP", "action": "window.tile_top"}
  ],
  "settings": {"input.key_repeat_rate_hz": 30}
}
```

A shortcut is identified by its key combination (`CTRL ALT SHIFT SUPER` +
one key, see `keys.py`). Actions and settings are listed in `registry.py`.

## Behaviour

* Unsupported action / setting / key, or an application without a launch
  command for the backend: skipped, with a warning.
* A slot or one-shot setting that cannot be applied is skipped with a
  warning; other items continue to apply.
* The configuration wins. A key held by something else is taken over; what
  was there is recorded in a ledger (`<state dir>/desktop-config/<backend>.ledger.json`).
* An item removed from the configuration is restored from the ledger, unless
  it was changed by someone else since (then it is left alone).
* `--dry-run` reads the system and prints every change, including displaced
  foreign bindings, without writing anything.

## Backends

A backend only translates (`plan`) and touches storage (`read`/`write`/
`commit`); see `backend.py`. State it can read and restore is a *slot*
(rc entry, xfconf property, registry value, generated file, or supported live
X11 setting). Things that can only be applied (volume, display mode, power
plan, and some Windows system parameters) are one-shot *steps*.

| Item | KDE | XFCE | Windows |
|---|---|---|---|
| window.maximize / minimize / close | yes | yes | yes |
| window.maximize_horizontal / vertical | yes | yes | - |
| window.raise / lower / shade / stick | yes | yes | - |
| window.restore | - | - | yes |
| window.fullscreen | yes | yes | - |
| window.keep_above | yes | yes | yes |
| window.tile_left / right | yes | yes | yes (Win+arrow) |
| window.tile_top / bottom | yes | yes | - |
| window.move_*_screen | yes | - | yes |
| window.move_*_workspace | yes | yes | yes |
| workspace.next / previous | yes | yes | yes |
| desktop.show | yes | yes | yes |
| overview.toggle | yes | - | yes |
| system.lock, screenshot.region | yes | yes | yes (Win+L is reserved) |
| application.launch | yes | yes | yes |
| appearance.color_scheme | yes (Breeze) | - | yes |
| display.resolution | yes (`device_name` + `refresh_rate_hz`) | yes (`device_name`, X11) | yes |
| input.key_repeat_* | yes | yes | yes (native steps) |
| input.numlock_on_login | yes | - | - |
| mouse.double_click_interval_ms | yes | yes | yes |
| appearance.cursor_size / cursor_theme | yes | yes | - |
| appearance.font_antialiasing | yes | yes | yes (native step) |
| sound.output_* | yes (`pactl`) | yes (`pactl`) | yes (`pycaw`) |
| notifications.enabled | - | - | yes |
| notifications.do_not_disturb | - | yes | - |
| power.display_timeout_minutes | - | yes (AC + battery) | yes (AC + battery) |
| power.sleep_timeout_minutes | - | - | yes |

Multi-monitor: `display.resolution` holds one output (`device_name`).
KDE also needs `refresh_rate_hz` to select an exact KScreen mode; XFCE uses
`xrandr` and is limited to X11. Put machine-specific display settings in the
appropriate overlay. Cursor settings are intentionally limited to KDE/XFCE;
unsupported settings are warned and skipped rather than approximated.
