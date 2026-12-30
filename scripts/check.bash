#!/bin/bash
# Run before deploying: configurator and tree tests, grain linter,
# render check.
# Needs Salt, and python3 with jsonschema, PyYAML and pytest.
# Arguments go to render_check.py, e.g. --all.

set -euo pipefail

repo="$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")/.."
# __pycache__ under srv/salt would be deployed.
export PYTHONDONTWRITEBYTECODE=1

(cd "$repo/srv/salt/tree/desktop/files" &&
	python3 -m pytest -q -p no:cacheprovider configurator/tests)
python3 -m pytest -q -p no:cacheprovider "$repo/scripts/oobe/tests"
python3 "$repo/scripts/oobe/lint_grains.py"
python3 "$repo/scripts/render_check.py" "$@"
