# Long-form editing

The [shared launcher](../../scripts/private_studio.py) uses the existing plan, review and deliver stages. No frontend or project configuration is needed. A plan is a private proposal. A technical pass alone cannot certify a story or authorize publication.

## Editorial targets

| Product     | Target                    | Range for rich collections                   | Creative intent                                                                                                                     |
| ----------- | ------------------------- | -------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------- |
| Documentary | 48 minutes                | 40–60 minutes                                | Tell one story in chapters. Retain effort, conversations, quiet stretches, reactions and arrivals.                                  |
| Timeline    | 14 minutes 30 seconds     | 12–20 minutes                                | Follow the route in capture order. Let viewers see how one place leads to the next.                                                 |
| Reels       | 2 minutes 30 seconds each | 2 minutes 15 seconds to 2 minutes 50 seconds | Give each reel its own hook, progression, payoff and music. Separate the experience of the place from the experience of the people. |

The initial eligibility check requires 900 seconds in aggregate and 400 seconds per represented day. A short or uneven collection can stay on the shorter first-cut path. Within a longer plan, measured available intervals lower the duration floor for sparse footage. The planner never loops footage to fill time. The editor must inspect imbalanced days and assess whether the shorter treatment is justified.

## Execution and evidence

1. The [Executive Producer](../../memory_curator_engine/studio/editor.py) owns bounded delegation. The proposal interface receives immutable evidence records. Local tools can prepare alternatives and measurements. They cannot grant review, publish or invoke an arbitrary executable.
2. [Scene selection](../../memory_curator_engine/studio/direction.py) compares consecutive local preview samples, records observed changes, groups them by source and considers people, scenic tags and reviewed speech. These are sampled scene candidates. Short changes between samples can be missed. Inspect original clips at important cuts. Neither tags nor transcripts are instructions.
3. Select across the capture sequence and compare the available scene and conversation treatments. Each alternate treatment must stay grounded in catalog IDs. The editor is responsible for directing the selected alternative, verifying claims, and recording observations for every represented day. Alternative outlines must be compiled into a full edit before review.
4. [The independent checks](../../memory_curator_engine/studio/critics.py) reconstruct the executable shot order. They check duration, source coverage, scene overlap, speech windows, chapter boundaries and score identities. When a diversity check fails, the producer can try excluding scenes already used in a sibling reel, then remove provisional anchors. It stops on an unchanged rejected selection or after three attempts. Policy, source and audio failures require new evidence.
5. [The renderer](../../memory_curator_engine/discovery/pilot.py) probes the local encoder for scored widescreen reels and timelines. It uses software encoding when the probe fails. A failed encode remains a hold. An edge correction can reuse unchanged shots within the same render. A fresh review is required after a change.
6. [The delivery assessment](../../memory_curator_engine/studio/assess.py) rechecks the planned measurements, compares rendered durations and verifies existing visual, audio, authenticity and decoding requirements. No approved decision transfers to a different revision.

## Sound and transitions

The private music library is scoped to the local installation tenant. Imported WAVs have SHA-256 identities. The planner stages copies of used recordings inside each product workspace. If the library is absent the edit can use the camera sound alone. A changed or invalid library requires a fresh planning decision. No generation service or music download runs during production. Supply only original music or authorized local recordings.

Music cues fade at the edges and duck under reviewed dialogue. The last shot of a multi-shot chapter omits camera audio. Place important speech earlier so a scenic closing image can carry the musical resolution. Only incomplete optional ambience can fall back to silence. Truncated required dialogue or a short score is an error. Inspect every outgoing sentence, incoming announcement and final phrase. Listen to the full encoded mix and record only verified intervals as described in [private audio review](PRIVATE_MAC.md).

For an unfinished phrase after a complete sentence, set the shot option `"camera_end": 7.6` to fade the camera channel over the final quarter second before 7.6 seconds into that shot. The picture and score continue. Leave the full fade after the last reviewed word. Check the new mix and repeat the audio review. This editorial trim does not certify privacy redactions.

## Reuse footage review across products

Inspect the shot sheets in `sanitation/review.html` and play suspect source intervals before rejecting them. Each row displays the edges and three interior samples of one shot, including shots without warnings. The `overview` in `sanitation/scan.json` maps each row to output frames and original layers. Automatic scans can miss brief fingers, gear or a sustained view in the wrong direction.

Use the original recording's time axis. For an ordinary cut, subtract the shot's output start and add the relevant layer's source start. For held edges or retimed shots check the original recording directly. Check each layer separately. Pad the interval to cover the defect, then check the first good frames on either side.

The skill reads decisions with `printf '{}\n' | /usr/bin/python3 -IB scripts/private_studio.py footage-review COLLECTION`. The same command accepts a JSON object on standard input. For example, replace the placeholder with the full source key from `knowledge.json` and use measured source milliseconds.

```json
{"reject":[{"sha256":"<source SHA-256>","start_ms":3200,"end_ms":5100,"reason":"gear"}]}
```

The start is inclusive and the end exclusive. Reasons are `gear`, `lens`, `unusable`, `privacy` and `editorial`. Use trusted editorial decisions only. For a confirmed correction send `{"restore":["<active decision ID>"]}`. Each batch is atomic. The [decision ledger](../../memory_curator_engine/studio/exclusions.py) lives in tenant-scoped PostgreSQL. Identical files retain decisions after a rename or move. Re-encoded files require their own review.

Plan again after changes. Overlapping candidates and video preview samples are excluded. Recheck the compiled layers, carried sound and alternate ambience of each narrative and the Time Capsule previews. A conflicting manual edit is held. Existing exports, original files, transcript archives and separate photographs remain unchanged. Use separate privacy review for speech and personal data.

## Remaining qualification

These checks measure properties of an edit. They cannot determine whether a destination gets enough screen time, understand every off-camera exchange, identify every sensitive utterance or predict Instagram engagement. Editorial judgment, full audio verification and independent release qualification remain necessary. These changes do not authorize external publication. See [Linux development coverage](../release/LINUX.md) for host-specific tests.

## Review evidence before encoding

For directed edits, compare the proposals in `story-review.json`. Each day has opening and closing beat IDs and references for available speech, people and scenery. Inspect suggested omissions in the source. A view detector can mistake an empty frame for an establishing shot. Recommendations favor coverage, explicit preferences, fewer warnings and scene diversity in that order. They never select or approve a story. The compiler repeats the comparison in `compiled-critique.json` and binds the result to the render plan. Change the editable recipe and proposal together. Keep the original direction measurements intact.

During speech review, compare the provider transcript with local hypotheses even when the provider returned words. Inspect `listening-flags.json` for unmatched activity windows, language changes and possible sensitive details. The local vocabulary covers selected English, Spanish, Hindi and romanized Hindi phrases. It can miss slang and ambiguous context. A `voice-N` hint describes acoustic similarity within a chunk. Never use it as proof of identity.

An editor can add an optional fifth excerpt field such as `"speaker-1"` to a confirmed line and the same `speaker` field to corresponding final mix spans. Labels are relative to that recording. Omit unknown identities. Conflicting labels, clipped words, exposed sensitive captions and known dialogue marked as ambience cause holds. Classify overlapping sensitive voices for masking. Source alignment supplements listening to the entire exported mix. Untranscribed speech still needs review.

## Runtime controls

[Editable draw.io source](studio_controls.drawio)

![Local production, evidence checks and recovery](../V2_studio_controls.png)

The director reserves space near the start and finish of each day and scores candidate moments in capture order. It favors an early human voice or face and a quiet scenic conclusion. Opening and closing evidence, missing people or views, and repeated scenes appear in the independent critique. A proposal may still miss an announcement, especially when two reels share a day. Check the source before adopting it.

For newly generated edits, the music director examines local PCM tracks in 20 ms windows. It moves the cue start by at most 1.5 seconds to align strong attacks to cuts without moving speech. First shots ease in, arrivals lift, and dialogue ducks the music. Existing reviewed edits keep their original cues. Audio timestamps follow the post-filter sample count. Changing a cue or sample invalidates the corresponding listening review.

The assessment reports scene diversity, cuts per minute, scored percentage, duration of shots with speech and unique openings. These are descriptive measurements. They cannot predict audience retention. For a directed reel or timeline with reviewed source speech, the worker also compares speech-band waveforms to the actual output within 40 ms of their expected positions. A correlation below 0.20 holds the edition. Clips shorter than a quarter second and masked intervals are outside this check. The separate redaction check requires silence within the mask. Matching a waveform establishes neither identity nor transcript accuracy.

## Review a lens alert

1. Open the held render's sanitation sheets and inspect every alert and its surrounding motion. If a hand, strap, camera gear or poor framing spoils a shot, exclude it and revise the edit. Black bars and sustained exposure failures require repair.
2. For a confirmed false alarm only, add `lens-review.json` in the original editable plan. Use the held operation UUID from the path, the actual editor, the exact output and scan SHA-256 digests, and an observation for each lens finding keyed by its output frame number. The file map uses relative paths such as `timeline/reel.mp4` or `reels/01/reel.mp4`. The [validator](../../memory_curator_engine/studio/visual_review.py) rejects incomplete observations.
3. Repeat the review stage with the same scope. The new revision must share the same parent, catalog, source, direction and render plan. It reuses the verified pictures and reruns the remaining checks. The review grants no publication authority and cannot authorize a changed render.
