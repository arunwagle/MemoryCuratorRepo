# Local services and durable execution

[Design index](README.md) · [ADR-005](decisions/ADR-005.md#5-failure-and-recovery)

See the [R1 work packages and diagrams](../plans/R1_LOCAL_FOUNDATIONS.md) for the first implementation boundary. R1 exercises a synthetic workflow. The production path below spans later phases.

The [storage and orchestration decisions](../plans/R1_LOCAL_FOUNDATIONS.md#accepted-storage-and-orchestration-decisions) are accepted. The accepted [R1.5 lifecycle design](../plans/R1_LOCAL_FOUNDATIONS.md#r15--lifecycle-management) covers readiness, resource admission, controlled repair and shutdown.

See the [R1 dependency graph](../plans/R1_IMPLEMENTATION_PLAN.md#dependency-graph) for implementation order and the [qualification procedure](../release/R1_QUALIFICATION.md) for real-service and reboot evidence.

## Target lifecycle

![Local service topology](../V2_local.png)

[Editable draw.io source](local.drawio) · [Full-size PNG](../V2_local.png)

The command facade returns help without starting services. For production a single startup lock protects idempotent setup. The native launcher reuses verified local resources or acquires a signed package under policy. Offline mode forbids network access. See the [six accepted requirements](../plans/R1_LOCAL_FOUNDATIONS.md#accepted-installation-requirements). Check schema compatibility, service identities, namespace access, native codecs, available models and scratch space. Missing optional accelerators select the tested CPU path. Hold affected effects when reconciliation is uncertain. A failed provisioning attempt reports the failed component and preserves managed data for retry.

On shutdown stop intake, drain or checkpoint activities, stop managed workers, then Temporal and managed PostgreSQL. Preserve volumes and user-managed services. Exiting a CLI session leaves durable work intact.

## Target worker-loss sequence

![Worker loss after a checkpoint](../V2_recovery.png)

[Editable draw.io source](recovery.drawio) · [Full-size PNG](../V2_recovery.png)

Temporal owns dispatch, timers and retry timing. Only activities call the database, providers and native tools. If a final receipt already exists, verify it and skip the remaining render steps. An old worker cannot commit after the fencing token changes. The other children keep their successful results.

| Pool        | Admission and containment                                                                                                    |
| ----------- | ---------------------------------------------------------------------------------------------------------------------------- |
| Control     | Reserve capacity for workflow progress, cancellation and health reporting.                                                   |
| CPU and I/O | Include native threads, disk throughput, RAM and scratch reservations. Bound queues separately from accelerator work.        |
| Accelerator | Probe actual codec or model support and available memory. Revalidate output after a backend change.                          |
| AI and QA   | Limit provider calls and costs independently. Open a circuit on repeated failures and permit a bounded probe after cooldown. |
| Release     | Isolate destination writes. Only a separately authorized publisher can obtain publishing credentials.                        |

**Verification.** Race two starts, terminate a worker after a checkpoint, cancel a stalled encoder and simulate a provider outage. Confirm no duplicate charge, unauthorized provider switch or re-render of unaffected products. Capture queue wait, heartbeat age, retry count and result reuse without exposing raw media paths.
