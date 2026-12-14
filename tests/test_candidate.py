"""Local-only smoke candidate: public entry, shell cancellation and opaque fake tokens."""
import base64
import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
import main
import proposal


class Candidate(unittest.TestCase):
    def test_second_repo_rejected_even_with_authoritative_manifest(self):
        ledger = {'schema': 1, 'toolSha': 'a'*40, 'approved': [
            {'repository': 'owner/second', 'baseSha': 'b'*40, 'defaultBranch':'main',
             'actorIds':['12'], 'expires':'2099-01-01T00:00:00Z', 'modules':[],
             'permissionReview':'contents:write,pull_requests:write,issues:read,metadata:read',
             'routeReview':{'noDeployment':True,'reviewer':'synthetic','evidence':'fixture',
                            'paths':[],'workflowHashes':{}}}]}
        class Authority:
            def get(self, route):
                if '/compare/' in route:
                    return {'status': 'identical', 'merge_base_commit': {'sha': 'c'*40}}
                return {'encoding':'base64', 'content':base64.b64encode(json.dumps(ledger).encode()).decode()}
        self.assertEqual(proposal.load_approvals(Authority(), 'c'*40, 'a'*40), ledger)
        env = dict(GITHUB_REPOSITORY='owner/second', GITHUB_RUN_ATTEMPT='1',
                   INPUT_APPROVAL_SHA='c'*40, TOOL_REVISION='a'*40,
                   GITHUB_EVENT_NAME='workflow_dispatch',INPUT_CONFIRM='CREATE_ONE_AVM_PR',
                   GITHUB_REF='refs/heads/main',GITHUB_SHA='b'*40,GITHUB_ACTOR_ID='12',PROPOSAL_TOKEN='ghs_FAKE')
        event={'repository':{'full_name':'owner/second','default_branch':'main','fork':False}}
        self.assertEqual(proposal.local_gate(env,event,ledger,Path('/unused'),'b'*40,[])[0],ledger['approved'][0])
        with patch.object(main, 'execute') as execute, patch.object(main, 'load_approvals', return_value=ledger) as authority:
            with self.assertRaisesRegex(ValueError, 'proposal-repository-not-qualified'):
                main.perform('propose', env, Path('/unused'), Path('/unused'))
            execute.assert_not_called(); authority.assert_not_called()
        with tempfile.TemporaryDirectory() as name:
            env.update(RUNNER_TEMP=name, GITHUB_OUTPUT=name+'/output', GITHUB_STEP_SUMMARY=name+'/summary')
            with patch.dict(os.environ, env), patch.object(sys, 'argv', ['main.py','propose']), patch.object(main,'execute') as execute:
                self.assertEqual(main.main(), 1)
                execute.assert_not_called()
            report=json.loads(next(Path(name).glob('avm-result-*/report.json')).read_text())
            self.assertEqual(report['reason'],'proposal-repository-not-qualified')

    def test_build_lock_cannot_be_overridden_and_reruns_fail(self):
        proposal.entry_gate('report', {})
        proposal.entry_gate('propose', {'GITHUB_REPOSITORY':proposal.QUALIFIED_REPOSITORY,'GITHUB_RUN_ATTEMPT':'1'})
        for repository in ['owner/second', proposal.QUALIFIED_REPOSITORY.lower(), '', proposal.QUALIFIED_REPOSITORY+'/other']:
            with self.assertRaisesRegex(ValueError,'proposal-repository-not-qualified'):
                proposal.entry_gate('propose', {'GITHUB_REPOSITORY':repository,'GITHUB_RUN_ATTEMPT':'1',
                                               'QUALIFIED_REPOSITORY':repository,'PROPOSALS_QUALIFIED':'true'})
        for attempt in ['', '2', '01', 'true']:
            with self.assertRaisesRegex(ValueError,'proposal-rerun-forbidden'):
                proposal.entry_gate('propose', {'GITHUB_REPOSITORY':proposal.QUALIFIED_REPOSITORY,'GITHUB_RUN_ATTEMPT':attempt})

    def test_opaque_installation_token_transport(self):
        # Artificial shapes, never issued tokens. No JWT decoding or signature claim.
        for token in ['ghs_FAKE', 'ghs_123_fake-header.fake_payload.fake-signature',
                      'ghs_'+('x'*1200), 'ghs_123_'+('a-'*400)+'.b_c.d-e']:
            self.assertTrue(proposal.installation_token_shape(token))
        for token in ['', 'ghs_', 'ghp_FAKE', 'ghu_FAKE', 'Bearer ghs_FAKE',
                      'ghs_fake\nheader', 'ghs_fake\r', 'ghs_\tbad', 'ghs_ bad', 'ghs_é', 'ghs_\x00bad']:
            self.assertFalse(proposal.installation_token_shape(token))

    def test_actual_bash_entry_exec_propagates_signal_and_reconciles(self):
        command = (main.ROOT/'action.yml').read_text().split('      run: ',1)[1].strip()
        self.assertEqual(command, 'exec python3 "$ACTION_HOME/src/main.py" "$AVM_MODE"')
        for sig in (signal.SIGINT, signal.SIGTERM):
            with self.subTest(signal=sig), tempfile.TemporaryDirectory() as name:
                root=Path(name); (root/'src').mkdir()
                harness = '''
import sys, os, subprocess
from pathlib import Path
sys.path.insert(0, os.environ['REAL_SRC'])
import main
main.execute=lambda *a,**k: ''
main.remote_gate=lambda *a: None
main.writer_config=lambda *a: {}
class Client:
    def get(self,route):
        return [{'number':7,'html_url':'https://example.invalid/pr/7',
                 'head':{'ref':'avm-deps/public-avm-pins','sha':'b'*40}}]
def writer(*args):
    child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)'])
    Path(os.environ['RUNNER_TEMP'],'ready').write_text(str(os.getpid()))
    try:
        child.wait()
        Path(os.environ['RUNNER_TEMP'],'unexpected-completion').touch()
    finally:
        child.terminate(); child.wait(timeout=3)
        Path(os.environ['RUNNER_TEMP'],'writer-stopped').touch()
def operation(*a,receipt,**k):
    return main.run_proposal(Client(),{'repository':'owner/synthetic','baseSha':'a'*40},[],None,None,None,receipt,writer)
main.perform=operation
sys.exit(main.cli())
'''
                (root/'src/main.py').write_text(harness)
                env={**os.environ,'REAL_SRC':str(main.ROOT/'src'),'ACTION_HOME':name,'AVM_MODE':'report',
                     'RUNNER_TEMP':name,'GITHUB_WORKSPACE':name,'GITHUB_OUTPUT':name+'/output','GITHUB_STEP_SUMMARY':name+'/summary'}
                process=subprocess.Popen(['bash','--noprofile','--norc','-c',command],env=env,start_new_session=True)
                try:
                    for _ in range(150):
                        if (root/'ready').exists(): break
                        time.sleep(.02)
                    self.assertTrue((root/'ready').exists())
                    self.assertEqual(int((root/'ready').read_text()), process.pid)
                    process.send_signal(sig)  # Only the PID GitHub launched, not the process group.
                    self.assertEqual(process.wait(timeout=5),1)
                    self.assertTrue((root/'writer-stopped').exists())
                    self.assertFalse((root/'unexpected-completion').exists())
                    output=Path((root/'output').read_text().strip().split('=',1)[1])
                    report=json.loads((output/'report.json').read_text())
                    self.assertEqual(report['status'],'failed')
                    self.assertEqual(report['writeReceipt']['knownPr']['number'],7)
                    self.assertEqual(report['writeReceipt']['writes'],'possible')
                finally:
                    try: os.killpg(process.pid,signal.SIGKILL)
                    except ProcessLookupError: pass
                    process.wait()
