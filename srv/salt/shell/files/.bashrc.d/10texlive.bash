# TeXLive to path if not already
if ! [[ ${PATH} == *texlive* ]]; then
	# The last match wins: home is preferred over system, newest year first.
	_tex=
	for _d in /usr/local/texlive/20* "${HOME}"/texlive/20*; do
		[[ -d $_d ]] && _tex=$_d
	done
	if [[ -n $_tex ]]; then
		export PATH="${_tex}/bin/x86_64-linux:${PATH}"
		export MANPATH="${_tex}/texmf-dist/doc/man:${MANPATH}"
		export INFOPATH="${_tex}/texmf-dist/doc/info:${INFOPATH}"
	fi
	unset _tex _d
fi
