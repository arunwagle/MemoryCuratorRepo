# MemoryCurator V2 detailed design

[Reel and timeline checks](LONG_FORM.md#runtime-controls) · [Studio diagram](../V2_studio_controls.png) · [Editable draw.io source](studio_controls.drawio)

[End-to-end development review](IMPLEMENTATION_REVIEW.md) · [Editable managed service diagram](r1_services_lab.drawio)

[Checkpoint A results](R1_CHECKPOINT_A.md) · macOS feasibility accepted. [Linux private studio](PRIVATE_LINUX.md) · [Host adapters](../V2_private_hosts.png) · [Editable draw.io source](private_hosts.drawio). [C03 technology decisions](C03_BOOTSTRAP_REVIEW.md) · [C04 secure acquisition](C04_ACQUISITION.md) · [C05 private installation](C05_INSTALLATION.md) · [C06 models and costs](C06_MODELS_AND_COSTS.md) · [C07 PostgreSQL](C07_POSTGRES.md) · [C08 persistence](C08_PERSISTENCE.md)

Use the [architecture and ADR register](../V2_DESIGN.md) for approved decisions and the [R1 local foundations plan](R1_LOCAL_FOUNDATIONS.md) for the accepted decisions and [R1.6 fresh-start policy](R1_LOCAL_FOUNDATIONS.md#r16--local-upgrade-safety-and-fresh-starts). These diagrams explain how the decisions fit together. The R0 guide covers existing execution, automated checks and [measured baseline results](R0_BASELINE.md). V2 diagrams describe the target and proposed implementation details.

Start with [experience and event design](06-experiences.md) for examples across hikes, weddings, vacations, birthdays and unclassified gatherings.

## R1 review

Start with the [consolidated design](R1_LOCAL_FOUNDATIONS.md). Review the [19 planned commits](R1_IMPLEMENTATION_PLAN.md), [dependency graph](R1_IMPLEMENTATION_PLAN.md#dependency-graph) and [qualification evidence](R1_QUALIFICATION.md). The plan is approved. All twelve C03 decisions are accepted for macOS-first work. Diagram labels C01–C19 identify planned commits and L01–L22 identify acceptance cases.

## Follow a production

A user asks the existing skill to make two hiking reels and a documentary. The Executive Producer selects supported stories. A worker interruption during the documentary must preserve the reels. The user receives a verified private edition through the same skill or CLI.

![Production responsibilities](../V2_architecture.png)

[Editable draw.io source](architecture.drawio) · [Full-size PNG](../V2_architecture.png)

All arrows that perform work require runtime authorization. The three product branches may share a single CPU. They can complete independently even when the runtime executes them sequentially.

| Design view                                       | Question to answer                                                                | Roadmap                 |
| ------------------------------------------------- | --------------------------------------------------------------------------------- | ----------------------- |
| [Baseline and regression](01-baseline.md)         | Which existing behaviors are we preserving, and how will we detect drift?         | R0                      |
| [R1 implementation plan](R1_LOCAL_FOUNDATIONS.md) | How do automatic setup, SQL ownership and workflow recovery work?                 | R1                      |
| [Local services and execution](02-execution.md)   | What starts locally, who schedules work and how does a worker recover?            | R1, R3, R4B             |
| [Memory and governance](03-memory.md)             | Who owns state, what can a specialist access and what changes after a correction? | R2, R4A                 |
| [Editorial production and QA](04-editorial.md)    | How do evidence, multilingual audio and independent assessments shape the cut?    | R4A, R4B, R5            |
| [Delivery and release](05-release.md)             | How do we recover committed effects and authorize a release?                      | R3, R5, R6, optional R7 |

## Diagram ownership and completion

Open the linked `.drawio` source in draw.io to edit the shapes and connectors. Export a PNG to the linked preview path under `docs/` after each change. Each phase updates the affected pages in the same review as the behavior change. Keep the headless skill and CLI as the only required user entry points.

| Phase | Diagram and detail to complete                                            | Evidence required at phase exit                                     |
| ----- | ------------------------------------------------------------------------- | ------------------------------------------------------------------- |
| R0    | Trace actual dispatch, stage files and baseline comparison                | Source symbols and case IDs match the captured reference run        |
| R1    | Confirm installation, service lifecycle, local rollback and qualification | R0 gate, 22 cases, controlled host evidence and maintainer decision |
| R2    | Verify permissions, record ownership and transaction boundaries           | Isolation, conflicting write and revocation tests                   |
| R3    | Trace child failure, checkpoint reuse and ambiguous delivery              | Fault injection for P0.1–P0.5                                       |
| R4A   | Trace evidence citations, corrections and proposal revisions              | Replay and provider-substitution comparisons                        |
| R4B   | Document worker capacity, provider routing and fallback paths             | CPU-only, accelerator and denied-egress runs                        |
| R5    | Trace redactions, five assessments and blocking paths                     | Frozen metrics, thresholds and failed-check examples                |
| R6    | Rehearse cutover, rollback and release authorization                      | Exact-build evidence, recovery results and recorded decision        |
| R7    | Extend only the optional integration being qualified                      | Base path still passes with the integration disabled                |

For each changed diagram, compare its PNG preview with the editable source, check label readability and trace one successful and one blocked or interrupted operation. Review the named owner, input and output, durable write, failure behavior and corresponding test. Mark a target view implemented only when the review includes its source revision and passing evidence. Keep all examples synthetic.
