#!/bin/bash

set -euo pipefail

# The state puts texlive.profile into the working directory.
profile=$PWD/texlive.profile
if [[ ! -f $profile ]]; then
	echo "No profile." >&2
	exit 1
fi

curl --fail --retry 3 -LO \
https://mirror.ctan.org/systems/texlive/tlnet/install-tl-unx.tar.gz
curl --fail --retry 3 -LO \
https://mirror.ctan.org/systems/texlive/tlnet/install-tl-unx.tar.gz.sha512
curl --fail --retry 3 -LO \
https://mirror.ctan.org/systems/texlive/tlnet/install-tl-unx.tar.gz.sha512.asc

gpg --verify ./install-tl-unx.tar.gz.sha512.asc
sha512sum -c ./install-tl-unx.tar.gz.sha512
tar -xzf ./install-tl-unx.tar.gz
# The untared dir will be in the name install-tl-<year><mm><dd>.
# After a failed run there may be several; take the newest.
cd "$(ls -d ./install-tl-20* | tail -1)"
perl ./install-tl -profile "$profile"
