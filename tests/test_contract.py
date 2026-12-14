import base64
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import shutil
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import inventory
import proposal
import main

MODULE = 'avm/res/storage/storage-account'
DECL = "module data 'br/public:" + MODULE + ":0.31.0' = {}\n"


class Contract(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name).resolve()
        (self.root / 'nested').mkdir()
        self.file = self.root / 'nested/sample.bicep'
        self.file.write_text(DECL)
        self.rows = inventory.scan(self.root, [MODULE])
        self.approval = {'repository': 'owner/fixture', 'defaultBranch': 'trunk', 'baseSha': 'a' * 40,
                         'actorIds': ['12'], 'expires': '2099-01-01T00:00:00Z', 'modules': [MODULE],
                         'appLogin': 'fixture-bot[bot]',
                         'permissionReview': 'contents:write,pull_requests:write,issues:read,metadata:read',
                         'routeReview': {'reviewer': 'test-only', 'evidence': 'mocked-route-review',
                                         'noDeployment': True, 'paths': ['nested/sample.bicep'], 'workflowHashes': {}}}
        self.env = {'GITHUB_REPOSITORY': 'owner/fixture', 'GITHUB_EVENT_NAME': 'workflow_dispatch',
                    'GITHUB_REF': 'refs/heads/trunk', 'GITHUB_SHA': 'a' * 40, 'GITHUB_ACTOR_ID': '12',
                    'INPUT_CONFIRM': 'CREATE_ONE_AVM_PR', 'PROPOSAL_TOKEN': 'ghs_FAKE'}
        self.event = {'repository': {'full_name': 'owner/fixture', 'default_branch': 'trunk', 'fork': False}}

    def tearDown(self):
        self.tmp.cleanup()

    def gate(self, env=None, approval=None):
        return proposal.local_gate(env or self.env, self.event, {'approved': [approval or self.approval]},
                                   self.root, 'a' * 40, self.rows)

    def test_exact_allowlists(self):
        self.assertEqual(inventory.modules(json.dumps([MODULE])), [MODULE])
        for value in ([], {}, [MODULE, MODULE], ['*'], ['br/public:' + MODULE], [1], ['avm/res/../escape']):
            with self.subTest(value=value), self.assertRaises((ValueError, TypeError)):
                inventory.modules(json.dumps(value))

    def test_lexer_and_direct_child_reference(self):
        self.file.write_text("// module ignored 'br/public:avm/res/fake/fake:1.0.0' = {}\n" +
                            "var text = '''module hidden 'x' = {}'''\n" +
                            "module child 'br:mcr.microsoft.com/bicep/avm/res/network/a/b:1.2.3' = {}\n" + DECL)
        rows = inventory.scan(self.root, [MODULE])
        self.assertEqual([x['status'] for x in rows], ['not-allowlisted', 'checked'])

    def test_alias_nearest_and_reject_bad_config(self):
        config = self.root / 'bicepconfig.json'
        for value in ('{bad', '{"moduleAliases":{"br":{"public":{"registry":"mcr.microsoft.com"}}}}',
                      '{"moduleAliases":{"br":{"public":{"registry":"invalid.example","modulePath":"bicep"}}}}'):
            config.write_text(value)
            with self.assertRaises(ValueError):
                inventory.scan(self.root, [MODULE])
        (self.file.parent / 'bicepconfig.json').write_text('{}')
        self.assertEqual(inventory.scan(self.root, [MODULE])[0]['status'], 'checked')

    def test_fail_closed_syntax(self):
        for text in ("import * as p from 'x'\n" + DECL, DECL.replace(':0.31.0', ':latest'),
                     DECL.replace(" 'br", "\n 'br"), DECL + '/* ' + DECL + ' */',
                     DECL + "module escape '../../../x' = {}\n", '/* unclosed'):
            self.file.write_text(text)
            with self.subTest(text=text), self.assertRaises(ValueError):
                inventory.scan(self.root, [MODULE])

    def test_symlink_rejected(self):
        (self.root / 'link').symlink_to(self.file)
        with self.assertRaises(ValueError):
            inventory.scan(self.root, [MODULE])

    def test_unrelated_external_excluded(self):
        self.file.write_text(DECL + "module remote 'br:registry.invalid.example/private/image:1.0.0' = {}\n")
        self.assertEqual(inventory.scan(self.root, [MODULE])[1]['status'], 'excluded-external')

    def test_no_approved_consumers_shipping(self):
        self.assertEqual(json.loads((main.ROOT / 'consumers.json').read_text())['approved'], [])
        with self.assertRaisesRegex(ValueError, 'consumer-not-approved'):
            proposal.local_gate(self.env, self.event, {'approved': []}, self.root, 'a' * 40, self.rows)

    def test_proposal_local_negative_boundaries(self):
        self.gate()
        for key, value in [('GITHUB_EVENT_NAME', 'pull_request'), ('GITHUB_REF', 'refs/heads/feature'),
                           ('GITHUB_ACTOR_ID', '99'), ('GITHUB_SHA', 'b'*40), ('INPUT_CONFIRM', ''),
                           ('PROPOSAL_TOKEN', ''), ('PROPOSAL_TOKEN', 'github_pat_fake')]:
            bad = dict(self.env, **{key: value})
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.gate(env=bad)
        for mutate in [lambda x: x.update(expires='2020-01-01T00:00:00Z'),
                       lambda x: x['routeReview'].update(noDeployment=False),
                       lambda x: x['routeReview'].update(paths=[]),
                       lambda x: x.update(permissionReview='all')]:
            bad = copy.deepcopy(self.approval); mutate(bad)
            with self.assertRaises(ValueError):
                self.gate(approval=bad)

    def test_workflow_drift_and_mutable_uses(self):
        path = self.root / '.github/workflows/check.yml'
        path.parent.mkdir(parents=True)
        path.write_text('jobs:\n  check:\n    uses: owner/thing/.github/workflows/test.yml@main\n')
        with self.assertRaises(ValueError):
            proposal.workflow_hashes(self.root)
        path.write_text('on: pull_request\n')
        with self.assertRaisesRegex(ValueError, 'workflow-route-drift'):
            self.gate()

    def test_mock_github_token_scope_and_head(self):
        class Fake:
            def __init__(inner):
                inner.responses = [{'total_count': 1, 'repositories': [{'full_name': 'owner/fixture'}]},
                                   {'default_branch': 'trunk'}, {'sha': 'a'*40}, []]
                inner.calls = []
            def get(inner, route):
                inner.calls.append(route)
                return inner.responses.pop(0)
        api = Fake(); proposal.remote_gate(api, self.approval)
        self.assertEqual(len(api.calls), 4)
        for mutate in [lambda x: x.responses[0].update(total_count=2),
                       lambda x: x.responses[2].update(sha='b'*40),
                       lambda x: x.responses[3].append({'head': {'ref': 'avm-deps/public-avm-pins'}})]:
            api = Fake(); mutate(api)
            with self.assertRaises(ValueError):
                proposal.remote_gate(api, self.approval)

    def test_report_never_constructs_github_client_or_writer(self):
        (self.root / 'renovate.json').write_text('THIS CONSUMER CONFIG MUST NEVER BE PARSED')
        event_path = self.root / 'event.json'
        event_path.write_text(json.dumps(self.event))
        subprocess.run(['git', 'init', '-q', str(self.root)], check=True)
        subprocess.run(['git', '-C', str(self.root), 'add', '.'], check=True)
        subprocess.run(['git', '-C', str(self.root), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid',
                        'commit', '-qm', 'synthetic input'], check=True)
        sha = subprocess.check_output(['git', '-C', str(self.root), 'rev-parse', 'HEAD'], text=True).strip()
        env = dict(self.env, GITHUB_SHA=sha, INPUT_MODULES=json.dumps([MODULE]), GITHUB_EVENT_PATH=str(event_path))
        def forbidden(*args):
            self.fail('write authority accessed during report')
        result = main.perform('report', env, self.root, self.root,
                              lookup=lambda rows, _: [dict(r, selected='0.31.2') for r in rows],
                              github_factory=forbidden, write=forbidden)
        self.assertEqual(result['proposal'], 'not-requested')
        self.assertEqual(result['coverageStatus'], 'incomplete-without-syntax-validation')
        self.assertEqual(result['syntaxValidation'], 'not-performed')
        for rows in ([], [dict(self.rows[0], selected='1.0.0')], [dict(self.rows[0], file='bad', selected='0.31.2')]):
            with self.assertRaises(ValueError):
                main.perform('report', env, self.root, self.root, lookup=lambda *args: rows,
                             github_factory=forbidden, write=forbidden)

    def test_action_tools_do_not_resolve_from_caller_working_directory(self):
        tool = self.root / 'downloaded-tool'
        caller = self.root / 'caller'
        caller.mkdir()
        shutil.copytree(main.ROOT / 'src', tool / 'src', ignore=shutil.ignore_patterns('__pycache__'))
        shutil.copyfile(main.ROOT / 'toolchain.json', tool / 'toolchain.json')
        for name in ('main.py', 'proposal.py', 'inventory.py', 'toolchain.json'):
            (caller / name).write_text('raise RuntimeError("caller tooling executed")')
        probe = ('import sys; from pathlib import Path; sys.path.insert(0,sys.argv[1]); '
                 'import main,inventory,proposal; '
                 'assert main.ROOT == Path(sys.argv[1]).parent; '
                 'assert Path(inventory.__file__).parent == Path(sys.argv[1]); '
                 'assert Path(proposal.__file__).parent == Path(sys.argv[1])')
        subprocess.run([sys.executable, '-B', '-c', probe, str(tool / 'src')], cwd=caller, check=True)

    def test_writer_config_boundaries(self):
        config = proposal.writer_config(self.approval, [dict(self.rows[0], selected='0.31.2')])
        self.assertEqual(config['repositories'], ['owner/fixture'])
        self.assertEqual(config['requireConfig'], 'ignored')
        self.assertFalse(config['allowScripts'])
        self.assertFalse(config['force']['automerge'])
        self.assertEqual(config['force']['prConcurrentLimit'], 1)
        self.assertEqual(config['force']['packageRules'][0]['allowedVersions'], '0.31.2')

    def test_cleanup_after_docker_failure(self):
        with patch.object(main, 'execute', side_effect=RuntimeError('synthetic')), \
             patch.object(main.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '', '')) as clean:
            with self.assertRaises(RuntimeError):
                main.report_lookup(self.rows, self.root)
            self.assertEqual(clean.call_count, 3)
            self.assertEqual(clean.call_args_list[-1].args[0][:3], ['docker', 'network', 'rm'])

    def test_writer_token_only_in_process_environment(self):
        config = proposal.writer_config(self.approval, [dict(self.rows[0], selected='0.31.2')])
        with patch.dict(main.os.environ, {'DOCKER_CONFIG': '/tmp/empty-auth', 'UNRELATED_SECRET': 'must-not-pass'}), \
             patch.object(main, 'execute', return_value='ready') as execute, \
             patch.object(main.subprocess, 'run', return_value=subprocess.CompletedProcess([], 0, '', '')):
            main.writer(config, 'ghs_FAKE', self.root)
            arguments = execute.call_args.args[0]
            self.assertNotIn('ghs_FAKE', ' '.join(arguments))
            self.assertNotIn('UNRELATED_SECRET', execute.call_args.kwargs['env'])
            self.assertEqual(execute.call_args.kwargs['env']['RENOVATE_TOKEN'], 'ghs_FAKE')
            self.assertNotIn('ghs_FAKE', (self.root / 'writer.json').read_text())

    def test_pr_content_verification(self):
        pr = dict(number=1, html_url='https://github.com/owner/fixture/pull/1',
                  head={'sha': 'b'*40, 'ref': 'avm-deps/public-avm-pins', 'repo': {'full_name': 'owner/fixture'}},
                  base={'sha': 'a'*40, 'ref': 'trunk'}, user={'login': 'fixture-bot[bot]'}, auto_merge=None)
        selected = [dict(self.rows[0], selected='0.31.2')]
        class Fake:
            def __init__(inner, content):
                inner.values = [[pr], [{'filename': 'nested/sample.bicep', 'status': 'modified'}],
                                {'encoding': 'base64', 'content': base64.b64encode(content.encode()).decode()}]
            def get(inner, route):
                return inner.values.pop(0)
        result = main.verify_pr(Fake(DECL.replace('0.31.0', '0.31.2')), self.approval, selected, self.root)
        self.assertEqual(result['ci'], 'not-verified')
        with self.assertRaises(ValueError):
            main.verify_pr(Fake(DECL + '// unapproved edit'), self.approval, selected, self.root)


if __name__ == '__main__':
    unittest.main(verbosity=2)
