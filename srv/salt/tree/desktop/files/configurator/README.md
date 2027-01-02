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

## Implemented input and display settings

The common configuration requests conventional touchpad scrolling, disabled
pointer acceleration, 100% display scaling, and a 2560x1440 display mode.
It also disables removable-media automounting by default.

* KDE and XFCE configure libinput pointer and touchpad properties through
  XInput in X11 sessions. Wayland sessions, missing devices, and missing
  properties are skipped with warnings. These XInput operations affect the
  current session; persistent login-time enforcement is not yet provided.
* Windows disables Enhance Pointer Precision through the native mouse
  registry settings. Windows display-mode changes are tested before being
  applied.
* KDE uses KScreen to check the selected output's available modes and sets
  each output to 100% scaling. XFCE checks XRandR modes and uses XSettings for
  100% scaling. Unsupported resolutions are skipped.
* KDE disables Plasma removable-media automounting. XFCE disables Thunar
  removable-drive and media automounting. Manual mounting remains available.

Display brightness is applied through `brightnessctl` when available;
external monitor brightness is not assumed. Display orientation targets the
primary display through XRandR on X11. File-manager preferences, focus policy,
workspace count, and Do Not Disturb are implemented where the backend exposes
a known setting. Touchpad tap-to-click is applied through XInput/libinput in
X11 sessions. Brightness and orientation are opt-in settings: no hardware
state is overwritten by default. Unsupported sessions and missing controls
are skipped with warnings.

Taskbar pinning, HDR, broad service shutdown (location, Bluetooth, and Wi-Fi),
and Windows display orientation/brightness are not implemented. They are
intentionally not approximated through unrelated settings.
