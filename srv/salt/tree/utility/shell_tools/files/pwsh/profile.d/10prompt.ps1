# Same shape as the bash prompt: user@???:dir$, at most 2 trailing directories.
function prompt {
    $sep = [IO.Path]::DirectorySeparatorChar
    $path = $PWD.Path
    if ($path -eq $HOME -or $path.StartsWith("$HOME$sep", [StringComparison]::OrdinalIgnoreCase)) {
        $path = '~' + $path.Substring($HOME.Length)
    }
    $parts = $path.Split($sep, [StringSplitOptions]::RemoveEmptyEntries)
    if ($parts.Count -gt 3) {
        $head = if ($parts[0] -eq '~') { "~$sep..." } else { '...' }
        $path = $head, $parts[-2], $parts[-1] -join $sep
    }
    "$([Environment]::UserName)@???:$path$ "
}
