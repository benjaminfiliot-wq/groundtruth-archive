"""Régénère src/lib/demo-packs.ts à partir des vrais packs (packs/*/pack.yaml + cases/*.yaml).

Usage (depuis frontend/) : python scripts/gen-demo-packs.py   (nécessite PyYAML)
"""
import glob
import json
import os

import yaml

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))
OUT = os.path.join(HERE, "..", "src", "lib", "demo-packs.ts")

packs = []
for pack_file in sorted(glob.glob(os.path.join(ROOT, "packs", "*", "pack.yaml"))):
    folder = os.path.dirname(pack_file)
    with open(pack_file, encoding="utf-8") as f:
        pack = yaml.safe_load(f)
    pack["description"] = " ".join(str(pack.get("description", "")).split())
    cases = []
    for case_file in sorted(glob.glob(os.path.join(folder, "cases", "*.yaml"))):
        with open(case_file, encoding="utf-8") as f:
            cases += yaml.safe_load(f) or []
    pack["cases"] = cases
    packs.append(pack)

header = (
    "// Fichier généré par scripts/gen-demo-packs.py à partir de packs/*/ (données fictives du dépôt).\n"
    "// Ne pas éditer à la main.\n"
    'import type { PackDetail } from "./types";\n\n'
)
with open(OUT, "w", encoding="utf-8", newline="\n") as f:
    f.write(header + "export const DEMO_PACKS: PackDetail[] = " + json.dumps(packs, ensure_ascii=False, indent=2) + ";\n")
print(f"{len(packs)} packs, {[len(p['cases']) for p in packs]} cas -> {os.path.relpath(OUT)}")
