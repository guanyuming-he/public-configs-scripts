#!/bin/bash
# Securely deploy ../srv/salt to /srv/salt, chowned as root:root. Only
# /srv/salt is replaced; the rest of /srv is left alone.
# See secure_deploy_root_dir in common.bash for how.

SCRIPT_DIR="$(dirname -- "$(realpath -- "${BASH_SOURCE[0]}")")"

. "$SCRIPT_DIR/common.bash"

secure_deploy_root_dir "$SCRIPT_DIR/../srv/salt" /srv/salt
