from dataclasses import dataclass, field
from typing import Any

from .keys import KeyCombination


@dataclass(frozen=True)
class Shortcut:
	key: KeyCombination
	action: str
	parameters: dict[str, Any] = field(default_factory=dict)
	description: str | None = None
	name: str | None = None  # stable semantic identifier for named hotkeys


@dataclass(frozen=True)
class Configuration:
	# application id -> backend name -> launch argv
	launchers: dict[str, dict[str, tuple[str, ...]]]
	shortcuts: tuple[Shortcut, ...]
	settings: dict[str, Any]
	# application id -> backend name -> candidate launcher identifiers
	pins: dict[str, dict[str, tuple[str, ...]]] = field(default_factory=dict)
