"""Run local tests and actual pinned tools without network or registry acquisition."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
from inventory import scan
from proposal import writer_config


def run(args):
    subprocess.run(args, cwd=ROOT, check=True)


run([sys.executable, '-B', '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_*.py', '-v'])
with tempfile.TemporaryDirectory() as name:
    fixture = Path(name).resolve()
    (fixture / 'nested').mkdir()
    source = "module data 'br/public:avm/res/storage/storage-account:0.31.0' = {}\n"
    (fixture / 'nested/sample.bicep').write_text(source)
    rows = scan(fixture, ['avm/res/storage/storage-account'])
    (fixture / 'source.bicep').write_text(source)
    (fixture / 'inventory.json').write_text(json.dumps(rows))
    (fixture / 'writer.json').write_text(json.dumps(writer_config(
        {'repository':'owner/fixture','defaultBranch':'trunk'}, [dict(rows[0],selected='0.31.2')])) )
    fixture.chmod(0o755)
    for path in fixture.rglob('*'):
        path.chmod(0o755 if path.is_dir() else 0o444)
    image = json.loads((ROOT / 'toolchain.json').read_text())['image']
    run(['docker', 'run', '--rm', '--pull=never', '--network=none', '--read-only',
         '--cap-drop=ALL', '--security-opt=no-new-privileges', '--user=12021:12021',
         '--tmpfs=/tmp:rw,nosuid,nodev,size=512m', '--mount', f'type=bind,source={ROOT},target=/tool,readonly',
         '--mount', f'type=bind,source={fixture},target=/fixtures,readonly',
         '--entrypoint=/usr/local/renovate/node', image, '--test', '/tool/tests/upstream.test.mjs', '/tool/tests/proxy.test.mjs', '/tool/tests/workflows.test.mjs'])
