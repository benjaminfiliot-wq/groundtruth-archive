# Comparaison des deux configurations 0.9B depuis la racine du dépôt.
param([ValidateRange(1, 2147483647)][int]$Repeats = 3)
$ErrorActionPreference = 'Stop'
$racine = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $racine
try {
    $dossier = 'reports/k2/09b-v1-vs-v2'
    New-Item -ItemType Directory -Force -Path $dossier | Out-Null
    foreach ($pack in 'artisans-btp', 'clinique-esthetique', 'industrie-logistique') {
        Write-Host "=== $pack : début $(Get-Date -Format HH:mm)"
        uv run --project backend --locked groundtruth compare --pack "packs/$pack" `
            --baseline targets/k2-v1-09b.yaml --candidate targets/k2-v2-09b.yaml `
            --repeats $Repeats --workers 1 --analyze `
            --out "$dossier/$pack.md" --json "$dossier/$pack.json"
        if ($LASTEXITCODE -notin 0, 1) {
            throw "Campagne $pack interrompue (code $LASTEXITCODE)"
        }
        Write-Host "=== $pack : fin $(Get-Date -Format HH:mm), code $LASTEXITCODE"
    }
} finally {
    Pop-Location
}
