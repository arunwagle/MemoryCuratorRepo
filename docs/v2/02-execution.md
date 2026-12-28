# Local services and durable execution

[Design index](README.md) · [ADR-005](../V2_DESIGN.md#5-failure-and-recovery)

## Target lifecycle

![Local service topology](../V2_local.png)

[Editable draw.io source](local.drawio) · [Full-size PNG](../V2_local.png)

The command facade returns help without starting services. For production a single startup lock protects idempotent setup. Use local verified packages or a prepared offline bundle. Check schema compatibility, service identities, namespace access, native codecs, available models and scratch space. Missing optional accelerators select the tested CPU path. Hold affected effects when reconciliation is uncertain. A failed provisioning attempt reports the failed component and preserves managed data for retry.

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
