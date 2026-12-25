# MemoryCurator

MemoryCurator is a Python media curation engine for trips, reunions, weddings, events, and activity-based memories. It turns raw photos and videos into structured inventories, duplicate-safe manifests, quality-ranked media, story moments, PDF photo albums, selected activity timelines, Instagram reels, and documentary plans.

## Run the skill

Open this checkout in Codex and say **`$memory-curator`** with a trip folder attached or already in the conversation. For a new trip, try `$memory-curator use /path/to/my/trip`. Keep photos and videos where they are. You do not need a special directory structure, configuration file, story titles or day markers.

The [repository skill](.agents/skills/memory-curator/SKILL.md) runs the editor workflow. It inspects the shared capture timeline and contact sheets, chooses stories, makes private drafts, reviews the rendered pictures and sound, fixes defects and delivers a numbered edition in **MemoryCurator Output** inside the trip folder. With enough source material, expect two albums, distinct daily reels and one chaptered documentary. You can ask for just one product or give feedback for a revision.

When multiple trips are plausible, the skill asks which one. Missing camera times or model weights may reduce accuracy. The skill reports gaps and keeps original sound if no soundtrack is available.

## Why This Exists

MemoryCurator started with a familiar post-trip problem: the memories were amazing, but the media folder was chaos. Photos, GoPro clips, phone videos, tour-company shots, screenshots, duplicates, near-duplicates, sideways clips, quiet moments, action scenes, and tiny friend moments were all mixed together.

The real problem is that most tools think in files, while people remember moments. Nobody remembers a trip as `IMG_2623.HEIC` or `GX010679.MP4`; they remember walking to the raft, the first rapid, the ATV tunnel, the beach walk, the waterfall, the dinner table, and the group photo at the end.

MemoryCurator is an experiment in building a reusable curation engine that understands activities, chronology, people, quality, emotion, and story well enough to create albums, reels, timelines, and documentaries without manually reviewing every asset.

For the fuller project story, product thinking, and technical walkthrough, read [Designing an AI That Understands Memories, Not Just Media](docs/MEMORYCURATOR_PROJECT_STORY.md).

## What It Builds

- Media inventory reports.
- Duplicate and near-duplicate review manifests.
- Quality and purpose scores for photos/videos.
- Moment/story databases by activity.
- PDF photo album selections.
- Activity timeline plans and videos.
- Instagram reel edit decisions and rendered reels.
- Documentary story plans and rendered long-form videos.
- Prompt-only phase specs for people who want to use Codex, ChatGPT, or another AI coding assistant.

## Architecture

![MemoryCurator end-to-end flow](docs/MemoryCurator_Flow_Diagram.png)

Editable diagram: [docs/MemoryCurator_Flow_Diagram.drawio](docs/MemoryCurator_Flow_Diagram.drawio)

For the full phase-by-phase design, scoring logic, model details, and roadmap, see [docs/TECHNICAL_DESIGN.md](docs/TECHNICAL_DESIGN.md).

## Optional developer workflow

See [trip production](docs/trip-editions.md) for the skill stages and [hike story tools](docs/hike-stories.md) for detailed editing. A standalone `memory-curator create "/path/to/trip"` makes automatic first cuts without the Codex editor. The command `run-all` in a trip directory prepares plans and `run-all --execute` renders them.

## Legacy phase commands with explicit YAML

`run-all` executes the enabled phases in dependency order. Each phase writes explainable CSV/Markdown reports and machine-readable manifests that the next phase consumes. Original photos and videos are never deleted or moved.

| Phase | What It Does | Key Outputs |
| --- | --- | --- |
| 01 Inventory | Scans enabled activity folders, tags media by folder/activity, captures file metadata, dimensions, duration, and embedded capture time when available. | Inventory CSVs and activity media manifests. |
| 02 Duplicate Detection | Finds exact duplicates, near-duplicate photos, and visually similar videos using hashes, perceptual image matching, and frame sampling. | Duplicate groups, review reports, keeper manifest. |
| 03 Quality Scoring | Scores photos and videos for quality, people visibility, activity fit, album value, reel value, and documentary value. | Quality score CSVs and phase keeper manifest. |
| 05 Story Builder | Groups assets into chronological moments per activity using timing, activity context, and upstream scores. | Moments CSV and story summary reports. |
| 06 Album Builder | Builds one trip-level PDF album selection across activities, emphasizing faces, memories, chronology, diversity, and clean layout. | Album selection reports and rendered PDF album when executed. |
| 07 Video Processing | Analyzes videos for scenes, candidate clips, frame signals, audio signals, transcripts, and timeline metadata. | Scene/clip manifests, frame/audio analysis, thumbnails, timeline rows. |
| 08 Selected Timeline | Chooses the best activity timeline segments in chronological order, removes weak/floor/sideways/repetitive clips, and preserves useful natural audio where configured. | Selected timeline manifests and activity timeline videos. |
| 09 Reel Builder | Converts selected timelines into vertical 9:16 reels with activity-aware pacing, normal/fast sections, transitions, optional audio rules, and duration targets. | Instagram reels and longer highlight reels per activity. |
| 10 Documentary Builder | Assembles long-form trip storytelling from upstream timelines and scores, focusing on narrative flow rather than reselecting raw clips. | Documentary plan, edit decisions, rendered documentary when executed. |

Optional phases such as Media Intelligence can be skipped or extended through configuration. For deeper details on algorithms, scoring, and AI extension points, see [docs/TECHNICAL_DESIGN.md](docs/TECHNICAL_DESIGN.md).

Existing phase configurations remain supported through `memory-curator --config /path/to/trip.yaml run-all`. This optional interface is separate from the skill.

## Prompt-Only Usage

MemoryCurator can also be used as a design/prompt library without running the Python engine.

```bash
memory-curator prompt-guide
```

Prompt docs:

- [docs/PROMPT_ONLY_WORKFLOW.md](docs/PROMPT_ONLY_WORKFLOW.md)
- [prompts/duplicate_detection_phase_1.md](prompts/duplicate_detection_phase_1.md)
- [prompts/quality_scoring_phase.md](prompts/quality_scoring_phase.md)
- [prompts/story_builder_phase.md](prompts/story_builder_phase.md)
- [prompts/album_builder_phase.md](prompts/album_builder_phase.md)
- [prompts/video_processing_engine_phase.md](prompts/video_processing_engine_phase.md)
- [prompts/selected_timeline_phase.md](prompts/selected_timeline_phase.md)
- [prompts/reel_builder_phase.md](prompts/reel_builder_phase.md)
- [prompts/documentary_builder_phase.md](prompts/documentary_builder_phase.md)

## Privacy and Data Safety

Keep media outside the repository. Local analysis, plans, transcripts and drafts live in the ignored `.hikes/` directory. Deliveries are versioned and ignored by Git. Never commit personal media, private configurations or reports. The skill does not post to social accounts.

## Installation Notes

Use Python 3.10 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[discovery]'
```

If you prefer installing dependencies directly:

```bash
pip install -r requirements.txt
```

For Databricks-proxy environments:

```bash
pip install -r requirements-databricks.txt
pip install -e . --no-deps
```

Optional/advanced dependencies include OpenCV, FFmpeg helpers, Pillow/HEIC support, ReportLab, Torch, and OpenCLIP. AI/ML features are optional and configuration-driven.

## Documentation

- [docs/TECHNICAL_DESIGN.md](docs/TECHNICAL_DESIGN.md): full architecture, phases, scoring logic, reports, and roadmap.
- [docs/PROMPT_ONLY_WORKFLOW.md](docs/PROMPT_ONLY_WORKFLOW.md): how to use the phase prompts directly with an AI coding assistant.
- [docs/OPEN_SOURCE_CHECKLIST.md](docs/OPEN_SOURCE_CHECKLIST.md): maintainer checklist before wider launch.
- [CONTRIBUTING.md](CONTRIBUTING.md): contribution workflow and privacy rules.
- [SECURITY.md](SECURITY.md): responsible disclosure and media privacy notes.

## License

Copyright (c) 2026 Arun Wagle.

MemoryCurator is licensed under the [MIT License](LICENSE).
