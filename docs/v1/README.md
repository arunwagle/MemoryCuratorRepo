# V1 architecture and why V2 was needed

[Documentation](../README.md) · [Current architecture](../v2/README.md)

V1 was a local Python pipeline. A skill could guide an edit, and a CLI could run the phases directly. Each phase read files produced by earlier phases. The automatic workflow kept plans and drafts in `.hikes/`. Configured projects used YAML and phase-specific output folders.

**Typical flow** — Inventory and order the media → remove exact copies from consideration → score quality → suggest moments → edit recipes → render and inspect → deliver a numbered edition.

V1 already protected originals, checked shot ranges, flagged visual defects and compared file fingerprints. The main gap was coordination across a whole production. The editor or calling process had to carry much of that responsibility.

[V1 execution diagram and regression baseline](../v2/01-baseline.md) · [Original workflow source](../../memory_curator_engine/automatic.py)

## What changed in V2

| Area                 | V1 limitation                                                                                                                                                     | V2 private studio                                                                                                                                                                                  |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Agentic editing      | A skill could edit a story, but scripts and heuristic rankings provided no shared runtime for delegating work, comparing alternatives and enforcing the decision. | The skill acts as editor. The Executive Producer uses bounded tools. A narrative proposal cites evidence, and the compiler validates the selected shot order. A heuristic first cut stays a draft. |
| Cost estimates       | V1 had no shared preflight quote or enforced spending authorization for a paid operation.                                                                         | Ordinary private production has a zero paid-provider budget. Optional GoPro transcription quotes the selected audio, shows an estimate and upper bound, and requires matching approval and a cap.  |
| Guardrails           | Individual phases checked their own inputs. No central policy bound each job to a product, audience, permitted operations and resource budget.                    | The coordinator authorizes each stage. Isolated renderers work offline. Resource reservations, time limits and audience checks can stop work.                                                      |
| Memory               | File caches and preferences were tied to workspaces. They lacked a transactional history across collections.                                                      | PostgreSQL records revisions and product decisions. The studio can reuse explicit feedback and supports inspection and removal of derived memory.                                                  |
| Recovery             | A partial run could leave valid files alongside unfinished work. The operator had to determine what to trust and repeat.                                          | Temporal tracks product workflows. A retry can target affected work, and delivery reconciles receipts with verified files.                                                                         |
| Quality and approval | Local scans and editorial review existed, but there was no common five-part assessment tied to a production revision.                                             | Narrative, visual, audio, authenticity and technical checks apply to the reviewed revision. A change can invalidate approval.                                                                      |

## An example

“Make one reel of every pushup” needs more than the highest-ranked shots from each day. V2 gives that request its own scope. The editor records which clips contain the action, compares different orders and selects the shots for a single reel. If no match is confirmed, the studio holds the request. [Follow the example](../trip-editions.md#custom-reels).

V2 still needs editorial judgment. Its cost estimate covers a specific supported provider operation. It does not calculate the total cost of a trip, subscriptions, electricity or time spent in Codex.

## For existing V1 projects

[Configured phase reference](REFERENCE.md) · [Manual commands](COMMANDS.md) · [Phase prompts](../PROMPT_ONLY_WORKFLOW.md) · [Project history](STORY.md)

Keep existing workspaces and approved edits. Starting V2 does not automatically migrate them.
