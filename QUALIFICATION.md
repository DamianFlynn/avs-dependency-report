# One disposable proposal: review and run card

This is a **LOCAL, UNPUBLISHED enabling candidate**, not the published release.
The default mode remains report. Proposal entry is code-locked to exactly the
smoke repository and run attempt 1 before authentication or network work. The
real `consumers.json` is empty; no live approval or enrollment exists. Independent
review and explicit owner setup/publication authorization remain prerequisites.
The following is a future owner-operated run card, not authorization to execute it.

## Exact target and patch

Only `DamianFlynn/avs-dependency-report-smoke`, public, default branch `main`.
The baseline is `59c9f53c25caf094bcfa1e3499fed891ef09668c`. The saved report from
[run 49329657437](https://github.com/DamianFlynn/avs-dependency-report-smoke/actions/runs/49329657437)
selects one update, in `infra/synthetic/fixture.bicep`:

```diff
-module fixture 'br/public:avm/res/resources/resource-group:0.4.1' = {
+module fixture 'br/public:avm/res/resources/resource-group:0.4.4' = {
```

Every other byte must remain identical. No other module, minor/major update,
workflow, config, generated file, merge or deployment is allowed. The new
`expectedUpdates` approval field binds this exact selection before the writer;
a newer registry patch fails `unreviewed-selection` before writes instead of
silently broadening this run card. Existing report behavior is unchanged.

**Baseline is not the executable approval base.** It contains neither a proposal
caller nor PR CI. Installing those two files necessarily creates a new commit C.
Do not claim both the old SHA and real PR CI are possible without this change.
The owner must install the reviewed manual proposal example and
`examples/smoke-pr-check.yml`, then review the complete resulting tree and bind C.
This task does not change the consumer. The check compares Git bytes only; it
executes no Bicep, caller scripts, deployment, registry access or secret handling.
It is a `pull_request` check, never `pull_request_target`, and uses read permission.

## Prerequisites and immutable order

1. Independent exact-head review of this local candidate, including the host
   allowlist, receipt limitations, upstream permission inventory and base race.
   Review the code lock in this local single-consumer enabling candidate. Only
   after exact-head clearance may the owner separately authorize publication and
   the one hosted trial; no general consumer enabling is proposed.
2. Commit reviewed tool T; commit wrapper W pinning T; publish their existing
   immutable history only with owner authorization. Install the two reviewed
   consumer workflows to create C (C pins W). Record all workflow SHA-256 hashes,
   exact default-branch C, actor numeric ID and App bot login. Recheck every route,
   including repository rules, webhooks and external systems: no deployment.
3. Owner creates or selects a dedicated GitHub App only if none is suitable. The
   installation must select **only** `DamianFlynn/avs-dependency-report-smoke`;
   no AVS, source/tool repository, other consumer or organization access. Token
   scope is also exactly that one repository. Grants: Contents write, Pull
   requests write, Issues read, mandatory Metadata read. No Workflows, Actions,
   Checks, Administration, Secrets, Deployments or organization grants. Disable
   unnecessary webhook subscriptions. Owner records the App ID, installation ID,
   bot login, selected repository, grants and token expiration without exposing
   the token. No credential creation or token inspection occurred in this task.
4. Owner issues a short-lived installation token immediately before the single
   run, passes it only as the named `AVM_PROPOSAL_TOKEN` consumer secret, and
   revokes/removes it afterwards using their credential process. A suitable
   existing App avoids App creation but still requires owner issuance and scoped
   delivery. The runtime verifies installation repository count, not actual
   grants, expiry or App identity before writes; issuance evidence is essential.
   Post-write bot-login verification is not a substitute for issuance evidence.
5. Issue approval A *after* C on owner-controlled `approval-entries` in the public
   tool repository. Schema 1 binds toolSha=T and one consumer: repository above,
   defaultBranch=main, baseSha=C, exact actorIds, short expires timestamp,
   appLogin, modules `["avm/res/resources/resource-group"]`, permissionReview
   `contents:write,pull_requests:write,issues:read,metadata:read`, routeReview with
   all exact workflow hashes and only fixture path, and expectedUpdates:

   ```json
   [{"file":"infra/synthetic/fixture.bicep","reference":"br/public:avm/res/resources/resource-group:0.4.1","selected":"0.4.4"}]
   ```

   Record full 40-character lowercase T/W/C/A SHAs. No placeholders are valid
   approvals. Owner-exclusive authority branch control must be evidenced before
   issuance. Old ancestor approvals remain usable until expiry; removal of an
   entry alone does not revoke them.

## One run and acceptance

Freeze `main` at C and serialize all writers, including humans and other Apps,
through final verification. Before dispatch, read-only recheck C, no `avm-deps/` PR in any state (including closed/merged), no leftover `avm-deps/` branch or `refs/renovate/` ref, selected
repository/permissions, expiry and expected bot. Stop on any unknown or mismatch.
Choose `main` and dispatch the installed manual proposal workflow **once** with
`create_one_pr=true`, the exact modules JSON above and `approval_sha=A`.
The wrapper supplies `CREATE_ONE_AVM_PR`; it checks caller event/default branch,
checks out the event SHA with no credential persistence, and rechecks the remote
base immediately before writer launch. Never dispatch against a floating approval.

Observe that single run to completion. Require one open grouped PR with head
`avm-deps/public-avm-pins`, expected bot, base main/C, head repository exactly the caller,
no auto-merge, and the exact one-line diff above. Record PR number, URL and head
SHA; require the `Fixture-only AVM PR check / fixture` check succeeds on that head
and its run was caused by this PR. No CI success is inferred from artifact status.
Record unchanged default branch and absence of unexpected PRs, refs, files and
routes. Do not merge. No automatic rerun or automatic cleanup writes on failure. Upstream Renovate may internally retry HTTP requests; this is not a transaction or exactly-once API guarantee.

## Non-atomic race, egress and receipt limits

The default-branch checks are **not atomic** with Renovate clone/push/API calls.
The full pinned test moves the base after the final check: a PR is written before
verification fails. A freeze is an owner operational prerequisite, not a program
proof of atomicity. Any base drift or concurrent actor invalidates the run;
retain the possible-write receipt and reconcile read-only. General use remains
unqualified. One-group limits/concurrency are not a server-enforced one-PR quota.

The writer container has only an internal Docker network. A separate tokenless
CONNECT gateway permits exactly api.github.com:443, github.com:443 and
mcr.microsoft.com:443; report still permits only MCR. Both Git and Renovate use
that gateway. Credentials remain inside end-to-end TLS to upstream services.
This is a hostname/port restriction, **not an HTTP path/repository firewall**.
The fixed generated config, exact caller gates and single-repository App scope
supply the narrower repository restriction. Redirects to unlisted hosts fail.
Runner checkout, image acquisition, artifact upload and host-side read-only
GitHub validation are outside this container egress claim. Host API client uses
fixed api.github.com and rejects redirects. No whole-job network isolation claim.

Before any operation, the artifact directory and initial interrupted/running JSON
are published to GITHUB_OUTPUT. Before writer launch, an atomic fsynced receipt
records writes=possible. Writer exceptions, nonzero exits and verification
failures trigger one bounded read-only lookup of recent open **and closed** PRs;
known PRs are retained even when validation fails. A failed/partial lookup never
means no writes. The composite uses `exec python3` so signals to the launched bash PID reach
Python directly. Bash-entry SIGINT/SIGTERM tests stop the synthetic writer and
retain reconciled receipts; real hosted cancellation is still unproven. SIGKILL cannot
run handlers. GitHub cancellation can kill the runner or artifact upload, outputs
may not propagate from a failed composite, and a hard job timeout can interrupt
cleanup/reconciliation. Local receipt persistence is not guaranteed remote
artifact retention. Always reconcile independently if the run is not fully proven.

Read-only reconciliation (owner's normal read-only session; do not renew writer
credentials or retry the workflow): fetch the exact run/attempt/jobs/artifacts;
list **all pages** of open and closed PRs and identify every `avm-deps/` head;
read matching refs `heads/avm-deps/` and `renovate/`; read main commit; read each
candidate PR, files, head commit and checks. REST routes on the exact caller are:
`/actions/runs/RUN`, `/actions/runs/RUN/jobs`, `/actions/runs/RUN/artifacts`,
`/pulls?state=all&per_page=100&page=N`, `/git/matching-refs/heads/avm-deps/`,
`/git/matching-refs/renovate/`, `/commits/main`, `/pulls/NUMBER`,
`/pulls/NUMBER/files?per_page=100&page=N`, `/commits/HEAD/check-runs` and
`/commits/HEAD/status`. Compare exact bytes via `/contents/infra/synthetic/fixture.bicep?ref=HEAD`.
Record orphan branches/temporary refs even if no PR exists. Lack of a PR is never
proof of no writes. Owner decides any later cleanup in a separate authorization.
