# V2 design decisions

[Current architecture](v2/README.md) · [V1 limitations](v1/README.md) · [Implementation plans](plans/README.md) · [Release requirements](release/README.md)

The five accepted architecture decision records describe the intended system. Acceptance records a design choice. The [implementation review](release/IMPLEMENTATION_REVIEW.md) tracks which capabilities have been exercised.

| Decision                                                     | What it means                                                                                                                               |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------- |
| [ADR-001 · Reasoning and execution](v2/decisions/ADR-001.md) | The editor uses evidence to compare stories. Deterministic code validates plans, renders and delivers. Heuristic first cuts require review. |
| [ADR-002 · Specialist delegation](v2/decisions/ADR-002.md)   | The Executive Producer coordinates specialists as tools and keeps responsibility for the final decision.                                    |
| [ADR-003 · Bounded autonomy](v2/decisions/ADR-003.md)        | Runtime policy controls permissions, audience, spending and exceptional approvals. Private delivery is the default.                         |
| [ADR-004 · Governed memory](v2/decisions/ADR-004.md)         | PostgreSQL owns application records, evidence, revisions and memory. Media stays in storage with verified references.                       |
| [ADR-005 · Durable execution](v2/decisions/ADR-005.md)       | Temporal coordinates product workflows, checkpoints and recovery. Editorial reasoning stays independent of the orchestration framework.     |

## Target architecture

![Approved design showing production responsibilities](V2_architecture.png)

[Editable target diagram](v2/architecture.drawio) · [Current source workflow](MemoryCurator_Flow_Diagram.png)

## Design boundaries

The skill and CLI remain the user interfaces. No web application or mandatory cloud service is required. A collection can describe a trip, wedding, family event or other experience. Days are one way to group events. See [experience and event design](v2/06-experiences.md) for examples.
