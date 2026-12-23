#!/bin/bash

echo "DEPRECATED: now use salt instead!"

# Dotfiles are installed to dirs by creating links between them.
# Symlinks may not work for some programs which refuse to read symlink configs
# (probably for security reasons)
# This script must be executed inside the dir it resides in.
#
# Each dir will have a list of dot files to install to.

set -u

###############################################################################
# Variables 
###############################################################################

readonly -a DIRS=(
	.config/vifm
)

readonly -a DOTFILES_0=(
	vifmrc
)

###############################################################################
# Functions
###############################################################################
. ./common-deploy-dotfiles.bash

###############################################################################
# Main
###############################################################################
main
