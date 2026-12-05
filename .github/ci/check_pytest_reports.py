"""Refuse les suites vides et les sauts non prévus dans les tests CI."""

import sys
import xml.etree.ElementTree as ET

RESTIC_REASON = "restic ou bash absent : test de restauration sauté (la CI le lance dans l'image de sauvegarde)"


def check(filename, *, allow_restic_skip):
    root = ET.parse(filename)
    failures = []
    passed = 0
    for case in root.iter('testcase'):
        name = f'{case.get("classname")}::{case.get("name")}'
        skip = case.find('skipped')
        if skip is not None:
            if (allow_restic_skip and name.endswith('test_infra_phase3::test_restauration_sur_depot_temporaire')
                    and skip.get('type') == 'pytest.skip' and skip.get('message') == RESTIC_REASON):
                print(f'{name} : {RESTIC_REASON}')
                continue
            failures.append(f'{name} sauté : {skip.get("message")}')
        elif case.find('failure') is not None or case.find('error') is not None:
            failures.append(f'{name} a échoué')
        else:
            passed += 1
    if not passed:
        failures.append('aucun test réussi')
    print(f'{filename} : {passed} tests réussis, {len(failures)} anomalies', flush=True)
    for failure in failures:
        print(failure, file=sys.stderr)
    return not failures


if __name__ == '__main__':
    backend_report, postgres_report = sys.argv[1:]
    backend_ok = check(backend_report, allow_restic_skip=True)
    postgres_ok = check(postgres_report, allow_restic_skip=False)
    sys.exit(0 if backend_ok and postgres_ok else 1)
