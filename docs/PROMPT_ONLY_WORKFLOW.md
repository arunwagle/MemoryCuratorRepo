# Using the MemoryCurator prompts

Use these specifications to adapt a phase, port it to another language or design your own pipeline. You can read them without installing Python. For an actual trip, start with the [repository skill](../.agents/skills/memory-curator/SKILL.md).

## Choose a prompt

The eight prompts cover the configured pipeline. Inventory and duplicate detection share one prompt. Media Intelligence and Time Capsule are documented in the [technical design](TECHNICAL_DESIGN.md#workflow-phases).

| Prompt                                                                         | Expected result                                         |
| ------------------------------------------------------------------------------ | ------------------------------------------------------- |
| [Inventory and Duplicate Detection](../prompts/duplicate_detection_phase_1.md) | Duplicate groups, review queue, keeper manifest         |
| [Quality Scoring](../prompts/quality_scoring_phase.md)                         | Purpose-specific quality scores and manifest            |
| [Story Builder](../prompts/story_builder_phase.md)                             | Moment database by activity                             |
| [Album Builder](../prompts/album_builder_phase.md)                             | Album selections and PDF export design                  |
| [Video Processing](../prompts/video_processing_engine_phase.md)                | Scene, clip, frame, audio, transcript, timeline reports |
| [Selected Timeline](../prompts/selected_timeline_phase.md)                     | Master activity timeline selections                     |
| [Reel Builder](../prompts/reel_builder_phase.md)                               | Instagram/highlight reel edit decisions                 |
| [Documentary Builder](../prompts/documentary_builder_phase.md)                 | Long-form story plan and render decisions               |

## Give the agent context

Share the relevant prompt, a sample folder layout, expected reports and any configuration constraints. Use fictional paths and synthetic examples. Sections marked as future extensions describe design ideas.

```text
Implement the attached MemoryCurator phase for multiple trips.
Preserve every original file. Use source-relative paths in reports.
Explain the inputs and outputs, including any upstream manifests.
Keep drafts, caches and personal information out of version control.
Include a dry run where applicable and tests with synthetic inputs.
Document the commands, defaults and any differences from the specification.
```

## Run the existing implementation

Follow the [setup instructions](../CONTRIBUTING.md#development-setup). From the checkout, list the prompts or prepare private plans for a trip.

```sh
memory-curator prompt-guide
memory-curator create "/path/to/trip" --plan-only
```

See [Trip editions](trip-editions.md) for the automatic workflow and [configured commands](TECHNICAL_DESIGN.md#configured-phase-commands) for existing YAML projects.
