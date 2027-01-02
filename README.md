# MemoryCurator V2

Turn a folder of photos and videos into a photo book, a reel about one moment, or a complete collection of stories. MemoryCurator runs locally on Apple Silicon Macs and x86-64 Linux. Use the Codex skill for editorial review or the command line for direct control.

[Quick start](#quick-start) · [Without Codex](#appendix-running-without-codex) · [Prompts](#prompts-to-try) · [Troubleshooting](#optional-troubleshooting) · [Agentic flow](#agentic-flow) · [Architecture](#how-v2-works) · [Documentation](docs/README.md) · [Releases](docs/release/README.md)

For phone access on Ubuntu, install the optional [Personal Agent Runtime app](personal_agent/README.md). Choose a collection, type or speak a request, review any increase to the planning allowance and open verified results from your phone.

## Quick start

**Download → Open in Codex → Prompt**

1. **Download** the repository from GitHub using **Code → Download ZIP** and extract it, or clone it with Git.
2. **Open in Codex.** Select the folder containing this README. Keep your photos and videos outside that folder.
3. **Prompt** the skill. Replace the example path with your media folder to create one highlights PDF.

```text
$memory-curator Create just a photo album from "/path/to/my/trip".
```

On the first request, MemoryCurator downloads and verifies its dependencies automatically. You can skip Terminal and project configuration. Allow at least 5 GiB of free space plus room for drafts. Check the [Mac](docs/v2/PRIVATE_MAC.md) or [Linux](docs/v2/PRIVATE_LINUX.md) requirements if needed.

Before production, the skill shows a [whole-run estimate](docs/v2/AUDIO.md#what-a-prompt-costs) for assistant tokens and additional API charges. The default budget is **$10 per run**. If the planning allowance exceeds it, production pauses for a budget increase or cancellation. When the assistant model is unknown, a clearly labeled reference model supplies the estimate. Sending audio always requires separate permission.

Ask **“What did my last MemoryCurator run cost?”** or **“Show my monthly usage.”** [Local PostgreSQL history](docs/v2/AUDIO.md#usage-history-and-calibration) groups measured tokens by run, date and model. Future estimates learn from comparable completed production turns. Missing history stays unpriced.

## Prompts to try

Use the parent folder of your media. Phone and camera files can stay in separate subfolders.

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

## Appendix: Running without Codex

### Cursor and other IDEs

Open the repository root in a local agent session that can read your media and run terminal commands. In [Cursor](https://cursor.com/changelog/2-4) or [VS Code with GitHub Copilot](https://code.visualstudio.com/docs/agent-customization/agent-skills), type `/` in chat and look for `memory-curator`. If listed, select it and add your request.

```text
/memory-curator Create just a photo album from "/path/to/my/trip".
```

Skill discovery varies by agent and version. If the skill is missing, try pointing the agent directly to the instructions.

```text
Read and follow .agents/skills/memory-curator/SKILL.md to create just a photo album from "/path/to/my/trip".
```

Check your agent’s data-sharing settings before giving it access to private media. For video review, the agent also needs to inspect the relevant frames and audio. If your editor has no agent, use its integrated terminal.

### Prefer Terminal?

No IDE or AI assistant is required. Open a terminal in the extracted repository on a supported Mac or Linux machine. Replace the example path and run this command for one highlights PDF. The first run installs dependencies automatically.

```sh
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/my/trip" --request "a photo album"
```

For video, the [skill](.agents/skills/memory-curator/SKILL.md) handles the editorial work between stages. A direct CLI run may stop at a first cut. See [product choices and staged commands](docs/trip-editions.md).

## Optional troubleshooting

The studio automatically removes its managed scratch files. After an interrupted run, you can [preview and reclaim temporary storage](docs/v2/CONTROLS.md#temporary-storage).

If the first run fails, check your system prerequisites.

- [Apple Silicon Mac](docs/v2/PRIVATE_MAC.md) requires macOS 14 or newer and Apple’s command line tools. If missing, run `xcode-select --install`. The first download is about 343 MB.
- [Ubuntu Linux](docs/v2/PRIVATE_LINUX.md) requires a regular account on 22.04, 24.04 or 26.04 x86-64, Python 3.10+, curl, tar, OpenSSL, libseccomp2 and Landlock ABI 3 or newer. The first download is about 411 MB.

Both commands below are optional. Run them from the repository folder in Terminal on either platform.

**Check the installation** with `doctor`. A state of `verified` means the installed runtime passed validation. A state of `absent` is normal before the first request.

```sh
/usr/bin/python3 -IB scripts/private_studio.py doctor
```

**Preinstall dependencies** with `setup` if you want to finish the download before your first request.

```sh
/usr/bin/python3 -IB scripts/private_studio.py setup
```
