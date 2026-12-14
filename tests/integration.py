"""Full pinned report/writer with synthetic TLS services on an internal Docker network.

No pulls, internet routing, GitHub credentials or published artifacts. The only
adapter changes network placement and installs the ephemeral fixture TLS CA.
"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid
from unittest.mock import patch
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import main
import inventory
import proposal

def command(*args):
    return subprocess.check_output(args, text=True).strip()

with tempfile.TemporaryDirectory(prefix='avm-integration-') as name:
    directory = Path(name).resolve(); directory.chmod(0o755)
    caller = directory / 'caller'; caller.mkdir()
    module = 'avm/res/storage/storage-account'
    content = ("param p string = 'value'\n"
               "var ordinary = '${replace('${p}', '/*', '')}'\n"
               "var multiline = $'''${replace(p, '''/*''', '')}'''\n"
               "var extraQuote = '''x''''\n"
               f"module first 'br/public:{module}:0.31.0' = {{}}\n"
               "// don't hide the previous pin\n/* note */\n"
               f"module second 'br/public:{module}:0.31.0' = {{}}\n")
    (caller / 'main.bicep').write_text(content)
    (caller / 'renovate.json').write_text('{"automerge":true,"extends":["local>untrusted/fixture"]}')
    command('git', 'init', '-q', '-b', 'trunk', str(caller))
    command('git', '-C', str(caller), 'add', '.')
    command('git', '-C', str(caller), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@example.invalid', '-c', 'commit.gpgsign=false', 'commit', '-qm', 'synthetic input')
    sha = command('git', '-C', str(caller), 'rev-parse', 'HEAD')
    command('git', 'clone', '-q', '--bare', str(caller), str(directory / 'seed'))
    tls = directory / 'tls'; tls.mkdir()
    # Disposable test TLS identity only; not an App, token or credential for a real service.
    subprocess.run(['openssl','req','-x509','-newkey','rsa:2048','-nodes','-days','1',
        '-subj','/CN=synthetic-fixture','-addext','subjectAltName=DNS:mcr.microsoft.com,DNS:api.github.com,DNS:github.com',
        '-keyout',str(tls/'key.pem'),'-out',str(tls/'cert.pem')], check=True, capture_output=True)
    command('chmod','-R','a+rX',str(directory))
    network='avm-test-'+uuid.uuid4().hex; server=network+'-services'
    image=main.PIN['image']; original_execute=main.execute
    command('docker','network','create','--internal',network)
    try:
        command('docker','run','-d','--pull=never','--network',network,'--name',server,
            '--network-alias','mcr.microsoft.com','--network-alias','api.github.com','--network-alias','github.com',
            '-v',str(directory/'seed')+':/seed:ro','-v',str(tls)+':/tls:ro',
            '-v',str(ROOT/'tests/fake-services.mjs')+':/services.mjs:ro',
            '--entrypoint=/usr/local/renovate/node',image,'/services.mjs')
        for _ in range(80):
            if 'ready' in command('docker','logs',server): break
            time.sleep(.25)
        else: raise AssertionError('fixture-startup')
        executed=[]
        force_nonzero=False
        exit_hook=directory/'exit-hook.mjs'
        exit_hook.write_text("process.on('exit', () => { process.exitCode = 17; });\n")
        exit_hook.chmod(0o444)
        def adapted(args, **kw):
            if args[:2]==['docker','run']:
                position=args.index(image)
                args=[a.replace('--network=bridge','--network='+network) for a in args[:position]]+[
                    '-v',str(tls)+':/tls:ro','--env=NODE_EXTRA_CA_CERTS=/tls/cert.pem',
                    '--env=GIT_SSL_CAINFO=/tls/cert.pem']+args[position:]
                if force_nonzero and args[-1].endswith('/renovate.js'):
                    position=args.index(image)
                    args=args[:position]+['-v',str(exit_hook)+':/exit-hook.mjs:ro']+args[position:position+1]+['--import','/exit-hook.mjs']+args[position+1:]
            executed.append(args)
            try:
                output=original_execute(args, **kw)
                if args[-1].endswith('/renovate.js'):
                    (directory/'writer-debug.log').write_text(output)
                return output
            except subprocess.CalledProcessError as error:
                print(error.stdout[-18000:]); print(error.stderr[-1000:]); raise
        class FakeGitHub:
            def __init__(self, token=''): pass
            def get(self, route):
                script="fetch('https://api.github.com'+"+json.dumps(route)+").then(async r=>{if(!r.ok)throw Error(r.status);console.log(await r.text())})"
                return json.loads(command('docker','exec','-e','NODE_EXTRA_CA_CERTS=/tls/cert.pem',server,
                    '/usr/local/renovate/node','-e',script))
        client=FakeGitHub()
        event=directory/'event.json'; event.write_text(json.dumps({'repository':{'full_name':'owner/fixture','default_branch':'trunk'}}))
        env=dict(GITHUB_EVENT_PATH=str(event),GITHUB_EVENT_NAME='workflow_dispatch',GITHUB_REPOSITORY='owner/fixture',
            GITHUB_SHA=sha,GITHUB_REF='refs/heads/trunk',INPUT_MODULES=json.dumps([module]))
        os.environ['DOCKER_CONFIG']=str(directory/'docker-auth'); Path(os.environ['DOCKER_CONFIG']).mkdir()
        with patch.object(main,'execute',adapted):
            work=directory/'report';work.mkdir()
            result=main.perform('report',env,caller,work)
            assert result['status']=='complete' and len(result['results'])==2
            assert [r['selected'] for r in result['results']]==['0.31.2','0.31.2']
            assert any(r[0]=='mcr.microsoft.com' for r in client.get('/test/records'))
            assert not any(r[1]!='GET' for r in client.get('/test/records'))
            print('PASS full report -> real gateway -> fake TLS MCR; exact two patch selections')
            client.get('/test/deny'); work=directory/'denied';work.mkdir()
            try: main.perform('report',env,caller,work)
            except subprocess.CalledProcessError: pass
            else: raise AssertionError('denied MCR reported success')
            assert not (work/'results/selection.json').exists()
            client.get('/test/allow')
            print('PASS full report MCR denial produces failure, no partial success')
            approval=dict(repository='owner/fixture',defaultBranch='trunk',baseSha=sha,appLogin='fixture-bot[bot]')
            selected=result['results']
            work=directory/'writer';work.mkdir();receipt=directory/'receipt.json'
            outcome=main.run_proposal(client,approval,selected,caller,work,'ghs_FAKE',receipt)
            assert outcome['number']==1 and json.loads(receipt.read_text())['stage']=='verified'
            assert len(client.get('/repos/owner/fixture/pulls'))==1
            assert command('docker','exec',server,'git','--git-dir=/tmp/repos/owner/fixture.git','show',outcome['headSha']+':main.bicep')==content.replace('0.31.0','0.31.2').strip()
            try: proposal.remote_gate(client,approval)
            except ValueError as error: assert str(error)=='proposal-already-open'
            else: raise AssertionError('repeat allowed')
            print('PASS full pinned Renovate CLI creates one exact two-line pin PR, ignores consumer config, repeat refused')
            client.get('/test/reset')
            work=directory/'writer-failure';work.mkdir();receipt=directory/'failed-receipt.json'
            force_nonzero=True
            try: main.run_proposal(client,approval,selected,caller,work,'ghs_FAKE',receipt)
            except subprocess.CalledProcessError as error: assert error.returncode==17
            else: raise AssertionError('nonzero did not fail')
            finally: force_nonzero=False
            assert len(client.get('/repos/owner/fixture/pulls'))==1
            assert json.loads(receipt.read_text())['writes']=='possible'
            print('PASS full writer followed by nonzero leaves PR and conservative persisted receipt')
            client.get('/test/reset')
            work=directory/'writer-race';work.mkdir();receipt=directory/'race-receipt.json'
            def race(*args):
                client.get('/test/race'); main.writer(*args)
            try: main.run_proposal(client,approval,selected,caller,work,'ghs_FAKE',receipt,race)
            except ValueError as error: assert str(error)=='pr-provenance'
            else: raise AssertionError('base drift accepted')
            assert len(client.get('/repos/owner/fixture/pulls'))==1
            assert json.loads(receipt.read_text())['stage']=='verification'
            assert json.loads(receipt.read_text())['knownPr']['number']==1
            print('PASS full writer base race remains possible, verification fails with possible-write receipt')
            logs=command('docker','logs',server)
            assert 'UNHANDLED' not in logs and 'FIXTURE_ERROR' not in logs, logs
            assert any('renovate.js' in arg for call in executed for arg in call)
    finally:
        print(command('docker','logs',server))
        subprocess.run(['docker','rm','-f',server],capture_output=True)
        subprocess.run(['docker','network','rm',network],capture_output=True)
