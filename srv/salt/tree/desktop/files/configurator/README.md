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
Overlays merge by shortcut key, setting key, and application identifier.
A `null` action or setting removes the corresponding common entry.

## Configuration

A document uses schema version 2. Its principal fields are:

* `applications`: named applications and their launch argument vectors,
  indexed by backend;
* `shortcuts`: key combinations, semantic actions, and optional parameters;
* `settings`: desired desktop settings from `registry.py`.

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

Taskbar pinning is not implemented. KDE Plasma and XFCE store panel launcher
state in version- and panel-instance-dependent structures; no stable,
non-destructive interface is currently used by this project. Windows does not
provide a supported general-purpose API for pinning arbitrary applications.
HDR and broad service shutdown (location, Bluetooth, and Wi-Fi) are also not
implemented. They are intentionally not conflated with removable-media
automounting.
