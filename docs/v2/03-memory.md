# Governed memory and authorization

[Design index](README.md) · [ADR-003 controls](decisions/ADR-003.md#3-bounded-autonomy) · [ADR-004 ownership matrix](decisions/ADR-004.md#persistence-ownership-matrix)

## Target record relationships

![Logical data relationships and cardinalities](../V2_erd.png)

[Editable draw.io source](erd.drawio) · [Full-size PNG](../V2_erd.png)

An Experience can contain many Events. Each Source Snapshot freezes its asset versions. Adding a phone clip creates a new snapshot. Correcting a day label need not create another Experience. The two artifact-input relationships represent the parent and child of one lineage edge. No artifact can be its own ancestor.

## Example correction

![Correction and selective invalidation](../V2_memory.png)

[Editable draw.io source](memory.drawio) · [Full-size PNG](../V2_memory.png)

Suppose the editor verifies that an utterance in a clip refers to the following day. The correction cites the source digest and interval. In one transaction the service records a new revision, supersedes the old claim and marks dependent retrieval projections stale. A later background job refreshes those projections. While it runs, old results remain excluded.

| Step              | Authority and check                                                                                | On failure                                                              |
| ----------------- | -------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------- |
| Read evidence     | Governed repository checks principal, tenant, purpose and specific asset revision.                 | Deny access before exposing candidates or search counts.                |
| Submit correction | Experience service verifies expected parent and evidence.                                          | A concurrent revision requires reconciliation. Preserve both proposals. |
| Replan            | Executive Producer selects supported beats. Python validates the catalog, policy and plan digests. | Hold references to superseded intervals.                                |
| Reuse             | Workers verify input hashes and model versions for each dependency.                                | Regenerate only affected derivatives.                                   |
| Release           | Runtime checks current consent, policy, QA and receipt scope.                                      | Invalidate prior release eligibility for the changed projection.        |

Personal preferences never grant capabilities. Transcripts, OCR and metadata cannot change budgets or select a destination. Withdrawing permission stops future access. Authorized deletion also propagates to managed projections, derived media, cache versions and migration exclusions under the retention policy.

**Verification.** Use two synthetic tenants with identical file bytes. Confirm that correcting a caption in one tenant affects neither the other tenant's search results nor unrelated visuals. Verify that a software rollback does not revive an erased record. See the [workspace migration procedure](decisions/ADR-004.md#migration-from-existing-workspaces).
