# Pinned upstream permission evidence and remaining limits

**This local unpublished candidate is code-locked to the single smoke repository;
the published writer remains disabled.** Report readiness can be reviewed
separately; publication does not activate writes or qualify these permissions.

Renovate **45.25.3**, source
[`4e0fccd35b1fb08422ce0742e925b8a389cf4fd2`](https://github.com/renovatebot/renovate/tree/4e0fccd35b1fb08422ce0742e925b8a389cf4fd2),
is the sole qualified local tool version. Public tag metadata and the cached
official image's version/license were checked independently on 2026-12-14.

| Permission | Basis for this reduced proposal profile |
| --- | --- |
| Contents: write | Git branch/commit push for the selected caller; never default-branch pushes by design. GitHub does not provide path-scoped Contents permission, so the token itself cannot enforce Bicep-only writes. |
| Pull requests: write | Upstream `createPr` posts to the selected repository's `/pulls`; a pinned-runtime mock verifies one POST with the intended base/head and no optional label/milestone/automerge request. |
| Issues: read | Pinned `initRepo` unconditionally queries recent issues in `repoInfoQuery`, even with dashboards disabled. The pinned-runtime test asserts this query. No issue-write permission is requested. |
| Metadata: read | Required repository metadata and token repository-scope checks. |

Sources: pinned [GitHub implementation](https://github.com/renovatebot/renovate/blob/4e0fccd35b1fb08422ce0742e925b8a389cf4fd2/lib/modules/platform/github/index.ts),
[GraphQL queries](https://github.com/renovatebot/renovate/blob/4e0fccd35b1fb08422ce0742e925b8a389cf4fd2/lib/modules/platform/github/graphql.ts)
and [upstream permission guidance](https://github.com/renovatebot/renovate/blob/4e0fccd35b1fb08422ce0742e925b8a389cf4fd2/lib/modules/platform/github/readme.md).
The upstream general-purpose permission list is broader than this profile.
Schema tests also established that this release uses an object for
`dependencyDashboard` and an array for `gitNoVerify`.

**This is source-derived local evidence, not live proof that these four grants
are sufficient for every GitHub repository.** The full authenticated CLI may read
checks/statuses, branch rules or vulnerability metadata. Before approving a real
consumer, qualify the exact token profile on a disposable caller. If additional
read access is needed, document the failing endpoint and review a narrow change;
never silently add write, Administration-write, Workflows-write, merge-queue or
organization permissions. No token or App was created for these tests.

`permissionReview` in the trusted approval ledger records an owner's review; it
is not runtime introspection of a token's exact grants. Runtime validates that
the token is accepted by the installation-repositories API and exposes only the
selected repository. Token expiry, App identity and actual granted permission
evidence must be confirmed by the owner at issuance; final PR verification checks
the expected bot login. A token with extra permissions is not automatically
detected. Do not approve a consumer without issuance evidence.

Other qualification limits:

- The tests run the full pinned CLI against fake GitHub/MCR and real local git
  smart HTTP on an internal Docker network. They prove the exact synthetic patch,
  not real GitHub permission sufficiency or live service behavior.
- Upstream also pushes and removes a temporary `refs/renovate/branches/...` ref.
  Review that write in addition to the final branch, Git data API writes and PR.
- Report lookup egress is network-restricted to MCR. Proposal needs GitHub API/git
  access through a separate tokenless CONNECT gateway, with the writer on an
  internal-only network. Its exact TLS hosts are api.github.com, github.com and
  mcr.microsoft.com. This restricts hosts/ports, not HTTP paths or repository
  permissions. Consumer config is ignored; see QUALIFICATION.md for boundaries.
- The writer clones the default branch. The pre-launch SHA check is not atomic
  with that clone: another actor can move the branch after the check. Post-write
  validation detects base/content drift but cannot undo a write. Qualify on a
  controlled disposable repo first; production readiness needs review of this race.
- One-group configuration, preexisting-PR refusal, workflow concurrency and limits
  bound the intended behavior. They are not a GitHub-side quota against another
  actor concurrently using the same App. Use a dedicated App/token and serialize.
- The owner reported hosted report success in run 49329657437; the saved artifact
  selects the resource-group patch 0.4.1 to 0.4.4. No live proposal is qualified.
  Local mocks do not prove App grants, ordinary PR CI, approval enforcement or
  absence of downstream deployments.

GitHub documents exceptions to ordinary `GITHUB_TOKEN` event suppression,
including approval-required PR runs. Use an installation token and observe the
actual PR CI rather than assuming ordinary token-created events behave normally:
[GitHub token events](https://docs.github.com/en/actions/concepts/security/github_token).

## Additional qualification evidence

The full unmodified pinned CLI now runs inside the actual restricted writer
network through the actual gateway to synthetic TLS GitHub/git/MCR services.
The fixture records every request and rejects unimplemented write routes. The
recorded write surface is Git smart HTTP receive-pack, Git trees/commits/refs,
and one Pull requests POST; GraphQL POST is a read operation. The same CLI makes
an Issues field read. Denying that field with a synthetic GraphQL FORBIDDEN error
fails the operation without creating a PR; a conservative possible-write receipt
is still retained. This demonstrates the dependency on Issues read, **not** a
claim that the fake server validates actual GitHub App grants. No real token was
used. Unit tests also invoke the pinned platform initRepo/createPr directly.

GitHub's actual permission enforcement, App-token identity/expiry and any extra
endpoint needed in the public smoke repository remain acceptance evidence. On
any denied endpoint, stop and reconcile; do not broaden permissions or rerun.
Checks/Actions reads used later by the owner for acceptance need not be granted
to the writer App. Owner issuance requirements and exact run/reconciliation
steps are in [QUALIFICATION.md](QUALIFICATION.md).

## Current installation-token format

Checked against public GitHub guidance for this local candidate. GitHub completed
the stateless installation-token rollout in October 2026: the documented format
is `ghs_APPID_JWT`, with variable length. GitHub instructs clients to treat the
suffix as opaque and not validate its JWT. See the [April migration guidance](https://github.blog/changelog/2026-04-24-notice-about-upcoming-new-format-for-github-app-installation-tokens/)
and [October rollout notice](https://github.blog/changelog/2026-10-02-stateless-github-app-installation-tokens-rolled-out/).

The local guard accepts a nonempty `ghs_` suffix without fixed length or JWT/charset
pattern assumptions. Only non-ASCII, whitespace and control characters are rejected
for HTTP-header transport safety. Synthetic legacy and long stateless-shaped
fixtures include underscores, dots and hyphens; the full pinned CLI is exercised
with the latter. No token is minted, read, decoded, verified or logged by these
tests as a real credential. Shape is not authentication: ordinary GITHUB_TOKEN
shares this prefix, and owner issuance evidence plus installation repository
scope checks are still necessary. The pinned Renovate runtime recognizes `ghs_`
by prefix; no real App permission sufficiency is claimed.
