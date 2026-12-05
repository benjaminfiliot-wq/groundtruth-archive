"""Vérifie les définitions y compris celles qui exigent Ollama, sans l'appeler."""

from pathlib import Path

from groundtruth.audit_donnees import main as audit_data
from groundtruth.models import load_pack, load_target

packs = sorted(path for path in Path('packs').iterdir() if path.is_dir() and not path.name.startswith('.'))
targets = sorted(Path('targets').glob('*.yaml'))
if not packs or not targets:
    raise SystemExit('Aucun pack ou aucune cible trouvé.')
for pack in packs:
    load_pack(pack)
for target in targets:
    load_target(target.as_posix())
print(f'{len(packs)} packs et {len(targets)} cibles valides.')
raise SystemExit(audit_data([]))
