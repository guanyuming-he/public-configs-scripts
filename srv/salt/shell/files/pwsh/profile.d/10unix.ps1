# Unix commands from Git for Windows (grep, sed, awk, ...). Appended to PATH,
# so Windows programs with the same name (find, sort) still come first.
if ($env:ProgramFiles) {
    $gitUsr = Join-Path $env:ProgramFiles 'Git\usr\bin'
    if ((Test-Path $gitUsr) -and ($env:PATH -split ';') -notcontains $gitUsr) {
        $env:PATH += ";$gitUsr"
    }
}

function ll { Get-ChildItem -Force @args }
