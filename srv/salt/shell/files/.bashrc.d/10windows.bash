# Git Bash only.
[[ $OSTYPE == msys ]] || return 0

# Run a PowerShell command, e.g.: psh Get-AppxPackage '*Terminal*'
psh() {
	pwsh.exe -NoProfile -Command "$*"
}
