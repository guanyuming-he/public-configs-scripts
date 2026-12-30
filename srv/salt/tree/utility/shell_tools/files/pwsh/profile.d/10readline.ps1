# Bash-like line editing: Emacs keys, Tab completes to the common prefix.
if ([Console]::IsInputRedirected -or -not (Get-Command Set-PSReadLineOption -ErrorAction Ignore)) { return }

# EditMode resets the key bindings, so it comes first.
Set-PSReadLineOption -EditMode Emacs
Set-PSReadLineOption -HistoryNoDuplicates -MaximumHistoryCount 2000 -BellStyle None

# As HISTCONTROL=ignorespace, keeping PSReadLine's filter for secrets.
Set-PSReadLineOption -AddToHistoryHandler {
    param([string]$line)
    if ($line.StartsWith(' ')) { return $false }
    [Microsoft.PowerShell.PSConsoleReadLineOptions]::DefaultAddToHistoryHandler.Invoke($line)
}

# Bash has no inline suggestions. Fails on hosts without VT support.
try { Set-PSReadLineOption -PredictionSource None } catch {}

Set-PSReadLineKeyHandler -Key Tab -Function Complete
Set-PSReadLineKeyHandler -Key Ctrl+w -Function UnixWordRubout
Set-PSReadLineKeyHandler -Key Alt+Backspace -Function BackwardKillWord
Set-PSReadLineKeyHandler -Key Ctrl+d -Function DeleteCharOrExit
