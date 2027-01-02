"""The contract between the engine and a desktop backend.

A backend is a translator plus dumb storage:

* `plan()` turns the portable configuration into *slots* (named places that
  hold a value: an rc entry, an xfconf property, a registry value, a file)
  and one-shot *steps* (things that can only be applied, not read back).
  It may read the system but never changes it.
* `read()` / `write()` access one slot. `write(slot, None)` deletes it.
* `commit()` makes staged writes effective (reload a daemon, restart a
  script) and returns warnings.

The engine owns everything else: ownership ledger, restoring what the
configuration no longer asks for, dry runs and reporting.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Protocol

from .keys import KeyCombination


@dataclass
class ApplyReport:
	applied: list[str] = field(default_factory=list)
	planned: list[str] = field(default_factory=list)  # dry run only
	skipped: list[str] = field(default_factory=list)
	warnings: list[str] = field(default_factory=list)
	errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class Binding:
	"""A shortcut as a backend sees it: all references already resolved."""

	key: KeyCombination
	action: str
	argv: tuple[str, ...] = ()  # only for application.launch
	description: str | None = None

	@property
	def id(self) -> str:
		return str(self.key)


Step = tuple[str, Callable[[], None]]


@dataclass
class Plan:
	slots: dict[str, Any] = field(default_factory=dict)
	steps: list[Step] = field(default_factory=list)
	skipped: dict[str, str] = field(default_factory=dict)  # item -> reason
	# Slot suffixes that must not be restored merely because the device
	# owning them is currently absent.
	retain: set[str] = field(default_factory=set)

	def skip(self, item: str, reason: str) -> None:
		self.skipped[item] = reason


class DesktopBackend(Protocol):
	name: str
	capabilities: frozenset[str]  # action names and setting keys

	def plan(
		self, shortcuts: Sequence[Binding], settings: Mapping[str, Any]
	) -> Plan: ...

	def read(self, slot: str) -> Any:
		"""Current value of a slot; None if it does not exist."""
		...

	def write(self, slot: str, value: Any) -> None:
		"""Stage a new value; None deletes the slot."""
		...

	def commit(self) -> list[str]:
		"""Make staged writes effective. Returns warnings."""
		...


BACKENDS: dict[str, Callable[[], DesktopBackend]] = {}
