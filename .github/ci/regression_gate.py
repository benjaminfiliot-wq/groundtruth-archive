"""Porte CI : une comparaison absente ou incomplète bloque comme une régression."""

import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from groundtruth.models import load_pack, load_target

PAIRS = Path('infra/ci/regression_targets.txt')
PAIR_PATTERN = re.compile(r'(packs/[a-z0-9-]+)\s+(targets/[a-z0-9-]+\.yaml)')


def outcome(code, verdict, *, has_report):
    if not has_report or not isinstance(verdict, dict):
        return 'ERREUR'
    compared = verdict.get('compared_cases')
    if type(compared) is not int or compared <= 0 or verdict.get('error_cases') != 0:
        return 'ERREUR'
    decision = verdict.get('decision')
    if (code == 0 and decision in ('PASS', 'WARN')) or (code == 1 and decision == 'BLOCK'):
        return decision
    return 'ERREUR'


def pairs():
    result = []
    for number, line in enumerate(PAIRS.read_text(encoding='utf-8').splitlines(), 1):
        line = line.partition('#')[0].strip()
        if not line:
            continue
        match = PAIR_PATTERN.fullmatch(line)
        if not match or match.groups() in result:
            raise ValueError(f'{PAIRS}:{number} : paire invalide ou dupliquée')
        result.append(match.groups())
    if not result:
        raise ValueError(f'{PAIRS} : pas de comparaison configurée')
    expected = {p.parent.as_posix() for p in Path('packs').glob('*/pack.yaml')}
    missing = expected - {pack for pack, _ in result}
    if missing:
        raise ValueError(f'Packs sans cible stub : {", ".join(sorted(missing))}')
    return result


def compare(base_sha, pack, target, scratch):
    source = f'git:{base_sha}:{target}'
    load_pack(pack)
    if any(load_target(path).provider != 'stub' for path in (source, target)):
        raise ValueError('Les deux cibles doivent utiliser le fournisseur stub')
    report, verdict = scratch / 'report.md', scratch / 'verdict.json'
    for path in (report, verdict):
        path.unlink(missing_ok=True)
    env = {key: value for key, value in os.environ.items()
           if not key.startswith(('GROUNDTRUTH_', 'OTEL_', 'LANGCHAIN_', 'LANGSMITH_'))}
    env.update(GROUNDTRUTH_DB=str(scratch / 'gate.db'), OLLAMA_BASE_URL='http://127.0.0.1:1')
    code = subprocess.run([
        sys.executable, '-c', 'from groundtruth import main; raise SystemExit(main())',
        'compare', '--pack', pack, '--baseline', source, '--candidate', target,
        '--out', str(report), '--json', str(verdict), '--fail-on', 'block',
    ], env=env, check=False, timeout=120).returncode
    data = json.loads(verdict.read_text(encoding='utf-8')) if verdict.is_file() else None
    status = outcome(code, data, has_report=report.is_file() and report.stat().st_size > 0)
    return status, f'CLI {code} ; {data.get("compared_cases", 0) if isinstance(data, dict) else 0} cas comparés'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('base_sha')
    args = parser.parse_args()
    if not re.fullmatch(r'[0-9a-f]{40}', args.base_sha):
        parser.error('SHA de base complet requis')
    lines = [f'### Porte de régression stub — base `{args.base_sha}`',
             '', '| Pack | Cible | Verdict | Détail |', '|---|---|---|---|']
    success = True
    try:
        with tempfile.TemporaryDirectory(prefix='groundtruth-gate-') as tmp:
            for pack, target in pairs():
                try:
                    status, detail = compare(args.base_sha, pack, target, Path(tmp))
                except (ValueError, OSError, subprocess.SubprocessError) as error:
                    print(f'{pack} / {target} : {error}', file=sys.stderr)
                    status, detail = 'ERREUR', 'voir les logs'
                lines.append(f'| `{pack}` | `{target}` | **{status}** | {detail} |')
                if status in ('BLOCK', 'ERREUR'):
                    success = False
    except (ValueError, OSError) as error:
        print(error, file=sys.stderr)
        lines += ['', '**ERREUR : aucune matrice exploitable.** Voir les logs.']
        success = False
    text = '\n'.join(lines) + '\n'
    print(text, end='')
    if summary := os.environ.get('GITHUB_STEP_SUMMARY'):
        with open(summary, 'a', encoding='utf-8') as handle:
            handle.write(text)
    return 0 if success else 1


if __name__ == '__main__':
    sys.exit(main())
