# One approved real PR: future acceptance, not authorization

The current executable run-card specification is [QUALIFICATION.md](QUALIFICATION.md).
It targets only `DamianFlynn/avs-dependency-report-smoke`, starting from the
existing fixture baseline, and defines the exact one-line 0.4.1 to 0.4.4 patch.
The published writer remains build-disabled. This local unpublished candidate
locks proposal entry to the smoke repository and run attempt 1; real approvals remain empty.

Hosted report 49329657437 is report evidence only. A real proposal still needs
independent review, an owner-authorized single-consumer enabling release, the
acyclic T → W → C → A chain, reviewed fixture-only PR CI and an owner-issued
single-repository installation token with documented narrow grants. Installing
the consumer workflows changes the approved base; the old fixture SHA cannot
serve as C after that installation.

Acceptance is one real grouped PR with the exact fixture diff, expected bot and
base/head, successful ordinary PR CI on that head, unchanged default branch,
no auto-merge and no deployment. Observe the one dispatch only. Never rerun it
or perform an extra live repeat test: repeat refusal is covered by local mocks.
Failure/cancellation requires the run card's read-only reconciliation, including
temporary refs, even if no artifact or PR exists. Cleanup is a separate owner
operation. No merge is part of this test.
