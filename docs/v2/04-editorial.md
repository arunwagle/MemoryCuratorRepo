# Editorial production and independent evaluation

[Design index](README.md) · [Three contracts](../V2_DESIGN.md#three-separate-contracts) · [Specialist contracts](../V2_DESIGN.md#versioned-specialist-contracts)

## Target decision flow

![Evidence to verified cut](../V2_editorial.png)

[Editable draw.io source](editorial.drawio) · [Full-size PNG](../V2_editorial.png)

The Executive Producer may ask for alternative interpretations. A story specialist can recommend a scenic reveal or a group conversation. The runtime resolves cited moments against the authorized evidence catalog. A missing quotation blocks the affected proposal. If only scenic evidence exists, a single supported story is sufficient.

| Contract         | Illustrative input                                                        | Invariant                                                                                 |
| ---------------- | ------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| Evidence catalog | Source A, segment 12.4 to 13.1 seconds, speaker 2, language switch        | Each observation pins a source revision and a timebase. Uncertain labels stay explicit.   |
| Story proposal   | Keep the climb, preserve the reveal and protect a private phrase          | The selected story explains why the cited beats matter. The proposal cannot grant access. |
| Executable plan  | Place the shot at 30 seconds, use source time 10 seconds and apply a mute | Resolve every span and audio asset before encoding. Pin the audience policy.              |

## Daily photo films on Mac

![Director, critique, local assembly and private delivery](../V2_photo_stories.png)

[Editable draw.io source](photo_stories.drawio) · [Full-size PNG](../V2_photo_stories.png) · [Operating procedure](PRIVATE_MAC.md#daily-floating-slideshows-with-music)

The default private Mac workflow schedules `slideshows` as a separate Temporal child when photos exist. It uses its own editable book, music previews, critique and review revision. A music hold leaves other products independently reviewable. The skill owns the creative edit. The [photo director and critic](../../memory_curator_engine/albums/motion.py) share a versioned proposal inside the editable book. The separate `motion.rejections` map records the relative paths and reasons for rejected photographs. Remove them from the selections. Reintroducing one into the complete book blocks that revision.

The [compiler](../../memory_curator_engine/studio/contracts.py) records the critic's measurements and input fingerprints before rendering. The [studio](../../memory_curator_engine/studio/assess.py) checks the finished set against that plan. Editing a score, selection or listening decision changes the review inputs. The agent must inspect the result before the CLI can deliver the selected revision. The original silent overview remains available.

## Worked audio check

At normal speed the protected interval maps to output seconds 32.4 through 33.1 before padding. For a repeated use starting at output second 60 with the same source offset, protect seconds 62.4 through 63.1 as well. Recalculate after trims or rate changes. Check the decoded mix, alternate ambience, captions and archive text independently. A bleep over speech that remains audible fails.

The default local provider can report missing language coverage. Switching to a remote model requires separate approval for the destination and payload. Preserve the same specialist contract and record the selected model, confidence, timing and cost when known.

## Evaluation evidence

| Dimension    | Measure on cleared examples                                     | Blocking example                         |
| ------------ | --------------------------------------------------------------- | ---------------------------------------- |
| Narrative    | Required beats covered and blind pacing ratings                 | Missing required day                     |
| Visual       | Missed defects and false alarms                                 | Persistent black borders                 |
| Audio        | Sensitive-span recall, leakage and dialogue clarity by language | A second use exposes protected words     |
| Authenticity | Claims supported by source comparisons                          | Invented quotation                       |
| Technical    | Decode success, frame counts, duration drift and hashes         | Copied bytes differ from reviewed output |

Freeze thresholds and denominators before R5 qualification. Each evaluator reports inspected intervals, unverified portions and the artifact hash. A missing mandatory report holds delivery. The runtime cannot average away a blocking failure.
