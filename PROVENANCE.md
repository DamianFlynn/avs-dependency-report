# Provenance and license ledger

Created as a new directory and fresh git repository on 2026-12-14. No existing
private repository files, history, fixtures, parser, proxy, policy, documentation,
credentials or private service details were imported. All Python/JavaScript,
workflow glue and synthetic fixtures here were newly authored from the public
requirements and sources below. Prior exposure to other implementations means
this is not certified clean-room work. Review provenance and ownership before release.

The owner must explicitly accept the publication rights, proposed personal MIT
notice and public git author identity before publication. This implementation
does not establish those rights. The independent review and its synthetic test
harness were read for reproduction; no review harness or internal source was
vendored. The new fake service fixture is local test glue, not a GitHub emulator
or evidence of licensed access to another implementation.

| Material | Origin, version and treatment |
| --- | --- |
| Bicep declaration syntax/aliases | [Microsoft module documentation](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/modules) and [module aliases](https://learn.microsoft.com/en-us/azure/azure-resource-manager/bicep/bicep-config-modules). New narrow lexer, no upstream parser code vendored. |
| Renovate extraction/config behavior | [Public regex-manager docs](https://docs.renovatebot.com/modules/manager/regex/) and [self-hosted config](https://docs.renovatebot.com/self-hosted-configuration/), tested against the exact runtime below. New generated configuration, not an exported consumer policy. |
| Renovate runtime | Official `ghcr.io/renovatebot/renovate` image pinned by digest in `toolchain.json`; version 45.25.3 and source revision verified via public tag metadata and local image inspection. No registry query/pull was performed in this implementation task. Upstream is [AGPL-3.0-only](https://github.com/renovatebot/renovate/blob/4e0fccd35b1fb08422ce0742e925b8a389cf4fd2/license); it is executed unmodified, not relicensed or vendored. Container components have their own licenses. |
| GitHub platform API/permissions | Pinned public Renovate source linked in `PERMISSIONS.md`, and [GitHub installation-token docs](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app). No credentials or App creation code. |
| Checkout | `actions/checkout` v6.0.2, public tag resolved to `de0fac2e4500dabe0009e67214ff5f5447ce83dd`; [MIT](https://github.com/actions/checkout/blob/de0fac2e4500dabe0009e67214ff5f5447ce83dd/LICENSE). Referenced, not vendored. |
| Artifact upload | `actions/upload-artifact` v7.0.2, public tag resolved to `cf430e030ddbb5b0abf93d22962f4752f3646cd9`; [MIT](https://github.com/actions/upload-artifact/blob/cf430e030ddbb5b0abf93d22962f4752f3646cd9/LICENSE). Referenced, not vendored. |
| New glue and fixtures | MIT license proposed in this local draft for independently owned new work. Synthetic `owner/fixture`, fake tokens and reserved `.invalid` domains are not credentials or real consumer approvals. |

The Python host uses only standard-library modules. Node test dependencies such
as YAML/RE2 and the runtime datasource are loaded from the pinned Renovate image;
there is no new npm dependency tree. Third-party notices and corresponding source
obligations must be reviewed before modifying or redistributing upstream software;
this repository's MIT license does not override them. No internal repository's
root license was used as evidence of rights to export its additions.

The interpolation revision uses a newly authored recursive lexical scanner and
public synthetic cases checked against the locally installed Microsoft Bicep CLI
0.49.2 (`b34271ac51`). Compiler oracle tests use only local module stand-ins and
`--no-restore`. No compiler source or internal fixtures were copied; the compiler
is a test oracle, not vendored or a new runtime dependency.

`engine.mjs` imports Renovate's AGPL-3.0-only datasource, SemVer, logging, cache
and proxy modules into the same Node process. "Executed unmodified" does not
describe the whole integration; upstream source is not vendored and the image is
not redistributed here. The owner must resolve licensing implications of this
in-process integration before publication; this ledger is not legal advice.

On 2026-12-14, public GitHub tag API results and the pinned `action.yml` files
confirmed checkout v6.0.2 and upload-artifact v7.0.2 both declare Node 24.
GitHub's [Node 20 removal notice](https://github.blog/changelog/2026-09-23-node-20-is-no-longer-available-in-github-actions/)
motivated replacing the former Node 20 pins. Hosted runner execution remains
unproved; use current GitHub-hosted Ubuntu 24.04, not an unqualified self-hosted runner.
