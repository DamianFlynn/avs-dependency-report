# Public AVM dependency report and proposals

**LOCAL, UNPUBLISHED single-consumer enabling candidate.** The published release
and the separately reviewed disabled branch are unchanged. Report remains the
default mode. This build permits entry to proposal qualification only for the
exact repository `DamianFlynn/avs-dependency-report-smoke` and run attempt 1,
before authentication or network access. No input or authority manifest can widen
that code lock. The real approval ledger is empty: no live consumer is enrolled.
The earlier published report succeeded; this candidate has only local fake-service
evidence and requires independent review before any publication or hosted trial.

## Interface

Use the report reusable workflow by its reviewed full commit SHA. Its sole input,
`modules`, is a nonempty JSON array of exact paths, for example
`["avm/res/storage/storage-account"]`. Only manual execution on the caller's
default branch is accepted. Checkout is the caller event SHA with credential
persistence disabled; tools resolve from the remote action installation.
Workflow and job permissions are `contents: read`; report declares no secrets.

Manual caller examples: [report](examples/report-caller.yml) and
[explicit proposal](examples/proposal-caller.yml). Their wrapper SHA
`f2597594c131958076f6bc5fc3a41d25bed54f32` and action SHA
`8b0e491cbe0a349f54a9ccd4f2185fdffb77a53d` are real local commits, **not available
on GitHub yet**. Publishing all ancestors unchanged preserves these pins; a
history rewrite requires new reviewed reachable full SHAs. Installing the example alone cannot authorize proposals: an immutable owner approval and scoped installation token are still required.

The intended public host can serve public, internal and private callers if their
Actions policies permit all referenced workflows/actions. No internal/shared-host
access or consumer repository credentials are needed to download public tooling.
Report remains portable across callers. This proposal candidate is restricted to
the smoke repository, which still needs its own approval and correctly scoped token.

The report inventories `.bicep` files, validates the requested public modules,
uses Renovate's actual Docker datasource and SemVer implementation in an immutable
official image, and emits normalized JSON plus a job summary. It requires the
current version to appear in the returned tags and selects only stable patches
within the current major/minor. Missing tags, malformed results, errors and
incomplete per-reference results fail the operation. This is a new bounded
adapter, not a claim that the full Renovate local CLI has run.

Supported syntax is an unambiguous single-line `module` declaration with a stable
`x.y.z` pin using `br/public:avm/...` or
`br:mcr.microsoft.com/bicep/avm/...`. Child module paths are supported. Comments
and string literals are lexed separately. Ordinary and dollar-prefixed multiline
interpolation support nested strings, expressions, comments and balanced delimiters.
The number of leading dollars sets the interpolation delimiter: `$$'''...'''`
treats `${` as literal text and `$${...}` as interpolation. Prefixes over 64
dollars fail explicitly.
Multiline closing runs consume extra quotes as literal content before the final
three closing quotes. Malformed string/interpolation boundaries, excessive nesting,
CRLF/CR line endings and UTF-8 BOMs are rejected before lookup or writing;
this bounded lexer never silently normalizes source bytes. Imports, dynamic module references, ambiguous
duplicate declarations and unsupported public pins fail rather than disappearing.
Nearest `bicepconfig.json` must be strict JSON; an explicit public alias must name
exactly `mcr.microsoft.com` and `bicep`. JSONC is not implemented. Local references
are checked for path escape, not compiled; private/other external references and
non-allowlisted public references appear as excluded coverage and are not looked
up. `.bicepparam` is excluded. No Azure resource validation is claimed.

Coverage is lexical module inventory, not Bicep compilation or type checking.
Expression bodies are skipped with balanced delimiters, not semantically parsed;
invalid expressions that have valid lexical boundaries can still be inventoried.
Results explicitly carry `syntaxValidation: not-performed` and
`coverageStatus: incomplete-without-syntax-validation`. A `complete` operation
means all inventoried pins were looked up, not a compiler-validated claim of whole
repository coverage. This never establishes that a caller's Bicep will compile.
Tests compare public
synthetic string forms and malformed boundaries to a local Bicep compiler when
available, using local module stand-ins and `--no-restore` (no registry access).

The lookup container has only an internal Docker network and an MCR-only CONNECT
gateway; it receives generated inventory, not caller source, `.git`, home,
credentials or Docker socket. Image acquisition uses a fresh empty Docker auth
directory. Containers run without capabilities, read-only, with bounded tmpfs.
Named containers/networks are removed on normal errors and catchable termination;
host/daemon failure or SIGKILL can prevent cleanup. Use ephemeral hosted Linux
runners. Reports include source SHA, action SHA, tool hashes, image digest,
coverage and selections, and can disclose source paths/reference strings.
Artifacts expire after three days. Failed results contain no raw process output.

## Proposal is a separate authority boundary

The locally locked proposal interface requires an explicit full `approval-sha`,
`confirm: CREATE_ONE_AVM_PR` and
the explicitly named `proposal_token` secret. It never creates an App, private key
or token, and never uses `secrets: inherit`. The owner must supply a short-lived
App installation token for exactly one approved caller; a PAT is rejected.
The ordinary `GITHUB_TOKEN` still has contents-read permission only.

The qualification implementation loads an immutable approval from the fixed
personal host's separately controlled `approval-entries` branch (see
[approval ordering](APPROVALS.md)); the caller cannot supply a ledger or authority
repository. The approval binds the exact tool SHA. It then requires an approval
matching the caller repository, default branch, exact source/event SHA, actor ID,
expiry, allowed module/file scope and reviewed workflow hashes. A route reviewer
must evaluate the **entire expected diff** against push/PR/PR-target workflows,
reusable workflows, bot conditions and downstream deployment paths. Workflow
hashing is drift detection, not a semantic safety proof. No free-form target repo,
endpoint, command, config, branch or registry input exists.

Read-only GitHub checks require `/installation/repositories` to return exactly
the caller, confirm its current default-branch SHA, and refuse an existing
`avm-deps/` PR. Checks repeat immediately before the writer starts. The writer
uses the real Renovate GitHub platform, ignores consumer Renovate configuration,
disables scripts, hooks, onboarding, config migration, dashboards, labels,
vulnerability PRs and automerge, and limits itself to exact selected patch versions
in one group/branch with concurrent/rate limits of one. No approval or merge-rule
bypass is requested. The generated PR may trigger caller CI; no deployment step
exists in this tool, and route approval must exclude unintended downstream deploys.

After the writer returns, read-only verification requires exactly one bot PR,
the approved base and expected App login, no automerge, exactly the changed files,
and byte-for-byte expected version replacements. Unexpected changes fail the
operation; **a failure after writer launch does not prove no writes occurred**.
An atomic, flushed receipt is persisted before writer invocation with `writerStarted: true`,
`writes: possible`, repository, base SHA and stage. It survives nonzero exit,
timeout and post-write verification failure; a discovered PR is recorded before
its provenance checks. Writer failures also attempt a bounded read-only lookup of open and closed PRs. The artifact directory is exported before work begins; SIGINT/SIGTERM handling retains local evidence, but hard cancellation can still prevent upload. The final JSON embeds the receipt when finalization runs.
There is no automatic rollback. Repeating while its PR is open is refused rather
than creating another PR. CI results and human approval remain independent gates.

See [permissions and limitations](PERMISSIONS.md),
[consumer approval schema](examples/consumer-approval.json), and
[hosted acceptance plan](ACCEPTANCE.md). The example approval is synthetic and is
not loaded by the tool. A reviewed approval follows the existing tool, wrapper and
caller commits; its full SHA is supplied at manual dispatch without changing
those commits. Visibility alone never grants proposal authority.

## Local checks

Requires Python 3 and Docker with the `toolchain.json` image already present:

```sh
python3 -B tests/offline.py
python3 -B tests/integration.py
```

The test runners never pull an image. Unit containers use `--network=none`;
integration services use an internal Docker network with synthetic TLS and fake
GitHub/MCR endpoints. The report engine runs through the actual gateway, and the
full pinned writer CLI executes real local git operations. Tests cover
the lexer, aliases, allowlist and unsafe inputs, empty approval, actor/ref/SHA and
route gates, single-repo token scope, result identity, no-write report behavior,
cleanup, secret placement, generated config validation, actual native RE2,
actual Docker datasource with mocked HTTP, and actual GitHub platform PR creation
with mocked API and a synthetic local git remote, exact two-line patches, repeat
refusal, MCR denial, nonzero-after-write receipts and the unresolved base race.
No test creates a live PR or proves real token permissions.

This is independently authored glue based on public sources; see
[provenance and licenses](PROVENANCE.md). It is not a formal clean-room claim.

See the [one-PR qualification run card](QUALIFICATION.md) for the exact disposable
fixture patch, proposed CI, owner operations, network boundary and read-only
reconciliation after any failure. Proposal selections must match approval
`expectedUpdates` before the writer starts. The writer now uses an internal
network with a tokenless gateway limited to GitHub API/git and public MCR TLS
hosts; this is a host restriction, not a path firewall or whole-job egress claim.
