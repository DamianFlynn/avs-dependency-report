# Acyclic approval authority (local unpublished smoke-only candidate)

The immutable dependency order is tool T → wrapper W → caller base C → approval A.
T contains code but no consumer base approval. W pins T; C pins W. Only after C
exists does an owner review its complete diff routes and issue A, containing
`schema: 1`, `toolSha: T` and the `approved` entries. Each entry binds C, the exact
caller, default branch, actor IDs, expiry, modules, file paths, exact expectedUpdates and workflow hashes.
The manual dispatch input carries A's full 40-character lowercase SHA. It is not
embedded in C. No existing commit needs its own future identity.

`load_approvals` has a fixed authority repository: DamianFlynn/avs-dependency-report.
It checks the GitHub compare result proves A is an ancestor of (or identical to)
that repository's `approval-entries` branch, then reads `consumers.json` at A,
never at the mutable branch. The manifest must bind the running action's full SHA
T. Caller-controlled repositories, forks, tags, shortened SHAs, divergent commits
and different tool releases cannot supply approvals. No source file from the
caller is used as approval authority. API access for this public manifest uses
no proposal token; subsequent caller checks use the scoped installation token.

This depends on owner-exclusive control and review of the authority branch and
its history. Before activation, prove that callers cannot push or merge into it,
and record its protection and reviewer policy. Merely merging a caller-supplied
manifest without review is not approval. An ancestor approval remains usable
until expiry (and only for its exact base/tool/actor); this is not an immediate
revocation service. Do not retain long-lived approvals or rewrite authority
history casually. No such branch or real approval has been created by this task.

`tests/test_revision.py` creates real local git objects in order, exercises the
same resolver against a read-only git-backed mock of the two GitHub endpoints,
and rejects floating identities, a different tool and divergent authority. The
local candidate entry point rejects every repository except the hard-coded smoke
repository before manifest fetch, and rejects run attempts other than 1. Its
real ledger is empty. Publication and hosted acceptance require exact-head review
and the chain above; an environment override cannot broaden the build lock.
