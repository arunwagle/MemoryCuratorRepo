# Trip albums, reels and documentaries

## How the agent runs a trip

Use `$memory-curator` in the repository. Codex identifies the trip from context, invokes the engine and makes the editorial decisions. The following stages are internal to the skill.

| Stage | Agent responsibility | Output |
| --- | --- | --- |
| Plan | Check timestamps, camera conflicts and numbered contact sheets. Choose scenes and write grounded chapters. | Private brief, source index and editable plans |
| Review | Inspect rendered pages, watch cuts and check the audio. Correct plans and repeat as necessary. | Private drafts, technical scans and file fingerprints |
| Deliver | Confirm reviewed plans, source identity and rendered files still match. | New numbered edition with the reviewed files |

The agent runs `memory-curator create "/path/to/trip" --stage plan`, then `--stage review`, then `--stage deliver` from the same working directory. An optional `--only albums`, `--only reels` or `--only documentary` limits all three stages to the requested output. A changed input set requires a new plan. Changes to editorial files or rendered bytes require another review. The technical checks cannot determine artistic quality.

## Automatic production

Invoke `$memory-curator` in this repository for an editorial pass. The local CLI also works independently. From the repository, run `memory-curator create "/path/to/trip"` for automatic first cuts. With no folder it uses the current working directory. Point it at one collection. The automatic path bypasses the sample YAML. Only applicable products are generated. Preserve originals and keep any prior edits in a separate directory. The scanner skips hidden directories, symlinks and recognized output directories.

The optional `--plan-only` stage creates a private `.hikes/auto-…` folder in the working directory. Inspect timeline.json and analysis.json for timestamp sources, date assumptions, failed reads, missing models and unsuitable excerpts. Photos and videos share a chronological index. EXIF capture dates, QuickTime creation dates, local offsets, date-bearing filenames and finally modification times inform the sequence. A strong reverse GoPro counter pattern is isolated for review. Timestamps alone cannot recover a clock that was set incorrectly. With no day cues the date defines each video chapter. Short silent clips remain silent. The local renderer uses source sound unless a score is included in the edit.

Reuse the same working directory, input path and unchanged source files when rendering reviewed plans. Changed media create a fresh workspace. The automatic renderer reads the selected title in documentaries.json, both album plans and the per-reel edits. A short obstruction at a cut can be replaced with a hold on the adjacent image for up to 12 frames, preserving audio timing. Inspect repairs.json and sanitation/review.html. Long or ambiguous obstructions need editorial review. Each successful render creates a new numbered output directory without modifying earlier deliveries. The assistant can save explicit preferences in the private .hikes/preferences.json for future trips.

## Optional manual workflow

Use one private workspace per trip. Run from the project root with the project environment active. Replace Ridge with the same name for every command. Photo and video inputs can live in separate directories.

## Make two photo books

```sh
memory-curator album-builder --trip Ridge --photos "/path/to/photos"
memory-curator album-builder --trip Ridge
memory-curator album-builder --trip Ridge --execute
```

The first command scans subdirectories and creates `.hikes/Ridge/albums/book.json`. The second checks the selection. The last writes `short.pdf` and `complete.pdf` there after both renders succeed. Originals stay in place. The first command protects an existing plan. Use a fresh workspace for another automatic proposal, or edit the saved plan to include newly added files.

The initial proposal uses local capture dates, an Undated chapter when needed, image contrast and detail, and within-day perceptual similarity. Each day contributes up to six highlights from different parts of the day. A face is optional. The complete edition includes all retained photos. Review borderline shots, screenshots, faces, landmark names and cover framing before sharing. The `review` list contains omitted filenames. No photo is deleted.

For an editorial pass, set the title, subtitle, author and cover in the JSON. Use paths relative to root. The collage uses a tall left photo, a wide upper right photo and two lower right photos. In each edition, order the chapters as desired. Give each chapter a title, an optional chapter label and caption, and a list of photos. A gallery preserves the full frame. Feature pages fit one image beside a caption. Wide pages crop one image above a caption. Trio and spread crop three photos into equal columns or one large and two stacked photos. The cover and short selections must also occur in the complete edition. Each edition uses a photo only once inside the book.

```json
{
  "layout": "feature",
  "chapter": "DAY 1",
  "title": "At the lake",
  "caption": "The trail came out of the trees just above the water.",
  "photos": ["day1/lake.jpg"]
}
```

## Make video edits from the same trip

Follow the [story discovery and editing guide](hike-stories.md) to review evidence, pick stories and prepare a recipe per edit. Use a separate recipe folder per version because each renderer writes its results next to the recipe.

```sh
memory-curator discover-stories --trip Ridge --input "/path/to/videos" --prepare
memory-curator discover-stories --trip Ridge
memory-curator reel-builder --trip Ridge --recipe .hikes/Ridge/pilots/day1/edit.json
memory-curator reel-builder --trip Ridge --recipe .hikes/Ridge/pilots/day1/edit.json --execute
memory-curator documentary-builder --trip Ridge
memory-curator documentary-builder --trip Ridge --story "Reviewed title" --execute
```

A reel dry run validates the shot sequence. Recipes with a master use the cinematic renderer. Other recipes use the portrait or landscape renderer. For a single film across days, choose an exact title from the documentary proposals. Inspect the [film quality report](hike-stories.md#check-the-finished-film-and-clean-obstructed-shots) before publishing. Album selections, reel shots and film treatments are independently editable.

## How the skill checks each phase

The skill uses private JSON reports in the numbered or hashed trip workspace under `.hikes`. It shares scoring and rendering code with the original engine. It does not invoke the entire YAML pipeline. A changed workspace key creates a separate plan, leaving previous plans and delivered editions in place.

| Phase | Evidence and limits |
| --- | --- |
| 01 Inventory | Compare `timeline.json` with `selection.json`. Inspect clock warnings, camera sequence fallbacks and unreadable files. |
| 02 Duplicate detection | Exact copies share a SHA-256 digest. Similar videos require comparable durations and at least three matching sampled frame hashes. Inspect alternate recordings before dismissing them. Originals stay in place. |
| 03 Quality scoring | Source scores rank photos and clips by intended use. Sampled frames can miss short events. |
| 04 Media intelligence | Local scene and speech models contribute evidence when available. Inspect `analysis.json` for fallbacks. There is no general people or emotion recognition stage in this workflow. |
| 05 Story builder | Compare proposed stories with speech, dates and actual images. The editor chooses the narrative. |
| 06 Album builder | Both books share an inventory. The complete edition must include highlights and cover photos. Review the actual PDF pages. |
| 07 Video processing | Speech intervals are bounded by recording length. Inspect rejected intervals for missed scenes. |
| 08 Selected timeline | `selected-timeline.json` records candidate rankings, alternatives and rejection reasons. It feeds planning through the same moments in `knowledge.json`. A standalone timeline movie is outside the default editions. |
| 09 Reel builder | Before rendering, validate source ranges, day assignments, repeated intervals and coverage of days with usable moments. |
| 10 Documentary builder | Compile one selected treatment. Check `coverage.json` against the original trip, including days where all moments were rejected. The initial draft samples individual recordings. The editor expands it where the story needs more detail. |
| 11 Time capsule | A dedicated time capsule remains unimplemented. Numbered delivery preserves earlier editions on the same disk. It provides no independent backup. |

The review stage binds private renders to their plans, scans and soundtrack files. Delivery checks source hashes and the staged copies before publishing a numbered folder locally. A high-priority scan requires a repair and fresh review, or a documented, visually verified false positive keyed by render hash in `review-decisions.json`. The software checks that an explanation exists. Editorial judgment remains necessary.
