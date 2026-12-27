# Boucher et al. found that bad characters are a good source of supply chain
# attacks. 
# I won't write Unicode texts as much as possible, and the following are good
# funcs to check if any file has any character other than printable ASCIIs.

_ascii_check_params() {
	if ! [[ -f "$1" ]]; then
		echo "$1 cannot be accessed as a file."
		return 1
	fi

	return 0
}

ascii_only() {
	_ascii_check_params "$1" || return 1

	# delete all printable asciis and see if there's any left.
	if [[ -n $(LC_ALL=C tr -d '\11\12\15\40-\176' <"$1" | od -An -tx1) ]]; then
		echo "No."
	else
		echo "Yes."
	fi
}

# print all that are not ascii printable in hex.
ascii_print() {
	_ascii_check_params "$1" || return 1

	# delete all printable asciis and see if there's any left.
	LC_ALL=C tr -d '\11\12\15\40-\176' <"$1" | od -An -tx1
}

# Erase all that are not ascii printable
ascii_erase() {
	_ascii_check_params "$1" || return 1

	# delete all printable asciis and see if there's any left.
	local tmp
	tmp=$(mktemp) || return 1
	# Write back with cat, so the file keeps its owner and permissions.
	if LC_ALL=C tr -cd '\11\12\15\40-\176' <"$1" >"$tmp" && cat "$tmp" >"$1"; then
		rm "$tmp"
	else
		rm "$tmp"
		echo "Could not erase non-asciis."
		return 1
	fi
}

# List the files under a directory with bytes other than printable ASCII, tab,
# LF and CR. Files containing NUL (binaries, but also UTF-16) and .git are
# skipped. Fails if any file is listed.
ascii_check_dir() {
	local dir=${1:-.} status=0
	if ! [[ -d "$dir" ]]; then
		echo "$dir cannot be accessed as a directory."
		return 1
	fi

	LC_ALL=C grep -rlI --exclude-dir=.git -e $'[^\t\r -~]' -- "$dir" ||
		status=$?
	case $status in
	0) return 1 ;;
	1) echo "Yes." ;;
	*) return "$status" ;;
	esac
}
