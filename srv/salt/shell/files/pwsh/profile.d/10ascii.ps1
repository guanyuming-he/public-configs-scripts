# Check files for bytes other than printable ASCII, tab, LF and CR.
function Get-AsciiSplit([string]$Path) {
    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        Write-Error "$Path cannot be accessed as a file."
        return
    }
    $full = (Resolve-Path -LiteralPath $Path).ProviderPath
    $good = [Collections.Generic.List[byte]]::new()
    $bad = [Collections.Generic.List[byte]]::new()
    foreach ($b in [IO.File]::ReadAllBytes($full)) {
        if (($b -ge 32 -and $b -le 126) -or $b -in 9, 10, 13) { $good.Add($b) } else { $bad.Add($b) }
    }
    @{ Path = $full; Good = $good; Bad = $bad }
}

function ascii_only([string]$Path) {
    $r = Get-AsciiSplit $Path
    if ($r) { if ($r.Bad.Count) { 'No.' } else { 'Yes.' } }
}

function ascii_print([string]$Path) {
    $r = Get-AsciiSplit $Path
    if ($r -and $r.Bad.Count) { ($r.Bad | ForEach-Object { $_.ToString('x2') }) -join ' ' }
}

function ascii_erase([string]$Path) {
    $r = Get-AsciiSplit $Path
    if ($r) { [IO.File]::WriteAllBytes($r.Path, $r.Good.ToArray()) }
}
