# One approved real PR: future acceptance, not authorization

Report publication review is separate from live proposal qualification. Both need
exact-head review and owner rights/license/author-email acceptance; report also
needs a hosted cross-repository trial after separately authorized publication.
The live proposal entry point is currently build-disabled, even with an approval
and token. No live write should be attempted using this release.

Candidate disposable consumer: `DamianFlynn/avs-dependency-report-test`, containing
only independently authored synthetic public module references and nondeployment
validation CI. Nothing here creates that repository or changes a consumer.

1. Review the exact tool commit and provenance, then separately authorize public
   repository creation/publication. Pin both reusable workflows and their action
   to existing reviewed commits; the example SHAs are local until published.
2. Verify caller Actions policy and publish a manual report caller. Report must
   run on its own default-branch event SHA, resolve tooling from the personal
   action repository, fetch only public data, and produce complete normalized
   results. Compare branch/PR/head state before/after; no App token may be supplied
   and no source, branch, issue or PR may be created. Also exercise failure cases.
3. Before any real proposal, review all files in the anticipated version-only diff
   and every workflow route they activate (`push`, `pull_request`,
   `pull_request_target`, downstream reusable calls and actor conditions).
   Ensure ordinary CI runs and no unapproved deployment/privileged workflow runs.
   Freeze the base for the controlled trial, record workflow hashes, paths,
   modules, actor IDs and expiry in an immutable owner-issued approval following
   the acyclic release order in `APPROVALS.md`. Confirm exclusive authority-branch
   control, exact tool binding and select the approval SHA at dispatch.
4. Separately authorize the owner to provision a dedicated App installed only on
   that repository, with the reviewed narrow grants. Record issuance/permission
   evidence and issue a short-lived installation token. Do not grant bypass,
   automerge or deployment authority. Qualification must resolve the gaps in
   `PERMISSIONS.md` before approving general consumer use.
5. Dispatch the explicitly named manual proposal caller with confirmation and
   only the named installation-token secret. Verify exactly one grouped public
   AVM patch-pin PR, expected bot/base/head, exact content and no extra files or
   commits. Capture run ID/attempt, tool/source/image SHAs, PR URL, diff and API
   evidence without credentials. Review Git data API writes and temporary
   `refs/renovate/branches/...` refs as well as the final branch and PR.
   A failure may leave a branch/PR; inspect the persisted possible-write receipt,
   known PR and remote state manually. Never interpret a failed job as no writes.
6. Observe normal PR CI on the exact head and preserved human approval/branch
   protections. No merge or deploy is part of this test. Repeat while the PR is
   open and verify the gate refuses a second write. Revoke the token; cleanup or
   merge requires separate owner authorization.

Success is one real verified proposal plus no-write report evidence, not just
exit zero or a mocked POST. Public availability alone does not approve any caller.
