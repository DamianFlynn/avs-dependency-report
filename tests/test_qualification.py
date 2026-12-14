"""Qualification regressions; no service credentials or live writer activation."""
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
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
import main

class Qualification(unittest.TestCase):
    def test_selection_drift_fails_before_possible_write(self):
        with tempfile.TemporaryDirectory() as name:
            receipt=Path(name)/'receipt'
            with patch.object(main,'remote_gate') as gate:
                with self.assertRaisesRegex(ValueError,'unreviewed-selection'):
                    main.run_proposal(None,{'expectedUpdates':[]},[dict(file='main.bicep',reference='ref:0.1.0',version='0.1.0',selected='0.1.1')],None,None,None,receipt)
                gate.assert_not_called()
            self.assertFalse(receipt.exists())

    def test_signal_receipt_and_output_exist_before_writer(self):
        # Exercise main and real OS signals in a child, with only the operation mocked.
        for sig in (signal.SIGINT,signal.SIGTERM,signal.SIGKILL):
            with self.subTest(signal=sig), tempfile.TemporaryDirectory() as name:
                root=Path(name)
                script='''
import sys, os, signal, time
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import main
main.execute=lambda *a,**k: ''
def operation(*a,receipt,**k):
    main.persist_receipt(receipt,dict(writerStarted=True,writes='possible',knownPr=None))
    Path(os.environ['RUNNER_TEMP'],'ready').touch()
    time.sleep(20)
main.perform=operation
signal.signal(signal.SIGTERM,lambda *a: (_ for _ in ()).throw(RuntimeError('interrupted')))
sys.argv=['main.py','report']
sys.exit(main.main())
'''
                env={**os.environ,'RUNNER_TEMP':name,'GITHUB_WORKSPACE':name,'GITHUB_OUTPUT':str(root/'output'),'GITHUB_STEP_SUMMARY':str(root/'summary')}
                process=subprocess.Popen([sys.executable,'-B','-c',script,str(main.ROOT/'src')],env=env)
                try:
                    for _ in range(100):
                        if (root/'ready').exists():break
                        time.sleep(.02)
                    self.assertTrue((root/'ready').exists())
                    output=Path((root/'output').read_text().strip().split('=',1)[1])
                    self.assertEqual(json.loads((output/'possible-write.json').read_text())['writes'],'possible')
                    process.send_signal(sig); process.wait(timeout=5)
                    result=json.loads((output/'report.json').read_text())
                    self.assertEqual(result['status'],'interrupted-or-running' if sig==signal.SIGKILL else 'failed')
                finally:
                    if process.poll() is None:process.kill();process.wait()

    def test_failure_reconciliation_failure_retains_possible(self):
        with tempfile.TemporaryDirectory() as name:
            receipt=Path(name)/'receipt'
            class Client:
                def get(self,*a):raise RuntimeError('unavailable')
            with patch.object(main,'remote_gate'),patch.object(main,'writer_config',return_value={}):
                def fail(*a):raise KeyboardInterrupt()
                with self.assertRaises(KeyboardInterrupt):
                    main.run_proposal(Client(),{'repository':'owner/fixture','baseSha':'a'*40},[],None,None,None,receipt,fail)
            result=json.loads(receipt.read_text())
            self.assertEqual(result['reconciliation'],'read-failed')
            self.assertEqual(result['writes'],'possible')

    def test_proposed_ci_checks_exact_fixture_diff(self):
        import textwrap
        text=(main.ROOT/'examples/smoke-pr-check.yml').read_text()
        code=textwrap.dedent(text.split("python3 - <<'PY'\n",1)[1].rsplit('          PY',1)[0])
        with tempfile.TemporaryDirectory() as name:
            root=Path(name); path=root/'infra/synthetic/fixture.bicep';path.parent.mkdir(parents=True)
            original="module fixture 'br/public:avm/res/resources/resource-group:0.4.1' = {}\n"
            def git(*args):return subprocess.check_output(['git','-C',name,*args],text=True).strip()
            git('init','-q','-b','main')
            def commit():
                git('add','.')
                git('-c','user.name=Fixture','-c','user.email=fixture@example.invalid','-c','commit.gpgsign=false','commit','-qm','fixture')
                return git('rev-parse','HEAD')
            path.write_text(original);base=commit()
            for version,extra,success in [('0.4.4',False,True),('0.4.5',False,False),('0.4.4',True,False)]:
                path.write_text(original.replace('0.4.1',version))
                if extra:(root/'unexpected.txt').write_text('must fail')
                head=commit()
                result=subprocess.run([sys.executable,'-c',code],cwd=root,env={**os.environ,'BASE':base,'HEAD':head},capture_output=True)
                self.assertEqual(result.returncode==0,success)
