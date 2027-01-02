import argparse
import sys
from pathlib import Path

from . import backends  # noqa: F401  (registers the backends)
from .backend import BACKENDS
from .engine import apply_configuration
from .loader import ConfigurationError, load
from .registry import BACKEND_NAMES


def _paths(common: str, backend: str, overlay: str | None) -> list[Path]:
	"""The unified file, plus the backend overlay if one exists."""
	paths = [Path(common)]
	found = Path(overlay) if overlay else paths[0].parent / f"{backend}.json"
	if found.exists() or overlay:
		paths.append(found)
	return paths


def _show(config) -> None:
	print("shortcuts:")
	for shortcut in config.shortcuts:
		parts = [
			shortcut.name or str(shortcut.key),
			str(shortcut.key),
			shortcut.action,
		]
		parts += [f"{k}={v}" for k, v in shortcut.parameters.items()]
		print("  " + "  ".join(parts))
	print("settings:")
	for name, value in sorted(config.settings.items()):
		print(f"  {name} = {value}")


def main(argv: list[str] | None = None) -> int:
	parser = argparse.ArgumentParser(
		description="Validate or apply a desktop configuration. "
		"<backend>.json next to the unified file is merged in automatically."
	)
	sub = parser.add_subparsers(dest="command", required=True)
	check = sub.add_parser(
		"validate", help="validate the unified file with every overlay"
	)
	check.add_argument("config", help="unified configuration JSON")
	apply = sub.add_parser("apply", help="apply with one backend")
	apply.add_argument("config", help="unified configuration JSON")
	apply.add_argument("--backend", required=True, choices=BACKEND_NAMES)
	apply.add_argument(
		"--overlay", help="overlay JSON (default: <backend>.json)"
	)
	apply.add_argument(
		"--dry-run",
		action="store_true",
		help="show what would change without changing anything",
	)
	show = sub.add_parser(
		"list", help="show the merged shortcuts and settings for one backend"
	)
	show.add_argument("config", help="unified configuration JSON")
	show.add_argument("--backend", required=True, choices=BACKEND_NAMES)
	show.add_argument(
		"--overlay", help="overlay JSON (default: <backend>.json)"
	)
	args = parser.parse_args(argv)

	if args.command == "validate":
		status = 0
		for name in BACKEND_NAMES:
			paths = _paths(args.config, name, None)
			try:
				config = load(*paths)
			except ConfigurationError as exc:
				print(f"{name}: {exc}", file=sys.stderr)
				status = 2
				continue
			print(
				f"{name}: ok ({len(config.shortcuts)} shortcuts, "
				f"{len(config.settings)} settings, "
				f"{len(paths)} file(s))"
			)
		return status

	if args.command == "list":
		try:
			config = load(*_paths(args.config, args.backend, args.overlay))
		except ConfigurationError as exc:
			print(exc, file=sys.stderr)
			return 2
		_show(config)
		return 0

	try:
		config = load(*_paths(args.config, args.backend, args.overlay))
		backend = BACKENDS[args.backend]()
	except (ConfigurationError, RuntimeError) as exc:
		print(exc, file=sys.stderr)
		return 2
	report = apply_configuration(config, backend, dry_run=args.dry_run)
	for label in ("planned", "applied", "skipped", "warnings", "errors"):
		stream = sys.stderr if label in ("warnings", "errors") else sys.stdout
		for line in getattr(report, label):
			print(f"{label}: {line}", file=stream)
	return 1 if report.errors else 0


if __name__ == "__main__":
	raise SystemExit(main())
