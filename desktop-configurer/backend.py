"""Backend contract. Concrete XFCE/KDE/Windows adapters will implement this."""

from dataclasses import dataclass, field
from typing import Callable, Protocol, runtime_checkable

from .model import Action, DesktopConfiguration, Setting, Shortcut


@dataclass
class ApplyReport:
    applied: list[str] = field(default_factory=list)
    planned: list[str] = field(default_factory=list)  # dry run: supported, would be applied
    skipped: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ResolvedAction:
    """An action plus the config entry of the application it references, if any."""
    action: Action
    application: dict | None = None

    def launch_command(self, backend_name: str) -> tuple[str, ...]:
        """Launch argv for this backend; raises LookupError if the application defines none."""
        launch = (self.application or {}).get("launch", {}).get(backend_name)
        if launch is None:
            raise LookupError(f"action {self.action.id!r}: application has no launch command for {backend_name!r}")
        return tuple(launch)


@runtime_checkable
class DesktopBackend(Protocol):
    @property
    def name(self) -> str: ...

    def supported_actions(self) -> set[str]:
        """Return semantic action names and extension action names supported by this backend."""
        ...

    def supported_settings(self) -> set[str]:
        """Return the setting keys (see registry.CORE_SETTINGS) supported by this backend."""
        ...

    def check_conflicts(self, config: DesktopConfiguration) -> dict[str, list[str]]:
        """Map shortcut IDs to conflicts; the engine skips those shortcuts."""
        ...

    def cleanup(self, config: DesktopConfiguration) -> None:
        """Remove stale resources owned by this backend; never touch unrelated resources."""
        ...

    def apply_shortcut(self, shortcut: Shortcut, action: ResolvedAction) -> None:
        """Register/update one shortcut using the backend's native mechanism."""
        ...

    def apply_setting(self, setting: Setting) -> None:
        """Apply one declarative setting using the backend's native mechanism."""
        ...

    def finalize(self) -> None:
        """Commit staged work (e.g. write a generated script). Called once after all items.

        apply_* may only stage changes; items are reported as applied only if this succeeds.
        """
        ...


BACKENDS: dict[str, Callable[[], DesktopBackend]] = {}  # name -> factory; concrete backends register here


def capability_of(action: Action) -> str:
    if action.type == "semantic":
        return action.name
    return f"extension:{action.name}" if action.type == "extension" else "command.execute"


def apply_configuration(config: DesktopConfiguration, backend: DesktopBackend, dry_run: bool = False) -> ApplyReport:
    """Apply supported enabled items. Unsupported capabilities warn and skip.

    apply_* may only stage changes, so items count as applied only after finalize() succeeds.
    With dry_run only read-only conflict detection runs; no cleanup or application occurs.
    Supported items that would be attempted go to `planned`.
    """
    report = ApplyReport()
    actions, settings = backend.supported_actions(), backend.supported_settings()
    staged: list[str] = []

    try:
        conflicts = backend.check_conflicts(config)
    except Exception as exc:
        report.errors.append(f"{backend.name}: conflict detection failed: {exc}")
        return report

    if not dry_run:
        try:
            backend.cleanup(config)
        except Exception as exc:
            report.errors.append(f"{backend.name}: cleanup failed; nothing applied: {exc}")
            return report

    def resolve(action: Action) -> ResolvedAction:
        app_id = action.application or action.parameters.get("application")
        return ResolvedAction(action, config.applications[app_id] if app_id else None)

    def run(item: Shortcut | Setting, capability: str, supported: set[str], call: Callable[[], None]) -> None:
        if not item.enabled:
            report.skipped.append(item.id)
        elif capability not in supported:
            report.skipped.append(item.id)
            report.warnings.append(f"{backend.name}: {item.id!r} skipped; capability {capability!r} is unsupported")
        elif dry_run:
            report.planned.append(item.id)
        else:
            try:
                call()
                staged.append(item.id)
            except Exception as exc:  # Backend failures are reported per item; later items can still apply.
                report.errors.append(f"{backend.name}: failed to apply {item.id!r}: {exc}")

    for shortcut in config.shortcuts:
        if shortcut.enabled and shortcut.id in conflicts:
            report.skipped.append(shortcut.id)
            report.warnings.extend(
                f"{backend.name}: {shortcut.id!r} conflicts with {existing}; skipped"
                for existing in conflicts[shortcut.id]
            )
            continue
        action = config.actions[shortcut.action]
        run(shortcut, capability_of(action), actions, lambda: backend.apply_shortcut(shortcut, resolve(action)))
    for setting in config.settings:
        run(setting, setting.key, settings, lambda: backend.apply_setting(setting))

    if not dry_run:
        try:
            backend.finalize()
            report.applied.extend(staged)
        except Exception as exc:
            report.errors.append(f"{backend.name}: finalize failed; not persisted: {', '.join(staged)}: {exc}")

    return report
