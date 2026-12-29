# MemoryCurator V2

Turn a folder of photos and videos into a photo book, a reel about one moment, or a complete collection of stories. MemoryCurator runs locally on Apple Silicon Macs and x86-64 Linux. Use the Codex skill for editorial review or the command line for direct control.

[Quick start](#quick-start) · [Prompts](#prompts-to-try) · [Agentic flow](#agentic-flow) · [Architecture](#how-v2-works) · [Documentation](docs/README.md) · [Releases](docs/release/README.md)

## Quick start

Download a trusted ZIP of this repository and extract it, or clone it with Git. Keep your photos and videos outside the checkout. Open Terminal in the repository folder.

### Mac

Use macOS 14 or newer on Apple Silicon with Apple’s command line tools installed. If needed, run `xcode-select --install` and finish installation first.

```sh
/usr/bin/python3 -IB scripts/private_studio.py setup
/usr/bin/python3 -IB scripts/private_studio.py doctor
```

Allow about 343 MB of downloads. macOS Keychain stores the local database credentials. [Mac setup and troubleshooting](docs/v2/PRIVATE_MAC.md)

### Linux

Use a regular account on Ubuntu 22.04 or 24.04 x86-64. You need Python 3.10+, curl, tar, OpenSSL, libseccomp2 and a kernel with Landlock ABI 3 or newer. Older Ubuntu kernels may need an update.

```sh
/usr/bin/python3 -IB scripts/private_studio.py setup
/usr/bin/python3 -IB scripts/private_studio.py doctor
```

Allow about 411 MB of downloads. Linux stores local database credentials in owner-only files. [Linux setup and troubleshooting](docs/v2/PRIVATE_LINUX.md)

Both platforms need at least 5 GiB free for setup, plus room for drafts. Look for `"state": "verified"` in the doctor result. The first production can also run setup automatically. No project configuration or cloud account is required.

## Prompts to try

Open the repository in Codex. Copy one prompt and replace the example folder with the parent folder of your media. Phone and camera files can stay in separate subfolders.

**Make one highlights PDF**

```text
$memory-curator Create just a photo album from "/path/to/my/trip".
```

**Find one activity across the trip**

```text
$memory-curator Make one Instagram reel of all the pushups we did across every day in "/path/to/my/trip". Open with the funniest one.
```

**Create only the daily slideshows**

```text
$memory-curator Use "/path/to/my/trip" for a floating photo slideshow per day. Use a different upbeat track for each day.
```

**Make the full collection**

```text
$memory-curator Use the photos and videos in "/path/to/my/trip" to make all applicable editions.
```

The full workflow can produce highlights and complete photo books, scored daily slideshows, daily reels, a chronological timeline, one chaptered documentary and a searchable Time Capsule. Missing footage, music rights or review evidence can hold an individual product.

### Prefer Terminal?

For one highlights PDF, run this from the repository on either platform.

```sh
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/my/trip" --request "a photo album"
```

For video, the [skill](.agents/skills/memory-curator/SKILL.md) handles the editorial work between stages. A direct CLI run may stop at a first cut. See [product choices and staged commands](docs/trip-editions.md).

## What changed since V1?

V1 could rank shots, render recipes and check individual files. It relied on the editor to coordinate the work. Three gaps shaped V2.

- **Agent coordination.** V1 had no shared process for comparing evidence-backed stories and independently reviewing the chosen cut. In V2 the skill directs the edit and the runtime checks the plan.
- **Cost estimates.** V1 lacked a common way to quote paid work and enforce a spending limit. V2 previews the cost of [optional GoPro transcription](docs/v2/AUDIO.md#optional-gopro-audio-evidence) and requires approval for that audio and a cap. Normal private runs allow no paid calls.
- **Guardrails.** V1 checks varied by phase. V2 limits permissions and resources per job, isolates rendering and ties delivery to the reviewed revision.

[Compare V1 and V2, including memory and recovery](docs/v1/README.md)

## Agentic flow

For reels, timelines and documentaries, the [Executive Producer](memory_curator_engine/studio/editor.py) acts as the **supervisor**. It coordinates local specialist tools that propose a story, shape the edit and critique the result. The skill makes the editorial choice. The runtime controls permissions, budgets and delivery.

![The Executive Producer supervises story planning, edit direction and independent critics. Their results inform editorial review before the runtime verifies delivery.](docs/V2_agentic_flow.png)

[Editable draw.io file](docs/v2/agentic_flow.drawio) · [How delegation works](docs/v2/decisions/ADR-002.md)

For example, if a proposed reel repeats the same scene, a critic can flag it. The supervisor can try a different cut within the revision limit. If the problem persists, the studio holds the reel for review.

## How V2 works

![MemoryCurator V2 architecture from request through local services, media analysis, editorial review and verified private delivery](docs/MemoryCurator_Flow_Diagram.png)

[Full-size diagram](docs/MemoryCurator_Flow_Diagram.png) · [Editable draw.io file](docs/MemoryCurator_Flow_Diagram.drawio) · [V2 architecture and source map](docs/v2/README.md)

1. **Select the scope.** The skill or CLI identifies the collection and requested products. Temporal coordinates the work. PostgreSQL stores decisions and progress.
2. **Find the material.** The engine orders media by capture time, skips exact duplicates, flags similar shots and scores quality. Available models add scene and speech clues.
3. **Build and review.** The editor checks the originals, compares story options and reviews the results. Isolated workers render drafts. A failed check can send one product back for revision.
4. **Deliver privately.** The studio verifies the source and reviewed files before copying approved outputs to `MemoryCurator Output/Edition 01/` inside your collection. New revisions get new numbers.

Originals stay in place. Nothing posts to social media. Optional paid transcription needs separate approval for the audio and cost. Keep the Time Capsule private because it may include names, conversations and location details.

[Documentation](docs/README.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [License](LICENSE) · [Third-party notices](NOTICE.md)
