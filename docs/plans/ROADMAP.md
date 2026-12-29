# V2 implementation roadmap

[Current architecture](../v2/README.md) · [Design decisions](../V2_DESIGN.md)

This is the approved sequence, not a completion report. See the [implementation review](../release/IMPLEMENTATION_REVIEW.md) for engineering evidence.

## Proposed repository structure

Keep the package name, command entry point, skill path, existing product modules and public plan formats. Add boundaries incrementally behind adapters. This tree is a proposal only.

```text
.agents/skills/memory-curator/SKILL.md    Existing user-facing workflow
memory_curator_engine/
  __main__.py, cli.py                    Existing commands and argument parsing
  automatic.py                           Compatibility facade during migration
  contracts/                             Evidence, proposal, plan and specialist schemas
  application/                           Production requests, stage mapping and status
  orchestration/temporal/                Parent, children, messages and versioning
  activities/                            Idempotent adapters around existing engines
  workers/                               Native queues, resource admission and cancellation
  reasoning/                             Executive Producer and specialist interfaces
    providers/                           Local, hybrid and cloud-assisted routing
    adapters/                            Optional measured integrations such as LangGraph
  governance/                            Policy, capabilities, budgets, approvals and audit
  persistence/                           SQLAlchemy repositories, transactions and outbox
  storage/                               Local and optional S3-compatible media adapters
  quality/                               Independent evaluations and release checks
  delivery/                              Staging, receipts and reconciliation
  publishing/                            Optional isolated integration, disabled by default
  operations/                            Local lifecycle, diagnostics and telemetry
  discovery/, vision/, scoring/          Existing extraction and selection foundations
  albums/, reels/, documentary/          Existing product engines
  selected_timeline/, time_capsule/      Existing timeline and archive engines
migrations/                              Alembic application migrations only
deploy/local/                            Pinned service definitions and health probes
scripts/                                 Setup, offline packaging and import utilities
tests/
  contracts/, workflows/, integration/   Compatibility, replay and fault injection
```

No service data, credentials, production history or private fixtures belong in the repository. Product engines accept validated plans and return artifacts. They do not import Temporal or an agent framework. Keep SDK-specific types inside adapters and workflow modules.

## Dependency-aware implementation roadmap

| Phase                                  | Depends on                    | Scope and exit evidence                                                                                                                                                                                                                            |
| -------------------------------------- | ----------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| R0 · Compatibility baseline            | Architecture approval         | Freeze command names, flags, stage outputs, skill instructions, private JSON exchange and configured YAML fixtures. Record expected safety changes and a synthetic two-day baseline.                                                               |
| R1 · Local foundations                 | R0                            | Provision pinned PostgreSQL, pgvector, self-hosted Temporal, Python SDK, SQLAlchemy, driver, Alembic and local telemetry. Prove offline installation from a prepared bundle, restart, health, local rollback and safe shutdown.                    |
| R2 · Transactional boundaries          | R1                            | Implement tenant isolation, storage adapters, revision ownership, capability checks, scoped grants, audit, budget reservations and effect keys. Demonstrate migration dry runs and stale-writer rejection.                                         |
| R3 · Durable vertical slice            | R2                            | Route a synthetic album and reel through a parent, product children, native workers, checkpointing, review and recoverable private delivery. Inject failure and cancellation. Qualify every P0 safeguard before proceeding.                        |
| R4A · Memory and editorial contracts   | R3                            | Implement governed hybrid retrieval, versioned evidence and proposals, Executive Producer delegation and deterministic compilation. Validate legacy draft import, selective invalidation and labeled offline fallback.                             |
| R4B · Media execution and operations   | R3                            | Wrap all remaining local builders, validate CPU and accelerator routing, bounded parallelism, replay-safe telemetry and provider isolation. Compare with existing outputs on cleared fixtures. Can proceed alongside R4A against agreed contracts. |
| R5 · Integrated quality and governance | R4A and R4B                   | Integrate Audio Intelligence, Audio Director, five independent assessments, audience profiles and final derivative checks. Demonstrate every ADR-003 gate through staged, direct and retry paths.                                                  |
| R6 · Migration and release             | R5                            | Rehearse import, compare shadow results, qualify the offline default, canary approved workspaces and verify rollback. Promote only after compatibility, isolation, recovery and resource tests pass.                                               |
| R7 · Optional extensions               | R6 and separate qualification | Consider hosted processing, S3-compatible backends, isolated publishing and measured LangGraph specialists independently. No extension is required to run the local release.                                                                       |

### Phase-specific acceptance obligations

These obligations apply within the existing phases. They add no separate product, setup interface or deployment tier.

| Phase     | Responsibility                                                                                | Mandatory evidence                                                                                                                                                                                                                                           |
| --------- | --------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| R0        | Preserve CLI, skill and offline behavior. Establish quantitative baseline and release checks. | [Contract matrix and exit decision](R0_COMPATIBILITY_PLAN.md). A reviewed report identifies every change in observable behavior.                                                                                                                             |
| R1        | Automate headless local provisioning and lifecycle management.                                | On a clean supported host, provision from a prepared offline bundle twice. Verify PostgreSQL and Temporal persistence, concurrent startup, health diagnostics, shutdown, reboot and local rollback without manual database administration.                   |
| R2 and R3 | Enforce capabilities, scope, integrity, bounded usage and durable recovery.                   | Demonstrate P0.1–P0.5 with fault injection. Block release on missing approvals, unresolved effects or any failed safeguard.                                                                                                                                  |
| R4A       | Keep editorial and model contracts independent of AI providers and frameworks.                | Replay identical evidence through interchangeable local and stub adapters without changing workflows or plan schemas. Verify provenance, unsupported capabilities and labeled heuristic fallback.                                                            |
| R4B       | Qualify native CPU and accelerator paths and model-provider routing.                          | Run with remote access disabled. Exercise approved and denied hybrid and cloud-assisted routes with stubs. Measure runtime, memory and quality deltas. A provider change must never expand data access.                                                      |
| R5        | Measure independent narrative, visual, audio, authenticity and technical quality.             | Freeze a cleared corpus, scoring rules, thresholds, denominators and evaluator versions before qualification. Report results by language, device and product, including false positives and missed defects. No aggregate score overrides a blocking failure. |
| R6        | Require a release decision for the exact candidate build.                                     | Archive CI and compatibility results, quality deltas, security and privacy evidence, migration parity, rollback drills, resource limits and unresolved issues. Require recorded maintainer sign-off. Failed or missing mandatory evidence blocks promotion.  |
| R7        | Keep optional integrations independent of the headless local release.                         | Repeat applicable security, compatibility, cost and quality gates before enabling an extension. Verify the base product still runs with all extensions disabled.                                                                                             |

Software release approval, private edition delivery and external publication are separate decisions. The first requires release evidence, the second requires the ADR-003 runtime gates, and the third requires its own scoped authorization.

### Migration and rollback

1. **Protect the entry points.** Keep [the skill](../../.agents/skills/memory-curator/SKILL.md), [CLI](../../memory_curator_engine/cli.py), module invocation, folder-only requests, `--stage plan|review|deliver`, `--plan-only`, `--only`, unconfigured `run-all` and configured phase commands. Maintain paths consumed by the skill as private projections. Import changes only against the expected revision. Document the intentional ADR-003 change to direct first cuts. Keep legacy commands behind the same safety checks.
2. **Inventory and shadow.** Follow the [workspace migration procedure](../v2/decisions/ADR-004.md#migration-from-existing-workspaces). Map existing workspaces to Experience and Snapshot IDs. Compare verified provenance, selections, coverage, outputs and warnings on copies. Preserve prior receipts as history. Do not synthesize Temporal histories, resubmit past deliveries or run external effects in shadow mode.
3. **Cut over by workspace.** Drain legacy writers, reconcile the final delta and atomically select one execution owner. Start a new parent only for new requests or explicitly resumed, verified work. Never schedule one effect through both engines. Keep active histories on compatible workers until safe to migrate or finish.
4. **Roll back safely.** Stop intake, drain or suspend affected workers, fence claims and reconcile external effects. Restore the last compatible application and workflow workers with intact databases and media. Return a workspace to legacy processing only after verifying representable state, current safeguards and exclusive ownership. Otherwise keep it read-only pending recovery. Avoid destructive schema downgrades or replay of committed operations.

## Implementation priorities

The roadmap defines dependencies. The priority IDs below identify acceptance obligations, not a second execution sequence. P0.1–P0.5 must pass together at R3 and remain regression gates thereafter.

| Priority | Work                                                                                                                      | Completion evidence                                                           |
| -------- | ------------------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------- |
| P0.1     | Separate technical checks from editorial approval                                                                         | Stale or incomplete reviews cannot produce a reviewed edition                 |
| P0.2     | Protect workspace writes and approved plan revisions                                                                      | Concurrent changes are detected and prior revisions survive                   |
| P0.3     | Record product checkpoints and dependencies                                                                               | Interrupted runs resume verified work correctly                               |
| P0.4     | Bound encoder runtime, retries and resource use                                                                           | A stalled job stops without losing independent results                        |
| P0.5     | Reconcile interrupted deliveries by operation ID                                                                          | Crash recovery preserves one edition per requested operation                  |
| P1.0     | Establish independent runtime governance, versioned policies, scoped capabilities, approvals, budgets and protected audit | Every protected operation is mediated and fails closed without authority      |
| P1.1     | Introduce evidence-based story proposals and selection reasons                                                            | Distinct alternatives are grounded in real moments                            |
| P1.2     | Centralize Executive Producer delegation through versioned specialist contracts                                           | Invalid recommendations are rejected and findings reach review                |
| P1.3     | Migrate governed memory and artifact lineage to PostgreSQL with scoped hybrid retrieval                                   | Feedback survives incremental imports without leaking across trips            |
| P1.4     | Build multilingual Audio Intelligence with speaker and contextual sensitivity evidence                                    | Annotated language, overlap and sensitivity fixtures meet predeclared targets |
| P1.5     | Integrate Audio Director decisions, policy-aware mixing and timestamp-based redaction                                     | Final audio and companion text pass edition-specific privacy checks           |
| P1.6     | Enforce independent narrative, visual, audio, authenticity and technical evaluations                                      | Missing or failed required assessments block delivery on every path           |
| P1.7     | Enforce audience-specific privacy, restricted egress and final release checks across entry points                         | Verified private production works without access to publishing credentials    |
| P2.1     | Improve cache invalidation and report runtime, disk use and available cost data                                           | Degraded results refresh selectively and unknown costs remain explicit        |
| P2.2     | Compare automatic and configured workflows before consolidating shared behavior                                           | Compatibility tests preserve supported CLI behavior                           |
| P2.3     | Tune qualified worker limits and compare optional reasoning loops on repeatable fixtures                                  | Measured improvements justify added complexity                                |

### Regression baseline

Preserve the existing [editorial tests](../../tests/test_editorial.py), [safeguards](../../tests/test_safeguards.py), [film review checks](../../tests/test_film_review.py), [trip memory tests](../../tests/test_trip_memory.py), [discovery tests](../../tests/test_discovery.py) and [two-day smoke test](../../scripts/smoke_trip.py). Add synthetic failure cases and a small, cleared set of editorial examples. Keep private recordings, transcripts, feedback and generated editions out of Git.
