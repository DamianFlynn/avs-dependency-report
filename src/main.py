"""Trusted action entry point. No consumer executable or Renovate config is loaded."""
import hashlib
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid
import urllib.parse
import signal

from inventory import modules, require, scan
from proposal import GitHub, local_gate, remote_gate, writer_config, load_approvals, PROPOSALS_QUALIFIED

ROOT = Path(__file__).resolve().parent.parent
PIN = json.loads((ROOT / 'toolchain.json').read_text())


def execute(args, **kw):
    return subprocess.run(args, check=True, capture_output=True, text=True, timeout=600, **kw).stdout


def mount(source, target, writable=False):
    require(',' not in str(source), 'mount-path')
    return ['--mount', f'type=bind,source={source},target={target}' + ('' if writable else ',readonly')]


def sandbox(network):
    return ['docker', 'run', '--rm', '--pull=never', '--network=' + network, '--read-only',
            '--cap-drop=ALL', '--security-opt=no-new-privileges', '--user=12021:12021',
            '--tmpfs=/tmp:rw,nosuid,nodev,size=512m']


def report_lookup(rows, directory):
    inputs, results = directory / 'inputs', directory / 'results'
    inputs.mkdir(); results.mkdir()
    (inputs / 'inventory.json').write_text(json.dumps(rows))
    os.chmod(directory, 0o755); os.chmod(inputs, 0o755); os.chmod(results, 0o777)
    os.chmod(inputs / 'inventory.json', 0o444)
    identifier = uuid.uuid4().hex
    network, proxy, runner = 'avm-' + identifier, 'avm-proxy-' + identifier, 'avm-lookup-' + identifier
    try:
        execute(['docker', 'network', 'create', '--internal', network])
        execute(['docker', 'run', '-d', '--name', proxy] + sandbox('bridge')[3:] +
                mount(ROOT / 'src/tunnel.mjs', '/tunnel.mjs') +
                ['--entrypoint=/usr/local/renovate/node', PIN['image'], '/tunnel.mjs'])
        execute(['docker', 'network', 'connect', '--alias', 'registry-gateway', network, proxy])
        for _ in range(40):
            if 'ready' in execute(['docker', 'logs', proxy]):
                break
            time.sleep(.25)
        else:
            raise ValueError('gateway-not-ready')
        execute(sandbox(network) + ['--name', runner] + mount(inputs, '/inputs') + mount(results, '/results', True) +
                mount(ROOT / 'src/engine.mjs', '/engine.mjs') +
                ['--env=HTTP_PROXY=http://registry-gateway:8080', '--env=HTTPS_PROXY=http://registry-gateway:8080',
                 '--env=NO_PROXY=', '--entrypoint=/usr/local/renovate/node', PIN['image'], '/engine.mjs'])
        result = json.loads((results / 'selection.json').read_text())
        require(len(result) == sum(r['status'] == 'checked' for r in rows), 'incomplete-results')
        return result
    finally:
        errors = []
        for command in (['docker', 'rm', '-f', runner], ['docker', 'rm', '-f', proxy], ['docker', 'network', 'rm', network]):
            try:
                proc = subprocess.run(command, capture_output=True, text=True, timeout=30)
                if proc.returncode and 'No such' not in proc.stderr:
                    errors.append(command[1])
            except Exception:
                errors.append(command[1])
        require(not errors, 'cleanup-failed')


def writer(config, token, directory):
    path = directory / 'writer.json'
    path.write_text(json.dumps(config)); os.chmod(path, 0o444)
    identifier = uuid.uuid4().hex
    runner, network, proxy = 'avm-writer-' + identifier, 'avm-write-net-' + identifier, 'avm-write-proxy-' + identifier
    args = sandbox(network) + ['--name', runner] + mount(path, '/writer.json') + [
        '--env=RENOVATE_CONFIG_FILE=/writer.json', '--env=RENOVATE_TOKEN',
        '--env=LOG_LEVEL=debug', '--env=LOG_FORMAT=json',
        '--env=HTTP_PROXY=http://writer-gateway:8080', '--env=HTTPS_PROXY=http://writer-gateway:8080',
        '--env=http_proxy=http://writer-gateway:8080', '--env=https_proxy=http://writer-gateway:8080',
        '--env=NO_PROXY=', '--env=no_proxy=',
        '--entrypoint=/usr/local/renovate/node', PIN['image'], '/usr/local/renovate/dist/renovate.js']
    environment = {'PATH': os.environ['PATH'], 'HOME': os.environ['HOME'],
                   'DOCKER_CONFIG': os.environ['DOCKER_CONFIG'], 'RENOVATE_TOKEN': token}
    try:
        execute(['docker', 'network', 'create', '--internal', network])
        execute(['docker', 'run', '-d', '--name', proxy] + sandbox('bridge')[3:] +
                mount(ROOT / 'src/tunnel.mjs', '/tunnel.mjs') +
                mount(ROOT / 'src/writer-tunnel.mjs', '/writer-tunnel.mjs') +
                ['--entrypoint=/usr/local/renovate/node', PIN['image'], '/writer-tunnel.mjs'])
        execute(['docker', 'network', 'connect', '--alias', 'writer-gateway', network, proxy])
        for _ in range(40):
            if 'ready' in execute(['docker', 'logs', proxy]):
                break
            time.sleep(.25)
        else:
            raise ValueError('gateway-not-ready')
        output = execute(args, env=environment)
    finally:
        # Cleanup failure must not mask a writer exception or discard its receipt.
        failed = sys.exc_info()[0] is not None
        errors = []
        for command in (['docker', 'rm', '-f', runner], ['docker', 'rm', '-f', proxy], ['docker', 'network', 'rm', network]):
            try:
                cleanup = subprocess.run(command, capture_output=True, text=True, timeout=30)
                if cleanup.returncode and 'No such' not in cleanup.stderr:
                    errors.append(True)
            except Exception:
                errors.append(True)
        if not failed:
            require(not errors, 'writer-cleanup-failed')
    # Exit zero alone is not PR evidence; perform() checks the remote result too.
    for line in output.splitlines():
        try:
            record = json.loads(line)
        except ValueError:
            continue
        require(record.get('level', 0) < 40, 'writer-warning-or-error')


def verify_pr(client, approval, selected, root, observed=lambda pr: None):
    prefix = '/repos/' + approval['repository']
    pulls = client.get(prefix + '/pulls?state=open&per_page=100')
    matches = [p for p in pulls if p['head']['ref'].startswith('avm-deps/')]
    require(len(pulls) < 100 and len(matches) == 1, 'one-pr-required')
    pr = matches[0]
    observed({'number': pr['number'], 'url': pr['html_url'], 'headSha': pr['head']['sha']})
    require(pr['head']['ref'] == 'avm-deps/public-avm-pins' and pr['base']['ref'] == approval['defaultBranch'] and pr['base']['sha'] == approval['baseSha']
            and pr['head']['repo']['full_name'] == approval['repository']
            and pr['user']['login'] == approval['appLogin'] and pr.get('auto_merge') is None, 'pr-provenance')
    expected = {}
    for row in selected:
        if row['selected'] != row['version']:
            expected.setdefault(row['file'], []).append(row)
    files = client.get(prefix + '/pulls/' + str(pr['number']) + '/files?per_page=100')
    require(len(files) < 100 and {f['filename'] for f in files} == set(expected)
            and all(f['status'] == 'modified' for f in files), 'unexpected-pr-files')
    for name, changes in expected.items():
        content = (root / name).read_text(encoding='utf-8-sig')
        for row in sorted(changes, key=lambda x: x['start'], reverse=True):
            old = content[row['start']:row['end']]
            require(old == row['reference'], 'source-offset-drift')
            content = content[:row['start']] + old.rsplit(':', 1)[0] + ':' + row['selected'] + content[row['end']:]
        entry = client.get(prefix + '/contents/' + urllib.parse.quote(name, safe='/') + '?ref=' + pr['head']['sha'])
        require(entry['encoding'] == 'base64' and base64.b64decode(entry['content']).decode('utf-8-sig') == content, 'unexpected-pr-content')
    return {'number': pr['number'], 'url': pr['html_url'], 'headSha': pr['head']['sha'], 'ci': 'not-verified'}


def persist_receipt(path, value):
    # Persist before invoking any token-bearing writer; never clear on failure.
    temporary = path.with_suffix('.tmp')
    with open(temporary, 'w') as handle:
        json.dump(value, handle, indent=2)
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temporary, path)


def reconcile(client, approval, record, receipt):
    # One bounded read, never another writer invocation; absence is not proof of no writes.
    try:
        pulls = client.get('/repos/' + approval['repository'] + '/pulls?state=all&per_page=100&sort=created&direction=desc')
        record['observedPrs'] = [dict(number=p['number'], url=p['html_url'], headSha=p['head']['sha'])
                                 for p in pulls if p['head']['ref'].startswith('avm-deps/')]
        if len(record['observedPrs']) == 1:
            record['knownPr'] = record['observedPrs'][0]
        record['reconciliation'] = 'partial-page' if len(pulls) >= 100 else 'read-complete-not-write-proof'
    except Exception:
        record['reconciliation'] = 'read-failed'
    persist_receipt(receipt, record)


def run_proposal(client, approval, selected, root, directory, token, receipt, write=writer):
    expected = [dict(file=r['file'], reference=r['reference'], selected=r['selected'])
                for r in selected if r['version'] != r['selected']]
    require(sorted(expected, key=lambda x: json.dumps(x, sort_keys=True)) ==
            sorted(approval.get('expectedUpdates', []), key=lambda x: json.dumps(x, sort_keys=True)),
            'unreviewed-selection')
    remote_gate(client, approval)
    record = dict(writerStarted=True, writes='possible', stage='writer',
                  repository=approval['repository'], baseSha=approval['baseSha'], knownPr=None)
    persist_receipt(receipt, record)
    try:
        write(writer_config(approval, selected), token, directory)
        record['stage'] = 'verification'
        persist_receipt(receipt, record)
        def observed(pr):
            record['knownPr'] = pr
            persist_receipt(receipt, record)
        outcome = verify_pr(client, approval, selected, root, observed)
        record.update(stage='verified', knownPr=outcome)
        persist_receipt(receipt, record)
        return outcome
    except (Exception, KeyboardInterrupt):
        reconcile(client, approval, record, receipt)
        raise



def perform(mode, env, root, directory, lookup=report_lookup, github_factory=GitHub, write=writer, receipt=None):
    require(mode in ('report', 'propose'), 'unknown-mode')
    require(mode != 'propose' or PROPOSALS_QUALIFIED, 'proposal-not-qualified')
    event = json.loads(Path(env['GITHUB_EVENT_PATH']).read_text())
    require(env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch' and
            env.get('GITHUB_REPOSITORY') == event['repository']['full_name'] and
            env.get('GITHUB_REF') == 'refs/heads/' + event['repository']['default_branch'], 'manual-default-caller')
    sha = execute(['git', '-C', str(root), 'rev-parse', 'HEAD']).strip()
    require(sha == env.get('GITHUB_SHA'), 'source-event-sha')
    require(not execute(['git', '-C', str(root), 'status', '--porcelain', '--untracked-files=all']).strip(), 'dirty-source')
    requested = modules(env.get('INPUT_MODULES', ''))
    rows = scan(root, requested)
    approval = token = client = None
    if mode == 'propose':
        approvals = load_approvals(github_factory(''), env.get('INPUT_APPROVAL_SHA', ''), env.get('TOOL_REVISION', ''))
        approval, token = local_gate(env, event, approvals, root, sha, rows)
        client = github_factory(token)
        remote_gate(client, approval)
    selected = lookup(rows, directory)
    expected = [r for r in rows if r['status'] == 'checked']
    require(len(selected) == len(expected), 'result-count')
    for source, result in zip(expected, selected):
        require(all(result.get(k) == v for k, v in source.items()), 'result-identity')
        require(result['selected'].split('.')[:2] == source['version'].split('.')[:2] and
                int(result['selected'].split('.')[2]) >= int(source['version'].split('.')[2]), 'result-not-patch')
    outcome = 'not-requested'
    if mode == 'propose':
        if any(r['version'] != r['selected'] for r in selected):
            require(receipt is not None, 'receipt-required')
            outcome = run_proposal(client, approval, selected, root, directory, token, receipt, write)
        else:
            outcome = 'no-update'
    return dict(status='complete', mode=mode, sourceSha=sha, toolSha=env.get('TOOL_REVISION', 'local-test'), toolchain=PIN,
                toolFiles={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted((ROOT / 'src').glob('*')) if p.is_file()},
                requestedModules=requested, coverage=rows, results=selected, proposal=outcome,
                syntaxValidation='not-performed', coverageScope='lexical-module-declarations',
                coverageStatus='incomplete-without-syntax-validation',
                exclusions=['.bicepparam', 'imports are rejected', 'only stable patch updates'])


def main():
    mode = sys.argv[1] if len(sys.argv) == 2 else 'report'
    output = Path(os.environ['RUNNER_TEMP']) / ('avm-result-' + uuid.uuid4().hex)
    output.mkdir()
    failed = False
    receipt = output / 'possible-write.json'
    # Export the artifact directory before any operation, including image acquisition.
    persist_receipt(output / 'report.json', {'status': 'interrupted-or-running', 'mode': mode})
    with open(os.environ['GITHUB_OUTPUT'], 'a') as handle:
        handle.write('report=' + str(output) + '\n')
        handle.flush()
        os.fsync(handle.fileno())
    try:
        require(mode != 'propose' or PROPOSALS_QUALIFIED, 'proposal-not-qualified')
        with tempfile.TemporaryDirectory(prefix='public-avm-') as name:
            directory = Path(name).resolve()
            # Use an empty Docker credential store; never consume runner registry logins.
            docker_config = directory / 'docker-auth'
            docker_config.mkdir()
            os.environ['DOCKER_CONFIG'] = str(docker_config)
            execute(['docker', 'pull', PIN['image']])
            result = perform(mode, os.environ, Path(os.environ['GITHUB_WORKSPACE']).resolve(), directory, receipt=receipt)
    except (Exception, KeyboardInterrupt) as error:
        # Fixed categories only; exception text may include tokens or consumer data.
        reason = 'validation-failed' if isinstance(error, ValueError) else 'runtime-failed'
        if isinstance(error, ValueError) and str(error) in {
                'proposal-not-qualified', 'source-byte-format', 'unreviewed-selection',
                'gateway-not-ready', 'cleanup-failed', 'writer-cleanup-failed',
                'writer-warning-or-error', 'pr-provenance', 'unexpected-pr-content',
                'unexpected-pr-files', 'one-pr-required'}:
            reason = str(error)
        if isinstance(error, subprocess.CalledProcessError):
            reason = 'subprocess-failed'
        if isinstance(error, subprocess.TimeoutExpired):
            reason = 'subprocess-timeout'
        result, failed = {'status': 'failed', 'reason': reason}, True
    if receipt.exists():
        result['writeReceipt'] = json.loads(receipt.read_text())
    persist_receipt(output / 'report.json', result)
    with open(os.environ['GITHUB_STEP_SUMMARY'], 'a') as handle:
        handle.write('Public AVM dependency operation: ' + result['status'] + '. See normalized artifact.\n')
        if result.get('coverageStatus') == 'incomplete-without-syntax-validation':
            handle.write('Coverage is incomplete without Bicep syntax validation; results are a lexical inventory only.\n')
    return int(failed)


if __name__ == '__main__':
    def interrupted(*args):
        raise RuntimeError('interrupted')
    signal.signal(signal.SIGTERM, interrupted)
    signal.signal(signal.SIGINT, interrupted)
    sys.exit(main())
