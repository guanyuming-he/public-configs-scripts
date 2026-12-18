# Managed by Salt. Put your own settings in $PROFILE.
foreach ($file in Get-ChildItem -Path (Join-Path $PSScriptRoot 'profile.d') -Filter *.ps1 -ErrorAction Ignore | Sort-Object Name) {
    . $file.FullName
}
