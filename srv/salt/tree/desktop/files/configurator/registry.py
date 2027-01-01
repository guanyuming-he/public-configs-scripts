"""The shared vocabulary: every action and setting a config may use.

Each entry is a JSON Schema fragment: for an action it describes the
`parameters` object, for a setting it describes the `value`.
"""

BACKEND_NAMES = ("kde", "xfce4", "windows")

_NO_PARAMETERS = {"type": "object", "additionalProperties": False}

ACTIONS: dict[str, dict] = {
	name: _NO_PARAMETERS
	for name in (
		"window.maximize",
		"window.maximize_horizontal",
		"window.maximize_vertical",
		"window.raise",
		"window.lower",
		"window.shade",
		"window.stick",
		"window.minimize",
		"window.restore",
		"window.close",
		"window.fullscreen",
		"window.keep_above",
		"window.tile_left",
		"window.tile_right",
		"window.tile_top",
		"window.tile_bottom",
		"window.move_next_screen",
		"window.move_previous_screen",
		"window.move_next_workspace",
		"window.move_previous_workspace",
		"desktop.show",
		"overview.toggle",
		"workspace.next",
		"workspace.previous",
		"system.lock",
		"screenshot.region",
	)
}
ACTIONS["application.launch"] = {
	"type": "object",
	"additionalProperties": False,
	"required": ["application"],
	"properties": {
		"application": {"type": "string"},
		"arguments": {"type": "array", "items": {"type": "string"}},
	},
}

_PERCENT = {"type": "integer", "minimum": 0, "maximum": 100}
_MINUTES = {"type": "integer", "minimum": 0, "maximum": 1440}

SETTINGS: dict[str, dict] = {
	"appearance.color_scheme": {"enum": ["light", "dark"]},
	"appearance.cursor_size": {
		"type": "integer", "minimum": 8, "maximum": 128
	},
	"appearance.cursor_theme": {"type": "string", "minLength": 1},
	"appearance.font_antialiasing": {"type": "boolean"},
	"display.scale_percent": {"type": "integer", "minimum": 50, "maximum": 300},
	"display.resolution": {
		"type": "object",
		"additionalProperties": False,
		"required": ["width", "height"],
		"properties": {
			"width": {"type": "integer", "minimum": 640, "maximum": 16384},
			"height": {"type": "integer", "minimum": 480, "maximum": 16384},
			"refresh_rate_hz": {
				"type": "number",
				"exclusiveMinimum": 0,
				"maximum": 1000,
			},
			"device_name": {"type": "string", "minLength": 1},
		},
	},
	"input.key_repeat_delay_ms": {
		"type": "integer",
		"minimum": 0,
		"maximum": 1000,
	},
	"input.key_repeat_rate_hz": {
		"type": "integer",
		"minimum": 1,
		"maximum": 50,
	},
	"input.numlock_on_login": {"type": "boolean"},
	"mouse.double_click_interval_ms": {
		"type": "integer", "minimum": 100, "maximum": 1000
	},
	"mouse.acceleration_enabled": {"type": "boolean"},
	"touchpad.natural_scrolling": {"type": "boolean"},
	"automount.removable_media": {"type": "boolean"},
	"kde.cursor_shake_enlargement": {"type": "boolean"},
	"sound.output_volume_percent": _PERCENT,
	"sound.output_muted": {"type": "boolean"},
	"notifications.enabled": {"type": "boolean"},
	"notifications.do_not_disturb": {"type": "boolean"},
	"power.display_timeout_minutes": _MINUTES,
	"power.sleep_timeout_minutes": _MINUTES,
}
