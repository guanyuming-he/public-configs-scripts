from dataclasses import dataclass, field
from typing import Any

from .keys import KeyCombination


@dataclass(frozen=True)
class Action:
    id: str
    type: str
    name: str | None = None
    application: str | None = None
    parameters: dict[str, Any] = field(default_factory=dict)
    arguments: tuple[str, ...] = ()


@dataclass(frozen=True)
class Shortcut:
    id: str
    key: KeyCombination
    action: str
    enabled: bool = True
    description: str | None = None


@dataclass(frozen=True)
class Setting:
    id: str
    key: str
    value: Any
    enabled: bool = True
    description: str | None = None


@dataclass(frozen=True)
class DesktopConfiguration:
    schema_version: int
    applications: dict[str, dict[str, Any]]
    actions: dict[str, Action]
    shortcuts: tuple[Shortcut, ...]
    settings: tuple[Setting, ...] = ()
