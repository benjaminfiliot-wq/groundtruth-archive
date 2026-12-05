import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
BASH = os.environ.get('GT_CI_BASH', 'bash')


def workflow(name):
    return yaml.load((ROOT / f'.github/workflows/{name}.yml').read_text(encoding='utf-8'), Loader=yaml.BaseLoader)


class BackendGateTest(unittest.TestCase):
    def test_pytest_failure_is_the_workflow_failure(self):
        step = next(s for s in workflow('ci')['jobs']['backend']['steps'] if 'pytest ' in s.get('run', ''))
        with tempfile.TemporaryDirectory() as tmp:
            fake_uv = Path(tmp) / 'uv'
            fake_uv.write_text('#!/bin/bash\nexit "$FIXTURE_TEST_EXIT"\n', encoding='utf-8')
            fake_uv.chmod(0o755)
            # Le shim est exporté comme fonction pour les installations Windows sans shebang natif.
            shell = 'uv() { command bash "$FIXTURE_UV" "$@"; }\n' + step['run']
            for code in (1, 5):
                with self.subTest(code=code):
                    result = subprocess.run([BASH, '-eo', 'pipefail', '-c', shell], cwd=ROOT / 'backend',
                                            env={**os.environ, 'RUNNER_TEMP': tmp, 'FIXTURE_UV': fake_uv.as_posix(),
                                                 'FIXTURE_TEST_EXIT': str(code)}, check=False)
                    self.assertEqual(result.returncode, code)

    def test_quality_steps_cannot_be_silently_disabled(self):
        for (workflow_name, job), commands in {
            ('ci', 'backend'): ('python .github/ci/test_ci.py', "pytest -rs -m 'postgres and not ollama'", 'check_definitions.py'),
            ('ci', 'frontend'): ('npm ci', 'npm test', 'npm run lint', 'npm run typecheck', 'npm run build'),
            ('ci', 'n8n'): ('check_n8n.sh', 'bash infra/n8n/recette-locale.sh'),
            ('e2e-demo', 'demo'): ('npm run e2e',),
            ('regression-gate', 'compare'): ('python .github/ci/regression_gate.py',),
        }.items():
            spec = workflow(workflow_name)['jobs'][job]
            self.assertNotIn('if', spec, job)
            self.assertNotIn('continue-on-error', spec, job)
            for command in commands:
                with self.subTest(job=job, command=command):
                    matches = [step for step in spec['steps']
                               if (step.get('run', '').strip() == command if command == 'npm run e2e'
                                   else command in step.get('run', ''))]
                    self.assertEqual(len(matches), 1)
                    self.assertNotIn('if', matches[0])
                    self.assertNotIn('continue-on-error', matches[0])


class RegressionGateTest(unittest.TestCase):
    def test_incomplete_or_failed_comparison_is_not_a_pass(self):
        from regression_gate import outcome

        for code, verdict, report, expected in (
            (0, {'decision': 'PASS', 'compared_cases': 4, 'error_cases': 0}, True, 'PASS'),
            (0, {'decision': 'WARN', 'compared_cases': 4, 'error_cases': 0}, True, 'WARN'),
            (1, {'decision': 'BLOCK', 'compared_cases': 4, 'error_cases': 0}, True, 'BLOCK'),
            (2, None, False, 'ERREUR'),
            (0, None, False, 'ERREUR'),
            (0, {'decision': 'PASS', 'compared_cases': 0, 'error_cases': 0}, True, 'ERREUR'),
            (0, {'decision': 'WARN', 'compared_cases': 3, 'error_cases': 1}, True, 'ERREUR'),
            (1, {'decision': 'PASS', 'compared_cases': 4, 'error_cases': 0}, True, 'ERREUR'),
        ):
            with self.subTest(code=code, verdict=verdict, report=report):
                self.assertEqual(outcome(code, verdict, has_report=report), expected)


class ReportGateTest(unittest.TestCase):
    def test_only_documented_backend_skip_is_allowed(self):
        backend = '<testcase classname="tests.test_infra_phase3" name="test_restauration_sur_depot_temporaire">'
        backend += "<skipped type=\"pytest.skip\" message=\"restic ou bash absent : test de restauration sauté (la CI le lance dans l'image de sauvegarde)\"/></testcase>"
        passed = '<testcase classname="tests.test_example" name="test_fixture"/>'
        skipped = '<testcase classname="tests.test_postgres" name="test_connexion"><skipped message="Postgres indisponible"/></testcase>'
        script = ROOT / '.github/ci/check_pytest_reports.py'
        with tempfile.TemporaryDirectory() as tmp:
            backend_xml, postgres_xml = (Path(tmp) / name for name in ('backend.xml', 'postgres.xml'))
            backend_xml.write_text(f'<testsuites><testsuite>{passed}{backend}</testsuite></testsuites>', encoding='utf-8')
            for rows, expected in ((passed, 0), (skipped, 1), ('', 1)):
                with self.subTest(rows=rows):
                    postgres_xml.write_text(f'<testsuites><testsuite>{rows}</testsuite></testsuites>', encoding='utf-8')
                    result = subprocess.run([sys.executable, script, backend_xml, postgres_xml], capture_output=True)
                    self.assertEqual(result.returncode, expected, result.stderr.decode())


if __name__ == '__main__':
    unittest.main()
