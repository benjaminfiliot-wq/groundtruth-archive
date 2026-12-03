# Campagne réelle avec K2 Horizon en local (Ollama), sur les 3 packs.
#   1) k2-v1-q4 (3.7B 4 bits) contre k2-v1-09b (0.9B, ~2,5x plus rapide) : le modèle rapide régresse-t-il ?
#   2) k2-v1 (3.7B 8 bits) contre k2-v1-q4 : la compression 4 bits régresse-t-elle ?
# Le cache Warmstart réutilise les réponses q4 de la 1re comparaison dans la 2e.
# Usage : pwsh scripts/campagne-k2.ps1   (rapports dans reports/k2/, ignorés par git)
param([int]$Repeats = 3)
$ErrorActionPreference = 'Continue'
$env:GROUNDTRUTH_MODEL_TIMEOUT = if ($env:GROUNDTRUTH_MODEL_TIMEOUT) { $env:GROUNDTRUTH_MODEL_TIMEOUT } else { '900' }
$racine = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $racine 'backend')
$comparaisons = @(
  @{ nom = 'q4-vs-09b'; base = 'k2-v1-q4'; cand = 'k2-v1-09b' },
  @{ nom = 'q8-vs-q4';  base = 'k2-v1';    cand = 'k2-v1-q4' }
)
foreach ($c in $comparaisons) {
  $dossier = Join-Path $racine "reports/k2/$($c.nom)"
  New-Item -ItemType Directory -Force $dossier | Out-Null
  foreach ($pack in 'artisans-btp', 'clinique-esthetique', 'industrie-logistique') {
    Write-Host "=== $($c.nom) / $pack : début $(Get-Date -Format HH:mm)" -ForegroundColor Cyan
    uv run groundtruth compare --pack "../packs/$pack" `
      --baseline "../targets/$($c.base).yaml" --candidate "../targets/$($c.cand).yaml" `
      --repeats $Repeats --workers 1 --analyze `
      --out "$dossier/$pack.md" --json "$dossier/$pack.json"
    Write-Host "=== $($c.nom) / $pack : fin $(Get-Date -Format HH:mm), code $LASTEXITCODE" -ForegroundColor Cyan
  }
}
Write-Host "Campagne terminée $(Get-Date -Format 'dd/MM HH:mm')." -ForegroundColor Green
