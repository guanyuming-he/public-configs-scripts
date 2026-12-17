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
	"sound.output_volume_percent": _PERCENT,
	"sound.output_muted": {"type": "boolean"},
	"notifications.enabled": {"type": "boolean"},
	"notifications.do_not_disturb": {"type": "boolean"},
	"power.display_timeout_minutes": _MINUTES,
	"power.sleep_timeout_minutes": _MINUTES,
}
