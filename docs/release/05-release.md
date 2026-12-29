# Delivery recovery and release governance

[Design index](../v2/README.md) · [ADR-005 recovery](../v2/decisions/ADR-005.md#recoverable-delivery-and-publication) · [Migration and rollback](../plans/ROADMAP.md#migration-and-rollback)

## Target delivery protocol

![Recovering a delivery](../V2_delivery.png)

[Editable draw.io source](../v2/delivery.drawio) · [Full-size PNG](../V2_delivery.png)

The conditional sections show mutually exclusive outcomes. The application reserves the edition number and operation ID in PostgreSQL. A staged manifest binds the exact outputs. If a process dies after rename, compare the reserved directory, manifest and hashes before allocating another number. An existing mismatched edition remains untouched.

| Decision             | Required evidence                                                                                     | Who can authorize it                                                      |
| -------------------- | ----------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------- |
| Private edition      | Valid revisions, source integrity, applicable independent reviews, current policy and verified copies | Runtime under the permitted production scope                              |
| External publication | Exact media, cover, caption, destination, audience, schedule and current grant                        | Explicit user authorization or a separately enabled future standing grant |
| Software release     | Exact build, mandatory jobs, quality results, isolation, migration and rollback evidence              | Recorded maintainer decision                                              |

A lost publisher response is an unknown outcome. Reconcile with the destination using a stable operation reference. If the outcome cannot be established, hold the post. Never send it again just because a worker timed out.

The [R1 qualification procedure](R1_QUALIFICATION.md) separates the engineering result from phase acceptance. R6 requires an independent decision for the exact release build.

## Release rehearsal

1. Import a copy of synthetic legacy workspaces. Compare feedback, chosen beats, output hashes and historical approvals. No re-publication or inferred approvals.
2. Stop legacy writes for one test workspace. Apply the final delta, verify parity and switch to one execution owner.
3. Inject a worker interruption and a lost delivery acknowledgement. Confirm one verified receipt, no overwritten edition and no duplicate external effect.
4. Verify that compatible workers can resume with existing stores. Preserve revocations and deletions. Verify every retained object before enabling effects.
5. Record the tested build, measurements, failed or missing checks and rollback outcome. Block promotion if mandatory evidence is absent.

R3 proves the five [P0 safeguards](../plans/ROADMAP.md#implementation-priorities) on disposable media. R6 repeats them against the candidate build. R7 integrations remain disabled until separately qualified. All evidence is available through files, the existing skill or the CLI.
