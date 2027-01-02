# Desktop Configurator

Desktop Configurator applies a declarative desktop configuration to KDE
Plasma, XFCE, and Windows. The configuration is data; backend modules
translate that data into platform-specific operations.

## Design

* **Data-driven:** settings, shortcuts, and application launch commands are
  declared in JSON and validated against the shared registry.
* **Encapsulated:** JSON expresses desired behaviour. Each backend determines
  how to implement it and declares its own capabilities.
* **Fault-tolerant:** unsupported items are skipped with a warning. A failed
  item does not prevent independent items from being applied.
* **Reversible:** persistent changes are tracked in a per-backend ledger.
  Removed settings are restored only when their current value still matches
  the value previously written by this tool.

## Usage

Run commands from the directory containing the `configurator` package:

```sh
python -m configurator validate configurator/config/common.json
python -m configurator list configurator/config/common.json --backend kde
python -m configurator apply configurator/config/common.json \
  --backend kde --dry-run
python -m configurator apply configurator/config/common.json --backend kde
```

Use `--overlay` to supply a backend-specific JSON document. A matching
`<backend>.json` file beside the common document is loaded automatically.
Overlays merge by hotkey identifier, setting key, and application identifier.
A `null` hotkey or setting removes the corresponding common entry. The
legacy `shortcuts` array continues to merge by physical key.

## Configuration

A document uses schema version 2. Its principal fields are:

* `applications`: named application launch commands, indexed by backend;
* `hotkeys`: named semantic hotkeys, each containing a key combination,
  action, and optional parameters. Overlays merge by hotkey identifier;
* `settings`: desired desktop settings from `registry.py`.

The older `shortcuts` array remains accepted for compatibility. New
configurations should use `hotkeys`, since stable semantic identifiers make
backend overlays and future keymap changes easier to maintain.

See `config/common.json` and the backend overlays for complete examples.
The JSON Schema is in `schemas/config.schema.json`.

## Backend contract

A backend implements `plan`, `read`, `write`, and `commit`. Planning must not
modify the system. It produces reversible storage slots and, where necessary,
one-shot operations. The engine owns validation, reporting, dry-run behaviour,
and restoration. Backend capability declarations determine which settings
and actions are considered supported; platform-specific limitations are
reported rather than silently approximated.

## State and safety

The ledger is stored under the platform configuration directory in
`desktop-config/`. Review a dry run before applying changes. Some operations,
such as display-mode changes and live system settings, are one-shot and cannot
be restored by the ledger. Run with the privileges of the desktop user whose
session is being configured; elevated execution can change the behaviour of
launched applications and session services.

## Platform support

A dash denotes a setting that is skipped with a warning.

| Setting | KDE | XFCE | Windows |
|---|---|---|---|
| Mouse acceleration, touchpad | persistent[^1] | X11 | yes |
| Resolution, scaling | yes | X11[^2] | yes |
| HDR | yes | - | yes |
| Orientation | yes | X11 | yes |
| Brightness | internal | internal | internal |
| Num Lock at login | yes | yes | yes |
| Taskbar pinning | yes | - | - |
| Wi-Fi, Bluetooth | yes | yes | yes |
| Location services | - | - | yes |
| Removable-media automount | yes | yes | admin |
| Display and sleep timeouts | yes | display | yes |

[^1]: Persistent on Wayland through KWin; session-only on X11.
[^2]: XFCE scaling is limited to 100% and 200%.

## Cautions

`config/common.json` disables Wi-Fi, Bluetooth and location services. Applying
it over a wireless connection, or with a Bluetooth keyboard, disconnects that
link. To retain a radio, set the corresponding key to `null` in an overlay.

`taskbar.pinned` replaces the existing pins. The previous list is recorded in
the ledger. HDR is supported through `display.hdr` but is not enabled by
default. The Windows scaling, HDR, radio, touchpad and orientation paths, and
the KDE D-Bus and KScreen paths, are covered by unit tests at most and have not
been exercised on hardware.
