# Discover hike stories

For the automatic workflow, see [Trip editions](trip-editions.md). This guide covers manual story discovery in a named workspace. It never starts rendering, publishing or the normal `run-all` phases. Run from your project directory with Python 3.10 or later.

```sh
python -m pip install -e '.[discovery]'
python -m memory_curator_engine discover-stories --trip Ridge --input "/path/to/hike" --prepare
python -m memory_curator_engine discover-stories --trip Ridge
```

The first command installs dependencies. The first analysis with `--prepare` downloads multilingual Whisper and quantized CLIP weights from Hugging Face. Later runs use local weights. The built-in analysis does not upload media. Use `--model base --prepare` or `--model small --prepare` for a larger speech model. The default is tiny. Use `--pattern 'GX*.mp4'` to exclude exported montages in a mixed folder. By default all MP4, MOV and M4V files are scanned recursively.

Open `.hikes/Ridge/review.html` locally. Each ranked story includes a hook, rationale, opening, middle and payoff. Cards link to local media fragments. Browser support varies, so the filename and seconds are shown too. Durations cover the proposed excerpts only. The photos are sampled stills. A long video gets roughly one frame per ten seconds and shorter clips get three where possible. Speech recognition runs on the audio track with voice activity detection. Wind, overlapping voices and multilingual jokes need a human check.

## Corrections and continuity

Each trip has an independent, Git-ignored folder outside the engine's normal reset directory. Back it up privately with your media. Use a new trip name for a new hike. Repeating a run reuses unchanged footage and indexes additions. Byte-identical files share an identity. Different exports of the same footage can still look alike.

- `settings.json` stores the source directory and analysis options separately from the main YAML pipeline. Add an `account` and a `days` mapping to label the start file of each day. Files are processed in relative path order. Use zero-padded names or folders for chronology. Spoken day numbers appear as review suggestions. They never silently split a hike.
- `knowledge.json` contains source hashes, durations, sampled frames, estimated scene labels, transcripts, suggested announcements and moment IDs. Scores beside scene labels are similarities, not probabilities.
- `notes.json` optionally binds checked observations to source hashes and precise times. Choose a unique ID and copy the full key from the source in the knowledge file. Keep translations labeled. The engine rejects stale or out-of-range notes.
- `stories.json` records shortlisted pitches, rejection reasons and remaining candidates. Run `python -m memory_curator_engine discover-stories --trip Ridge --reserve 2` to save the second story from the current board in `history.json` and refresh rankings. The next board has new numbers. Reservations block overlapping source intervals and duplicate titles. To undo a reservation, remove that entry from the history array and rerun. Previous renders are not automatically counted as published.

Example settings and a checked observation follow.

```json
{
  "input": "/path/to/hike",
  "account": "@yourhandle",
  "days": {"001.mp4": "Day 1", "020.mp4": "Day 2"}
}
```

```json
{
  "first-call": {
    "file": "001.mp4", "key": "replace-with-source-hash",
    "start": 1.2, "end": 4.5, "text": "Trailhead check-in", "speech": "Ready?"
  }
}
```

## Writer and review loop

The offline scout searches for chronological sequences such as effort, view and reaction. It also proposes recurring visual subjects and daily recaps. It tries again with unused intervals when competing ideas overlap. Automatic titles and emotional interpretations are hypotheses.

For original writing, give a trusted editor or agent the local `agent.json` brief and evidence table. Review source footage, then save proposals in `pitches.json` and rerun. Substitute real moment IDs in this example.

```json
[{
  "title": "The next bend",
  "theme": "anticipation",
  "hook": "What could we hear before we could see it?",
  "why": "Use the river sound as a clue and save the falls for the reveal.",
  "beats": [["first-call", "Open with the group"], ["river-id", "Hold on the sound"], ["falls-id", "Reveal the falls"]]
}]
```

For automation, `--writer /absolute/path/to/trusted-executable` runs a writer directly. It receives one JSON request on stdin with a brief, evidence, and titles to avoid. Each evidence row contains day, filename, start seconds, checked flag, scene and speech. Return a JSON array like the example on stdout. The editor checks IDs, interval collisions and diversity. It can request a second pass with feedback and unused evidence. Inspect `rounds.json` and `generated.json`. A writer can access private transcripts and filenames, so choose one whose data handling you trust. No external writer is configured by default.

Scores allocate up to 35 points for checked evidence, 20 for image clarity and exposure, 15 for speech presence, 15 for distinct files, 5 for depth and 10 for a narrative proposal. Repeated themes and source files reduce the score. These are editorial heuristics. Valid IDs establish traceability but cannot verify the claims in prose. Always check the story before producing a Reel.

## Produce a reviewed pilot

Keep each edit in its own private directory, for example `.hikes/Ridge/pilots/day1/`. A director can use `stories.json`, `knowledge.json` and the hiker’s feedback to write an edit recipe. Choose the exact ranked title, a local font file, and a soundtrack you have permission to use. Match the music duration to the approved shots. The renderer uses the full interval of each beat in the selected order. Check the speech from the originals before writing subtitles.

```json
{
  "title": "The next bend",
  "account": "@yourhandle",
  "label": "RIDGE  /  DAY 01",
  "font": "/path/to/bold.ttf",
  "music": "score.wav",
  "shots": {
    "first-call": {
      "center": 0.45,
      "heading": ["Where is that sound", "coming from?"],
      "level": -16,
      "music": -12,
      "subs": [[0.1, 2.0, "Ready?"]]
    }
  }
}
```

```sh
python -m memory_curator_engine.discovery.pilot .hikes/Ridge .hikes/Ridge/pilots/day1/edit.json
```

The horizontal crop center is a fraction of image width. Optional `panels` contains up to two additional [source filename, start seconds, crop center] rows. Each panel must cover the whole beat. Subtitle times are relative to that beat. Use a vertical bar for a line break. The source level is a target RMS in dBFS and each music value is a gain in dB. Use footage with audio tracks.

Inspect `storyboard.json`, `review.json` and `reel.mp4` in the recipe directory. Rerunning replaces the local output after technical checks. The checks cover overlapping intervals within the edit, invalid subtitle timings, sample frames, dimensions, duration, audio level and peak. The editor should still watch the cut, verify the human story, check subject framing and listen for speech masked by music or wind. Revise the recipe and rerun before sharing. Publishing and reservations are separate.

Optionally pass trusted local executables with `--director PATH` and `--critic PATH`. Each receives JSON on stdin and returns a JSON object on stdout. The director receives the selected story, beat evidence, source folder, current settings and private feedback. It returns per-beat edits and can correct a validation error once. The critic receives the finished movie path and technical checks and should support local video and audio inspection. Review `directed.json` and `critique.json` beside the movie. No external service is enabled by default.

### Extended scenic editions

Use separate recipe directories to keep short and extended exports. A recipe can supply an optional `timeline` array in playback order. Each entry needs an `id` and `direction`. For a new excerpt also include `file`, the source `key` from the knowledge base, and `start` and `end` in seconds. The alternate sequence leaves the original story and knowledge base intact.

For 1920×1080 playback set `landscape` to true at recipe level and use single shots. For vertical playback, use `vista` on a shot to preserve its full width over a soft background. Use `detail` with one additional panel for a full-width view below a complementary close-up. Use `end_center` to pan smoothly from the starting crop center to a different horizontal position. Use `clean` to leave text off the scenery after any timed heading or subtitles. Check both the ridgeline and the people along the edges in each export.

### Cinematic Instagram editions

Use a separate recipe directory for a 1080 × 1920 export that preserves the full width of a finished hike. The main clip plays below a second angle. A separate band carries the day, location, speech or a trail note, a playback progress line and the account name.

Copy the approved timeline into a new recipe, set `landscape` to false and keep all primary intervals unchanged. Set `master` to the approved movie with matching audio, `serif` to a local font file and `day` to a short heading. Each shot needs a `place`, either `note` or `subs`, and a single supporting clip in `panels`. Use a vertical bar for a line break. For a simultaneous close-up of the same image, omit the supporting clip and set `magnify` to true and `zoom` between 1 and 2, exclusive of 1. The optional `vertical` crop position ranges from 0 at the top to 1 at the bottom.

```sh
python -m memory_curator_engine.discovery.cinema .hikes/Ridge .hikes/Ridge/cinema/edit.json
```

The renderer copies the master audio without re-encoding. Confirm that the original conversations align with the captions and that prominent peaks and faces remain visible. Route estimates should be identified separately from recorded personal mileage.

## Make one documentary across the whole hike

After discovery, set day markers and run discovery again so each source carries its day. Use a single trip folder for the entire hike. To restrict the film to specific days, seed `.hikes/Ridge/documentaries.json` with `{"days":["Day 1","Day 2"]}` using the exact labels from the index. Without this list, every indexed day is required.

```sh
memory-curator documentary-builder --trip Ridge
memory-curator documentary-builder --trip Ridge --story "In our own words"
memory-curator documentary-builder --trip Ridge --story "In our own words" --execute
```

1. The first command drafts story ideas using ranked moments, speech and visual quality. The offline suggestions emphasize either the people or the changing trail. Identical selections produce a single proposal. For original proposals you can pass `--writer /absolute/path/to/trusted-writer` on the first planning run. This sends local observations, transcripts, ranked pitches and feedback to that executable over stdin. Its JSON response supplies stories, chapter purposes and evidence IDs. Review translations and suggested narratives against the recordings.
2. Read the treatments under `.hikes/Ridge/documentaries/`. Each treatment follows one question through all included days. Review the complete source times and shot order in the accompanying `plan.json`. Edit `documentaries.json` to refine the proposals. The second command refreshes the treatment and shot list of your chosen story without rendering.
3. The last command requires a current plan and one exact title. It builds one 1920×1080 MP4 from originals with chapter markers. It checks frame count, format, keyframes and audio before replacing `.hikes/Ridge/documentaries/documentary.mp4`. The selected plan and checks are saved in `selected.json` and `review.json`. Rebuilding a different story replaces the same trip film. Existing Reels and discovery reservations stay separate. The YAML documentary workflow remains available without `--trip`.

An example treatment follows. Replace the example pitch and moment IDs with real evidence.

```json
{
  "days": ["Day 1", "Day 2"],
  "stories": [{
    "title": "The next ridge",
    "hook": "What could we hear below the trees?",
    "why": "Follow the river sound as the hikers gain height.",
    "ending": "Let the sound return at the crossing.",
    "chapters": [
      {"title": "Below the trees", "purpose": "Introduce the sound", "pitch": "The next bend"},
      {"title": "At the crossing", "purpose": "Reveal the river", "beats": [["bridge-id", "Hold the crossing"]]}
    ]
  }]
}
```

Each chapter uses one ranked pitch title or an ordered list of moment IDs with directions. For exact cuts, add a top-level `moments` object of new IDs with `file`, `key`, `start` and `end`. Story or book-level `shots` can supply headings, subtitles, levels and music gains as in the pilot. Set `font` and optionally `serif` for text. For silent picture, `carry_audio` continues the preceding take, `ambience` accepts a same-day [filename, start seconds] pair, and `silent` intentionally omits source audio.

Use `"complete": true` inside a story to require every included recording. List brief source filenames under `stills` for closing contact sheets. Optional `callbacks` fill free slots in the last sheet with stills from earlier beat IDs. Coverage means each file is represented, with exact intervals recorded in the plan.

The default mix uses location sound. Optional chapter `cues` use existing authorized files relative to the private workspace (for example, `.hikes/Ridge/`). Each cue has `file`, chapter-relative `at`, source `start` and `seconds`. Cues must be ordered, non-overlapping and fit the chapter. Optional story `outro` uses `file` and `start` for the credits, six seconds per page. No media is posted.

### Check the finished film and clean obstructed shots

Hike documentary renders run a visual pass on the exported video. The scanner decodes every frame at reduced resolution. It flags possible lens obstructions, unusual exposure and soft images. It also displays the closing sheets for review. An orange jacket can trigger the same signal as a fingertip, and the scanner can miss gloves or small obstructions. Review the flagged frames and sheets in `documentaries/sanitation/review.html`. Open any flagged image to see the surrounding action. For an existing export of the current timeline, run the check independently.

```sh
memory-curator documentary-builder --trip Ridge --check-film "/path/to/film.mp4"
```

In `documentaries.json`, a shot's `keep_frames` specifies ranges to retain, relative to that shot at 30 fps. The first frame is included and the end is excluded. The report shows the first and last flagged frames inclusively. To remove frames 20 through 70 of a 150-frame view, use `"keep_frames": [[0,20],[71,150]]`. The remaining picture is retimed to keep the scene length, audio and chapter positions unchanged. Use short corrections for cutaways. Replace the source take when a longer section is blocked or the shot has speech or titles. Set a different still time in the story with `"still_edits": {"camera.mp4": {"start": 1.2}}`. Repeat planning and rendering to check the result.

### Keep voices audible under the score

Add the `mix` property to the story object alongside its chapters. Values are in dB.

```json
{
  "mix": {
    "music_db": -20.5,
    "speech_duck_db": -12,
    "ambience_duck_db": -4
  }
}
```

The first setting controls baseline music level. The second lowers the score on subtitled shots or those marked for foreground audio at −19 dB or higher. The third lowers it on intermediate shots down to −24 dB. The score recovers gradually for scenery. Mark speech with the appropriate shot level even when subtitles are omitted. Gaps between cues preserve the location sound.
