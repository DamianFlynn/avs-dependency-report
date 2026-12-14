"""Regression and real git object proof for the release/approval dependency order."""
import base64
import json
from pathlib import Path
import subprocess
import tempfile
import io
import unittest
from unittest.mock import patch
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import inventory
import main
import proposal

MODULE = 'avm/res/storage/storage-account'
DECL = "module data 'br/public:" + MODULE + ":0.31.0' = {}\n"


class Revisions(unittest.TestCase):
    def test_public_approval_fetch_has_no_empty_bearer_header(self):
        class Opener:
            def open(inner, request, **kwargs):
                self.assertIsNone(request.get_header('Authorization'))
                return io.BytesIO(b'{}')
        with patch.object(proposal.urllib.request, 'build_opener', return_value=Opener()):
            self.assertEqual(proposal.GitHub('').get(proposal.AUTHORITY), {})

    def test_interpolation_cannot_truncate_inventory(self):
        exploit = "var s = '${replace(p, '/*', '')}'\n" + DECL + '/* note */\n' + DECL.replace('data', 'other')
        stream = inventory.tokens(exploit)
        self.assertEqual(sum(token[:2] == ('identifier', 'module') for token in stream), 2)

    def test_bytes_fail_before_lookup(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            for content in [DECL.replace('\n', '\r\n').encode(), b'\xef\xbb\xbf' + DECL.encode()]:
                (root / 'main.bicep').write_bytes(content)
                with self.assertRaisesRegex(ValueError, 'source-byte-format'):
                    inventory.scan(root, [MODULE])
                self.assertEqual((root / 'main.bicep').read_bytes(), content)

    def test_proposal_is_build_locked(self):
        self.assertTrue(proposal.PROPOSALS_QUALIFIED)
        with self.assertRaisesRegex(ValueError, 'proposal-repository-not-qualified'):
            main.perform('propose', {}, Path('/unused'), Path('/unused'))

    def test_receipt_precedes_writer_and_survives_nonzero(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name); receipt = root / 'receipt.json'
            def failing(*args):
                self.assertEqual(json.loads(receipt.read_text())['writes'], 'possible')
                raise subprocess.CalledProcessError(1, ['synthetic-writer'])
            with patch.object(main, 'remote_gate'), patch.object(main, 'writer_config', return_value={}):
                with self.assertRaises(subprocess.CalledProcessError):
                    main.run_proposal(None, {'repository':'owner/fixture','baseSha':'a'*40}, [], root, root, 'ghs_FAKE', receipt, failing)
            self.assertEqual(json.loads(receipt.read_text())['stage'], 'writer')

    def test_acyclic_real_git_release_chain(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            def git(*args):
                return subprocess.check_output(['git', '-C', name, *args], text=True).strip()
            git('init', '-q', '-b', 'approval-entries')
            def commit(path, content):
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_text(content); git('add', '.')
                git('-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', '-c', 'commit.gpgsign=false', 'commit', '-qm', path)
                return git('rev-parse', 'HEAD')
            (root/'main.bicep').write_text(DECL)
            tool = commit('tool', 'immutable tool release')
            wrapper = commit('wrapper', 'uses: DamianFlynn/avs-dependency-report@' + tool)
            caller = commit('.github/workflows/propose.yml', 'uses: DamianFlynn/avs-dependency-report/.github/workflows/propose.yml@' + wrapper)
            entry={'repository':'owner/fixture','defaultBranch':'trunk','baseSha':caller,
                   'actorIds':['12'],'expires':'2099-01-01T00:00:00Z','modules':[MODULE],
                   'appLogin':'fixture-bot[bot]',
                   'permissionReview':'contents:write,pull_requests:write,issues:read,metadata:read',
                   'routeReview':{'reviewer':'synthetic','evidence':'local git plumbing',
                     'noDeployment':True,'paths':['main.bicep'],'workflowHashes':proposal.workflow_hashes(root)}}
            ledger = {'schema':1,'toolSha':tool,'approved':[entry]}
            approval = commit('consumers.json', json.dumps(ledger))
            git('checkout','-q','--detach',caller)
            calls = []
            class Authority:
                def get(self, route):
                    calls.append(route)
                    if '/compare/' in route:
                        revision = route.split('/compare/')[1].split('...')[0]
                        return {'status':'identical', 'merge_base_commit':{'sha':git('merge-base', revision, 'approval-entries')}}
                    ref = route.split('?ref=')[1]
                    return {'encoding':'base64', 'content':base64.b64encode(git('show', ref + ':consumers.json').encode()).decode()}
            self.assertEqual(proposal.load_approvals(Authority(), approval, tool), ledger)
            env={'GITHUB_REPOSITORY':'owner/fixture','GITHUB_EVENT_NAME':'workflow_dispatch',
                 'GITHUB_REF':'refs/heads/trunk','GITHUB_SHA':caller,'GITHUB_ACTOR_ID':'12',
                 'INPUT_CONFIRM':'CREATE_ONE_AVM_PR','PROPOSAL_TOKEN':'ghs_FAKE'}
            event={'repository':{'full_name':'owner/fixture','default_branch':'trunk'}}
            resolved=proposal.load_approvals(Authority(), approval, tool)
            self.assertEqual(proposal.local_gate(env,event,resolved,root,caller,inventory.scan(root,[MODULE]))[0],entry)
            env['GITHUB_SHA']=tool
            with self.assertRaisesRegex(ValueError,'unreviewed-base'):
                proposal.local_gate(env,event,resolved,root,caller,inventory.scan(root,[MODULE]))
            self.assertTrue(all(r.startswith(proposal.AUTHORITY) for r in calls))
            with self.assertRaisesRegex(ValueError, 'approval-tool-binding'):
                proposal.load_approvals(Authority(), approval, wrapper)
            for value in ['main', 'a'*39, 'A'*40, '../other']:
                with self.assertRaisesRegex(ValueError, 'approval-full-sha'):
                    proposal.load_approvals(Authority(), value, tool)
            class Untrusted:
                def get(self, route):
                    return {'status':'diverged','merge_base_commit':{'sha':tool}}
            with self.assertRaisesRegex(ValueError, 'approval-not-authoritative'):
                proposal.load_approvals(Untrusted(), approval, tool)

    def test_final_failure_artifact_retains_receipt(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            def failing(*args, receipt, **kwargs):
                main.persist_receipt(receipt, {'writerStarted':True,'writes':'possible','stage':'writer','knownPr':None})
                raise subprocess.CalledProcessError(1,['synthetic'])
            environment={'RUNNER_TEMP':name,'GITHUB_WORKSPACE':name,
                         'GITHUB_OUTPUT':str(root/'output'),'GITHUB_STEP_SUMMARY':str(root/'summary')}
            with patch.dict(main.os.environ, environment), patch.object(main.sys,'argv',['main.py','report']), \
                 patch.object(main,'execute'), patch.object(main,'perform',side_effect=failing):
                self.assertEqual(main.main(),1)
            result=json.loads(next(root.glob('avm-result-*/report.json')).read_text())
            self.assertEqual(result['reason'],'subprocess-failed')
            self.assertEqual(result['writeReceipt']['writes'],'possible')
