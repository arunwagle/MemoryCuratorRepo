# Choose what to create

[Quick start](../README.md#quick-start) · [All guides](README.md) · [Editing a production](v2/EDITING.md)

Start with the [MemoryCurator skill](../.agents/skills/memory-curator/SKILL.md) in Codex. Include a collection path in the first request. Keep originals in their existing folders. A camera marker is optional.

```text
$memory-curator From "/path/to/collection", make just a complete photo album.
```

## Product choices

For Terminal, use the flags below with `/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/collection"`. The skill can interpret a wider range of phrasing than the CLI.

| Ask the skill for                    | CLI scope                            | Expected output                                                    |
| ------------------------------------ | ------------------------------------ | ------------------------------------------------------------------ |
| A photo album                        | `--request "a photo album"`          | Only `Highlights.pdf`                                              |
| A complete photo album               | `--request "a complete photo album"` | Only `Complete.pdf`                                                |
| Both books                           | `--only albums`                      | Both PDFs and any social pages explicitly enabled in the book plan |
| A floating slideshow per day         | `--only slideshows`                  | Daily photo films with reviewed soundtracks                        |
| One Instagram reel about an activity | `--request "a reel about pushups"`   | One cross-day reel after confirmation                              |
| Daily reels                          | `--only reels`                       | Distinct stories where the footage supports them                   |
| One chronological video              | `--only timeline`                    | `Timeline.mp4`                                                     |
| One chaptered film                   | `--only documentary`                 | `Documentary.mp4`                                                  |
| A searchable private archive         | `--only capsule`                     | `Time Capsule.zip`                                                 |
| Everything applicable                | Omit both flags                      | Products supported by the collection and cleared by review         |

Use one scope per CLI invocation. For several specific products, ask the skill to run those scopes separately. For one numbered recipe use `--only reels --reel 1`. The number selects a recipe, not a calendar day.

## Custom reels

```text
$memory-curator Make one Instagram reel of all the pushups we did during the trip. Start with the funniest one and end with the last rep.
```

1. The studio gathers eligible moments across the collection. If available, the local visual model ranks up to 512 samples against the subject.
2. The skill checks original clips in motion, including sources without suggestions. Each eligible source needs a recorded review. A model score or filename alone cannot establish a match.
3. The editor compares orders for the confirmed moments and sets framing and audio. The compiler rejects missing observations, extra shots or unrelated layers.
4. Review covers the single reel. If the action cannot be confirmed or the cut exceeds the runtime limit, the request stays on hold. The studio does not silently substitute daily reels.

## Run the stages manually

Run one command at a time. Keep the folder and scope identical throughout. For a one-PDF first run you can also use the [single command](../README.md#prefer-terminal).

```sh
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/collection" --only timeline --stage plan
```

Inspect the returned plan and source evidence. For a narrative, the editor must record a grounded story decision. [Editing guide](v2/EDITING.md)

```sh
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/collection" --only timeline --stage review
```

Watch the draft and listen to the mix. Apply corrections in the original plan workspace, then repeat review. Resolve any holds before delivery.

```sh
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/collection" --only timeline --stage deliver
```

Use the file paths in the result. The first edition normally lives in `MemoryCurator Output/Edition 01/` under the collection. Replaying the same approved revision verifies the existing edition. Changed plans create a new revision.

## If a product stops

- **First cut or missing observations** — Return to the editable plan and check the evidence. [Video editing](v2/LONG_FORM.md)
- **Missing music or listening review** — Check the local music catalog and audition the complete mix. [Photo films](v2/PHOTOS.md) · [Audio review](v2/AUDIO.md)
- **Changed sources or missing files** — Preserve previous editions and inspect the reported mismatch. [Recovery and limits](v2/CONTROLS.md#recovery-and-approval-limits)

Keep the archive private. Unzip it locally and open `index.html` to search it. Keep the original media, which the archive may reference.
