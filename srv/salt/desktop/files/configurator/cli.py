import argparse
import sys

from . import backends  # noqa: F401  (registers the available backends)
from .backend import BACKENDS, apply_configuration
from .loader import ConfigurationError, load


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate or apply a desktop-config JSON file")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("config", help="path to configuration JSON")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("validate", parents=[common], help="check the configuration")
    apply = sub.add_parser("apply", parents=[common], help="apply the configuration with a backend")
    apply.add_argument("--backend", required=True, choices=sorted(BACKENDS))
    apply.add_argument("--dry-run", action="store_true", help="resolve and report without changing anything")
    args = parser.parse_args(argv)

    try:
        config = load(args.config)
    except ConfigurationError as exc:
        print(exc, file=sys.stderr)
        return 2
    if args.command == "validate":
        print(f"Valid configuration: {len(config.shortcuts)} shortcuts, "
              f"{len(config.actions)} actions, {len(config.applications)} applications, "
              f"{len(config.settings)} settings")
        return 0

    report = apply_configuration(config, BACKENDS[args.backend](), dry_run=args.dry_run)
    for label in ("planned", "applied", "skipped", "warnings", "errors"):
        stream = sys.stderr if label in ("warnings", "errors") else sys.stdout
        for line in getattr(report, label):
            print(f"{label}: {line}", file=stream)
    return 1 if report.errors else 0


if __name__ == "__main__":
    raise SystemExit(main())
