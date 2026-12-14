"""Local approval and read-only GitHub gates before invoking the upstream writer."""
import datetime
import base64
import hashlib
import json
import re
import urllib.request
import urllib.parse
from pathlib import Path
from inventory import require

# LOCAL UNPUBLISHED enabling candidate, not the published/default release.
# Neither caller inputs nor an authority manifest can widen this build lock.
PROPOSALS_QUALIFIED = True
QUALIFIED_REPOSITORY = 'DamianFlynn/avs-dependency-report-smoke'
AUTHORITY = '/repos/DamianFlynn/avs-dependency-report'


def entry_gate(mode, env):
    require(mode in ('report', 'propose'), 'unknown-mode')
    if mode == 'propose':
        require(PROPOSALS_QUALIFIED, 'proposal-not-qualified')
        require(env.get('GITHUB_REPOSITORY') == QUALIFIED_REPOSITORY, 'proposal-repository-not-qualified')
        require(env.get('GITHUB_RUN_ATTEMPT') == '1', 'proposal-rerun-forbidden')


def installation_token_shape(token):
    # Opaque suffix: no JWT parsing, assumed length, signature or grant validation.
    # Exclude only characters unsafe for this ASCII HTTP-header transport.
    return (token.startswith('ghs_') and len(token) > 4 and
            all(0x21 <= ord(character) <= 0x7e for character in token))


def load_approvals(client, revision, tool_revision):
    """Immutable approval selected at dispatch; authority is the host approval branch."""
    require(bool(re.fullmatch(r'[0-9a-f]{40}', revision)), 'approval-full-sha')
    require(bool(re.fullmatch(r'[0-9a-f]{40}', tool_revision)), 'tool-full-sha')
    comparison = client.get(AUTHORITY + '/compare/' + revision + '...approval-entries')
    require(comparison.get('status') in ('ahead', 'identical') and
            comparison.get('merge_base_commit', {}).get('sha') == revision,
            'approval-not-authoritative')
    entry = client.get(AUTHORITY + '/contents/consumers.json?ref=' + revision)
    require(entry.get('encoding') == 'base64', 'approval-encoding')
    value = json.loads(base64.b64decode(entry['content'], validate=False))
    require(value.get('schema') == 1 and value.get('toolSha') == tool_revision,
            'approval-tool-binding')
    return value


def workflow_hashes(root):
    result = {}
    for path in sorted((root / '.github/workflows').glob('*')):
        require(path.is_file() and not path.is_symlink(), 'workflow-file')
        text = path.read_text()
        for use in re.findall(r'(?m)^\s*(?:-\s*)?uses:\s*(\S+)', text):
            require(use.startswith('./') or re.fullmatch(r'[^@]+@[0-9a-f]{40}', use), 'workflow-floating-use')
        result[path.relative_to(root).as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def local_gate(env, event, approvals, root, source_sha, rows):
    require(env.get('GITHUB_EVENT_NAME') == 'workflow_dispatch', 'manual-only')
    require(env.get('INPUT_CONFIRM') == 'CREATE_ONE_AVM_PR', 'proposal-confirmation')
    repo = env.get('GITHUB_REPOSITORY', '')
    require(re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repo), 'caller-repository')
    matches = [x for x in approvals['approved'] if x.get('repository') == repo]
    require(len(matches) == 1, 'consumer-not-approved')
    approval = matches[0]
    require(event['repository']['full_name'] == repo and not event['repository'].get('fork'), 'caller-event')
    branch = event['repository']['default_branch']
    require(branch == approval['defaultBranch'] and env.get('GITHUB_REF') == 'refs/heads/' + branch, 'default-branch-only')
    require(source_sha == env.get('GITHUB_SHA') == approval['baseSha'], 'unreviewed-base')
    require(env.get('GITHUB_ACTOR_ID') in approval['actorIds'], 'unapproved-actor')
    expiry = datetime.datetime.fromisoformat(approval['expires'].replace('Z', '+00:00'))
    require(expiry > datetime.datetime.now(datetime.timezone.utc), 'approval-expired')
    review = approval['routeReview']
    require(review['noDeployment'] is True and bool(review['reviewer']) and bool(review['evidence']), 'route-review-missing')
    require(workflow_hashes(root) == review['workflowHashes'], 'workflow-route-drift')
    require(approval.get('permissionReview') == 'contents:write,pull_requests:write,issues:read,metadata:read', 'permission-review-missing')
    checked = [r for r in rows if r['status'] == 'checked']
    require(all(r['file'] in review['paths'] and r['module'] in approval['modules'] for r in checked), 'unapproved-change-scope')
    token = env.get('PROPOSAL_TOKEN', '')
    require(installation_token_shape(token), 'installation-token-required')
    return approval, token


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise ValueError('github-redirect-denied')


class GitHub:
    def __init__(self, token):
        self.token = token

    def get(self, route):
        require(route.startswith('/') and '\\' not in route, 'github-route')
        headers = {'Accept': 'application/vnd.github+json',
                   'X-GitHub-Api-Version': '2022-11-28', 'User-Agent': 'avs-dependency-report'}
        if self.token:
            headers['Authorization'] = 'Bearer ' + self.token
        request = urllib.request.Request('https://api.github.com' + route, headers=headers)
        with urllib.request.build_opener(NoRedirect).open(request, timeout=30) as response:
            return json.load(response)


def remote_gate(client, approval):
    repo = approval['repository']
    scope = client.get('/installation/repositories?per_page=100')
    require(scope['total_count'] == 1 and len(scope['repositories']) == 1 and
            scope['repositories'][0]['full_name'] == repo, 'token-repository-scope')
    metadata = client.get('/repos/' + repo)
    require(not metadata.get('archived') and not metadata.get('fork') and
            metadata['default_branch'] == approval['defaultBranch'], 'remote-repository')
    branch = urllib.parse.quote(approval['defaultBranch'], safe='')
    head = client.get('/repos/' + repo + '/commits/' + branch)
    require(head['sha'] == approval['baseSha'], 'remote-base-drift')
    pulls = client.get('/repos/' + repo + '/pulls?state=open&per_page=100')
    require(len(pulls) < 100 and not any(p['head']['ref'].startswith('avm-deps/') for p in pulls), 'proposal-already-open')


def writer_config(approval, selected):
    changes = [r for r in selected if r['selected'] != r['version']]
    require(changes, 'no-updates')
    managers, rules = [], []
    for row in changes:
        # Match only a unique lexical declaration independently inventoried from the approved SHA.
        marker = ':' + row['version'] + "'"
        require(row['match'].endswith(marker), 'invalid-match-record')
        expression = re.escape(row['match'][:-len(marker)] + ':') + r'(?<currentValue>\d+\.\d+\.\d+)' + "'"
        managers.append({'customType': 'regex', 'managerFilePatterns': ['/^' + re.escape(row['file']) + '$/'],
                         'matchStrings': [expression], 'depNameTemplate': row['module'],
                         'packageNameTemplate': 'mcr.microsoft.com/bicep/' + row['module'],
                         'datasourceTemplate': 'docker', 'versioningTemplate': 'semver'})
        rules.append({'matchPackageNames': ['mcr.microsoft.com/bicep/' + row['module']],
                      'matchCurrentValue': row['version'], 'allowedVersions': row['selected']})
    return dict(platform='github', endpoint='https://api.github.com/', repositories=[approval['repository']],
                autodiscover=False, onboarding=False, requireConfig='ignored', inheritConfig=False,
                allowScripts=False, allowedCommands=[], exposeAllEnv=False, detectHostRulesFromEnv=False,
                persistRepoData=False, repositoryCache='disabled', baseDir='/tmp/renovate',
                cacheDir='/tmp/cache', binarySource='global', gitNoVerify=['commit', 'push'],
                force=dict(enabledManagers=['custom.regex'], customManagers=managers, packageRules=rules,
                           baseBranchPatterns=[approval['defaultBranch']], dependencyDashboard={'enabled': False},
                           configMigration=False, vulnerabilityAlerts={'enabled': False},
                           osvVulnerabilityAlerts=False, automerge=False, platformAutomerge=False,
                           labels=[], assignees=[], reviewers=[], fetchChangeLogs='off',
                           prConcurrentLimit=1, branchConcurrentLimit=1, prHourlyLimit=1,
                           branchPrefix='avm-deps/', branchTopic='pins', groupName='Public AVM pins',
                           separateMajorMinor=False, separateMinorPatch=False, separateMultipleMajor=False,
                           rangeStrategy='replace', rebaseWhen='never', prCreation='immediate',
                           prCommitsPerRunLimit=1, suppressNotifications=['configErrorIssue']),
                hostRules=[{'hostType': 'docker', 'enabled': False},
                           {'hostType': 'docker', 'matchHost': 'mcr.microsoft.com', 'enabled': True}])
