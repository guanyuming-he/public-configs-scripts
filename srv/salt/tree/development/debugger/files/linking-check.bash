#!/bin/bash
# Sometimes we can't compile a program/dynamic library on the same system where
# it's to run. Thus, we might cross compile, or in rare cases, pull the binary
# from some source. 
#
# On GNU/Linux, where dynamic linking is dominant, version and ABI matches are
# important for this case. This simple script checks all dynamic libs needed by
# an ELF, and consults with the system's ldconfig to see if their versions
# match.

set -euo pipefail

# --missing: print only the libraries ldconfig does not know; fail if any.
MISSING_ONLY=0
if [[ "${1:-}" == "--missing" ]]; then
	MISSING_ONLY=1
	shift
fi

TARGET="${1:-}"

if [[ ! -f "$TARGET" ]]; then
	echo "Error: target file not found: $TARGET"
	echo "Usage: $0 [--missing] target"
	exit 1
fi

if ((MISSING_ONLY)); then
	# Not in a pipeline, so that a readelf failure is not taken as success.
	dynamic=$(readelf -d "$TARGET")
	known=$(/sbin/ldconfig -p | awk '{print $1}')
	status=0
	while read -r lib; do
		if [[ -n "$lib" ]] && ! grep -qxF -- "$lib" <<<"$known"; then
			echo "$lib"
			status=1
		fi
	done < <(sed -nE 's/.*\(NEEDED\).*\[(.*)\]/\1/p' <<<"$dynamic")
	exit "$status"
fi

echo "== Extracting NEEDED entries from $TARGET =="

# Extract SONAMEs
mapfile -t NEEDED < <(readelf -d "$TARGET" \
	| grep NEEDED \
	| sed -E 's/.*\[(.*)\]/\1/')

printf "%s\n" "${NEEDED[@]}"

echo
echo "== Caching ldconfig output =="

LDCONFIG_CACHE=$(mktemp)
trap 'rm -f "$LDCONFIG_CACHE"' EXIT

/sbin/ldconfig -p > "$LDCONFIG_CACHE"

echo "Cached $(wc -l < "$LDCONFIG_CACHE") entries"
echo

echo "== Checking resolution =="

for lib in "${NEEDED[@]}"; do
	echo "Checking: $lib"

	# exact SONAME match: libfoo.so.1 must not match libfoo.so.10
	MATCHES=$(awk -v lib="$lib" '$1 == lib' "$LDCONFIG_CACHE")

	if [[ -z "$MATCHES" ]]; then
		echo "   NOT FOUND in ldconfig"
		continue
	fi

	echo "   Found candidates:"
	echo "$MATCHES" | sed 's/^/	/'

	# Extract base name (.so from .so.xxx)
	base=$(echo "$lib" | sed -E 's/\.so(\..*)?/.so/')

	ALT_MATCHES=$(awk -v base="$base" \
		'$1 == base || index($1, base ".") == 1' "$LDCONFIG_CACHE")

	if [[ "$ALT_MATCHES" != "$MATCHES" ]]; then
		echo "	All versions available:"
		echo "$ALT_MATCHES" | sed 's/^/	/'
	fi

	echo
done

echo "== Done =="
