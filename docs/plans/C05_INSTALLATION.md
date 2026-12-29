# C05 · Private installation and recovery

> Planning record. For what runs today, see the [private studio architecture](../v2/README.md).

[Accepted decisions](R1_LOCAL_FOUNDATIONS.md#accepted-staging-decisions) · [Implementation plan](R1_IMPLEMENTATION_PLAN.md)

The native launcher owns the per-user layout, exclusive writer lock, journal, staging and recovery. C05 stops at a sealed candidate. Only the trusted coordinator may receive the inherited descriptor. C12 owns activation, C14 connects the skill and CLI, and C15 checks rollback compatibility. No service starts during staging. Linux execution remains unverified.

## First run and repeat use

![Staging under a single lock](../V2_r1_staging.png)

[Editable staging source](../v2/r1_staging.drawio) · [Build and test](../../bootstrap/README.md)

1. The native [layout](../../bootstrap/internal/installation/layout_darwin.go) derives `~/Library/Application Support/MemoryCurator` from the current user's home. Validate ownership and each directory component. Create missing private directories with owner-only access. Never change system installations, media folders or existing project workspaces.
2. Call `Open` and `Cache`, then supply the open acquisition directory to C04. Keep both roots open. C04 releases its cache lock before returning. Pass a new acquisition result to [Stage](../../bootstrap/internal/installation/installer_darwin.go). Healthy reuse bypasses staging. Release the installation lock before any new acquisition.
3. Under the ten-second installation lock deadline, recheck the journal, open the digest-named package without following links and verify the original manifest and descriptor contents again. The launcher grants no authority to a caller-supplied digest alone. The version 2 [manifest](../../bootstrap/internal/acquisition/manifest.go) authenticates file size, mode and SHA-256. Version 1 development fixtures must be regenerated.
4. Check available space for the expanded candidate plus a provisional 256 MiB margin. Current cache and runtime files already consume space. C11 owns resource budgeting. A free-space check cannot guarantee that another process will leave space available.
5. Extract through [directory-scoped handles](../../bootstrap/internal/installation/generation_darwin.go) into a private operation directory. Require exclusive file creation, exact inventory and matching bytes. The generation marker binds installation, candidate, manifest and package identities. Validate the unpacked tree separately. Files become owner-readable or owner-readable and executable. Never dispatch candidate application code.
6. Seal child directories. macOS requires the top directory to remain writable during a change of parent. Use a same-filesystem exclusive rename, sync both parents, revalidate and seal the top directory before committing `staged`. Repeated staging of the same candidate rechecks content and returns the existing revision. A different manifest requires a reviewed transition.
7. Close the session or hand its lock to the trusted coordinator. The [Go handoff](../../bootstrap/internal/installation/handoff_darwin.go) duplicates the lock and directory as descriptors 3 and 4 before closing the parent copy. [Python](../../memory_curator_engine/operations/locking.py) prevents further inheritance, checks the lock inode, confirms exclusive ownership and validates installation ID, revision and phase. The development test uses isolated Python with bytecode disabled. C14 supplies the private interpreter and launch command.

| Managed location                                                | C05 ownership                                                                                                  |
| --------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| `bootstrap/acquisition/`                                        | C04 cache and trust history. Staging reads verified packages and never clears history.                         |
| `state/installation.lock`                                       | OS-backed writer ownership. A PID or file name alone has no authority.                                         |
| `state/installation.json`                                       | Canonical schema 1 journal, installation and generation IDs, revision, phase, release and digests. No secrets. |
| `staging/<candidate>/`                                          | Private extraction, interrupted work and narrowly scoped cleanup                                               |
| `runtimes/<candidate>/`                                         | Sealed files and identity marker. Selection remains unchanged.                                                 |
| Data, models, credentials, service records, logs and user media | Outside staging ownership. Later owners manage their own resources.                                            |

## Interruption and rollback

![Reconciliation from durable evidence](../V2_r1_reconcile.png)

[Editable recovery source](../v2/r1_reconcile.drawio) · [Go journal](../../bootstrap/internal/installation/journal_darwin.go) · [Python reader](../../memory_curator_engine/operations/state.py)

The journal uses a synced private temporary file, atomic replacement and a parent directory sync. A stale writer cannot advance a different revision. The candidate ID also identifies the staging operation. Check real resources under the lock on every retry.

| Observed phase       | Reconciliation                                                                                                                  |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------- |
| Absent               | Require no existing data, known service records or populated generation directories. C16 adds full loss detection.              |
| Preparing or staging | Reopen the same package. Restart extraction only after checking identity and inventory. Leave unfamiliar entries untouched.     |
| Validating           | Recheck and seal the staging tree, or reconcile the final directory if the rename completed. Conflicting copies block progress. |
| Staged               | Reuse only a matching sealed generation. Reject damaged files, unknown versions and identity conflicts.                         |

Preserve active and previous IDs. C05 cleans up identified partial work only. It never selects a prior release, retires installed generations, starts services or resets data. C12 owns activation and bounded repair. C15 must verify release authorization, schema, payload and workflow compatibility before rollback or retirement. Do not weaken C04 rollback protection. Replacement machines follow the fresh installation policy.

## Local Apple Silicon evidence

[Go staging tests](../../bootstrap/internal/installation/installer_darwin_test.go) · [Acquisition handoff tests](../../bootstrap/internal/acquisition/acquire_test.go) · [Python contract tests](../../tests/qualification/test_installation_state.py)

| Scenarios | Development evidence                                                                                                                                                                        |
| --------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| I01–I05   | Fresh and repeat staging under a temporary ordinary user home, spaces in paths and empty executable search path                                                                             |
| I06–I08   | Concurrent callers converge, a held lock times out, process termination releases ownership                                                                                                  |
| I09–I12   | Faults at extraction, seal, rename and journal boundaries. Separate child processes exit during extraction, after rename and before journal commit. Reopening preserves candidate identity. |
| I13–I16   | Unsafe permissions, state links, traversal, changed acquisition result, altered package and file digest mismatches blocked                                                                  |
| I17–I18   | Injected insufficient capacity and mid-extraction storage failure. No physical volume was filled.                                                                                           |
| I19–I22   | Data and media sentinels, previous and active generations preserved. Unknown schema rejected.                                                                                               |
| I23–I25   | Live Go-to-Python lock transfer and child termination. Stale identities denied. Foreign loopback listener and unknown staging file retained. No PID-based control exists in staging.        |
| I26–I27   | No active selection. Staging and recovery tests passed under macOS network denial.                                                                                                          |
| I28       | Go tests, race detector, vet, module checks, 14 Python qualification checks, 71 R0 tests, 11 repeats and two decoded smoke runs passed.                                                     |

A separate temporary Go test overlay connected the C04 synthetic signing fixture to the real C05 staging entry point and verified repeat staging. The overlay is outside the repository. No production keys or actual user installation were used. The fixture contains a synthetic tool. Real interpreter relocation, native code and signing checks, real service ownership and full L01/L02 qualification remain open. Linux execution remains unverified.
