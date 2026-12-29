# V2 architecture

[Documentation](../README.md) · [V1 and V2 compared](../v1/README.md) · [Design decisions](../V2_DESIGN.md) · [Release guide](../release/README.md)

MemoryCurator is a headless, local-first studio. The skill makes editorial decisions. The runtime controls which operations can run, what they can access and which files can be delivered.

![Private studio architecture](../MemoryCurator_Flow_Diagram.png)

[Open full size](../MemoryCurator_Flow_Diagram.png) · [Edit in draw.io](../MemoryCurator_Flow_Diagram.drawio) · [Compare the two hosts](../V2_private_hosts.png)

## Follow one request

| Step                 | What happens                                                                                                                                                                               | Source                                                                                                                                                                               |
| -------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| 1. Interpret         | The skill translates the request into a collection and product scope. The CLI also recognizes common English requests. An explicit scope limits the outputs.                               | [Skill](../../.agents/skills/memory-curator/SKILL.md), [request routing](../../memory_curator_engine/intent.py)                                                                      |
| 2. Start             | The shared launcher checks the host and pinned dependencies. It opens the private installation, starts local services and stops them when the command ends.                                | [Launcher](../../scripts/private_studio.py), [private session](../../memory_curator_engine/studio/private.py)                                                                        |
| 3. Authorize         | The studio checks the requested stage, product and audience. It reserves resources before expensive work.                                                                                  | [Policy](../../memory_curator_engine/studio/policy.py), [reservations](../../memory_curator_engine/studio/governance.py)                                                             |
| 4. Gather evidence   | Capture times and available markers establish order. Exact copies are skipped. Similarity, quality, speech and image signals help the editor inspect candidates.                           | [Analysis](../../memory_curator_engine/automatic.py), [selection](../../memory_curator_engine/selection.py)                                                                          |
| 5. Direct            | Local tools propose cuts. The editor checks source material, compares alternatives and records the selection. A targeted reel requires evidence for the requested activity across sources. | [Executive Producer](../../memory_curator_engine/studio/editor.py), [scenario checks](../../memory_curator_engine/studio/scenario.py)                                                |
| 6. Render and assess | The compiler validates the plans. Offline workers render drafts. The editor reviews the result alongside narrative, visual, audio, authenticity and technical checks.                      | [Compiler](../../memory_curator_engine/studio/contracts.py), [workers](../../memory_curator_engine/studio/production.py), [assessment](../../memory_curator_engine/studio/assess.py) |
| 7. Deliver           | The studio verifies source and output fingerprints, records the delivery and copies approved files to a numbered edition. A held product can be revised separately.                        | [Coordinator](../../memory_curator_engine/studio/coordinator.py), [edition receipts](../../memory_curator_engine/studio/edition.py)                                                  |

## Who owns what?

- **The skill and Executive Producer** choose the story and use specialist tools. A tool suggestion cannot approve its own output.
- **[Temporal](../../memory_curator_engine/orchestration/temporal/production.py)** coordinates parent and product workflows, cancellation and selective retries.
- **[PostgreSQL and pgvector](../../memory_curator_engine/studio/storage.py)** store application records, decisions and memory. A workflow result alone cannot prove that a file exists.
- **Local storage** holds originals, analysis caches, editable plans, drafts and editions. The studio keeps private work separate from the copy delivered inside the collection.

## Why three editorial files?

For a narrative product, `evidence-catalog.json` identifies available moments and their source ranges. `story-proposal.json` records alternatives, observations and the selected order. `render-plan.json` binds the executable selection to a specific revision. The engine checks these bindings again before delivery.

## Costs and limits

The private workflow permits no paid model tokens or automatic cloud fallback. The optional [transcription preview](AUDIO.md#optional-gopro-audio-evidence) reports an estimated range and a conservative maximum. A paid request needs separate authorization for the exact audio and a sufficient spending cap. [Memory and resource controls](CONTROLS.md) also limit local work and revisions.

## Explore the design

The following diagrams describe the approved direction. The private checkout implements a subset. Some specialist roles are reusable Python tools. Local checks cannot guarantee subjective quality, perfect transcription or complete detection of sensitive content. External publishing and automatic V1 migration are outside the normal workflow.

[Execution and recovery](02-execution.md) · [Memory and permissions](03-memory.md) · [Editorial evaluation](04-editorial.md) · [Experiences beyond trips](06-experiences.md)
