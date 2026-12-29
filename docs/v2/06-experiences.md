# Experience and event design

[Design index](README.md) · [Stable identities](decisions/ADR-004.md#stable-identities) · [R0 compatibility plan](../plans/R0_COMPATIBILITY_PLAN.md)

## Domain-independent production

An Experience is the collection the user intends to curate. Events are meaningful occurrences within it. The same contracts support a hike, a wedding, a vacation, a birthday or an unfamiliar activity. The existing skill and CLI accept a folder without an event type, markers or configuration.

![One experience, many event structures](../V2_experience.png)

[Editable draw.io source](experience.drawio) · [Full-size PNG](../V2_experience.png)

1. Preserve the source chronology, time reliability and camera sequence. Keep the user's scope separate from any inferred activity.
2. Use confirmed context and evidence such as location changes, scene continuity and speech to propose events. Record the cited asset spans, confidence, competing explanations and corrections. A file can contribute to several events. An event may cross cameras or midnight.
3. Select an organizing principle appropriate to the request. Keep the timeline chronological even if a narrative edit opens with a later highlight. Describe uncertain intervals neutrally. Ask about ambiguous collection boundaries before combining unrelated experiences.
4. Resolve required coverage from the requested product, eligible evidence and confirmed constraints. Count distinct required events represented by valid selected spans. Report omitted, unresolved and unusable events separately. Keep day coverage when daily products are requested. No domain profile can relax privacy, quality or release policy.

## Scenario contracts

These synthetic cases separate observable baseline facts from future editorial judgments. Use neutral file names and labels supplied only to the test oracle. Never infer that a model recognized an event from generated patterns or a filename.

| ID  | Scenario and evidence                                                            | R0 observable invariant                                  | V2 editorial test                                                                                                      |
| --- | -------------------------------------------------------------------------------- | -------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------- |
| H01 | Hike over two dates without spoken markers                                       | Both capture dates survive import in order.              | Cover both days for a daily request. Omit an unsupported summit claim.                                                 |
| W01 | Wedding with ceremony and speeches on one date and a reception crossing midnight | Preserve same-day moments and the true date rollover.    | Treat the reception as one event across midnight. Distinguish speeches from the ceremony without inventing identities. |
| V01 | Family vacation with two cameras and multiple activities per day                 | Interleave source timestamps across camera folders.      | Group verified visits by activity or destination. Preserve the chronology in the timeline.                             |
| B01 | Birthday with several short moments on one date and an exact copy                | Exclude only the exact duplicate from unique candidates. | Keep distinct moments and apply the selected privacy profile to dialogue and companion text.                           |
| U01 | Unclassified gathering with no markers or activity labels                        | Accept supported media without domain configuration.     | Use neutral descriptions. Never force trail, wedding or other specific terminology.                                    |

For each fixture record expected source membership and order, exact-copy relationships and applicable scope. Separately supply annotated event intervals and permitted facts to later reasoning evaluations. A missing observation is an explicit gap. Evaluate boundary accuracy, required-event coverage and unsupported claims per scenario before aggregating results.

## Migration boundaries

- **R0** characterizes [day labeling and reel themes](../../memory_curator_engine/automatic.py), [documentary treatments](../../memory_curator_engine/documentary/pitches.py) and [day checks](../../memory_curator_engine/selection.py). Preserve existing commands, file contracts and the private `.hikes` location. Record hiking-specific labels as baseline limitations.
- **R2 and R4A** bind stable Experience and Event revisions to source snapshots. Replace mandatory hiking vocabulary with evidence-based language and a neutral fallback. Maintain legacy aliases and prior approved edits.
- **R4B and R5** render varied durations and source layouts under existing eligibility rules. Test independent narrative, visual, audio, authenticity and technical checks for every applicable scenario.
- **R6** requires a reviewed comparison across all five fixtures. A high aggregate score cannot hide a broken non-hiking scenario or a regression in daily hiking edits.
