# Lists source files below the current directory. Args: language names.
function findsrc {
    $known = @{
        bash = 'sh', 'bash'; sh = 'sh'; c = 'c', 'h'; coq = 'v'; rocq = 'v'
        'c++' = 'c', 'h', 'cc', 'hh', 'cpp', 'hpp', 'cxx', 'hxx'; cpp = 'c', 'h', 'cc', 'hh', 'cpp', 'hpp', 'cxx', 'hxx'
        cu = 'c', 'h', 'cc', 'hh', 'cpp', 'hpp', 'cxx', 'hxx', 'cu', 'cuh'; cuda = 'c', 'h', 'cc', 'hh', 'cpp', 'hpp', 'cxx', 'hxx', 'cu', 'cuh'
        go = 'go'; java = 'java'; ml = 'ml', 'mli'; ocaml = 'ml', 'mli'; py = 'py', 'pyw'; python = 'py', 'pyw'
        rs = 'rs'; rust = 'rs'; tex = 'tex'; latex = 'tex'
    }
    if ($args.Count -eq 0) { return }
    $exts = foreach ($lang in $args) {
        if (-not $known.ContainsKey($lang)) { Write-Error "$lang is not supported."; return }
        $known[$lang]
    }
    Get-ChildItem -Recurse -File -Force |
        Where-Object { $_.Extension.TrimStart('.') -in $exts } |
        Resolve-Path -Relative
}
