# MemoryCurator

Turn a folder of photos and videos into photo books, daily reels, a widescreen timeline, one documentary and a searchable trip archive.

## Start in Codex

Open this repository in Codex. Give the agent the folder containing your trip and ask it to run the [MemoryCurator skill](.agents/skills/memory-curator/SKILL.md).

```text
$memory-curator Use the photos and videos in "/path/to/my/trip".
```

Replace the example path with your folder. Phone photos and GoPro clips can stay in separate subfolders. The agent uses capture times and any spoken day markers it finds. You don’t need to sort files, label days or write a configuration file.

## Ask for one thing

Ask the skill for a photo album to get just `Highlights.pdf`, or a complete photo album for just `Complete.pdf`. The full collection workflow remains the default for an unrestricted trip request.

For a custom reel try “Make an Instagram video of all the pushups we did during the trip.” The skill reviews candidates across days, checks each action against its source and compares story orders. The optional local visual model ranks sampled moments. A candidate still needs editorial confirmation. Missing evidence or no confirmed matches holds the reel.

The private CLI accepts one request at a time. Repeat the same request through plan, review and delivery. The skill handles those stages and editorial decisions for you.

```sh
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/collection" --request "a photo album" --stage plan
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/collection" --request "a reel about pushups" --stage plan
```

## Private use on Linux

On an x86-64 Ubuntu workstation, open a trusted checkout and run the same [skill](.agents/skills/memory-curator/SKILL.md) or start with a plan.

```sh
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/your/collection" --stage plan
```

See the [Linux setup and verification guide](docs/v2/PRIVATE_LINUX.md) for kernel requirements, offline setup, credentials and review. The [host diagram](docs/V2_private_hosts.png) shows where the platforms differ.

## Private use on Apple Silicon

Download a trusted copy of this repository and open the extracted folder in Terminal. With macOS 14 or later and Apple's command line tools installed, run the following command.

```sh
/usr/bin/python3 -IB scripts/private_mac.py create "/path/to/your/collection"
```

Setup is automatic. The first run needs about 343 MB of downloads and 5 GiB of free space plus room for your media. No Apple developer membership or cloud account is required. The private Mac command and repository skill use the V2 studio with local PostgreSQL, Temporal and Keychain. Renderers work offline.

**For reviewed video, use the skill.** A direct CLI request without a grounded story leaves narrative first cuts in the private workspace. The current Mac profile holds audible mixes without verified speech analysis. It can deliver eligible books and archives independently. See the [Mac workflow and limitations](docs/v2/PRIVATE_MAC.md).

<details>
<summary>First run on a new computer</summary>

Use Python 3.10 or newer. The agent can set up the project for you. To install it yourself, run these commands from the repository root on macOS or Linux.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[discovery]'
```

The skill may download speech and vision models on the first run. If a model is unavailable, the agent reports which checks it couldn’t perform. See [Trip editions](docs/trip-editions.md) for standalone CLI commands.

</details>

## What you get

The agent builds the editions your footage supports. Find them in `MemoryCurator Output/Edition 01/` inside your trip folder. An unchanged V2 retry checks and reuses the existing edition. A new delivery receives a new number.

| Edition            | What’s inside                                                                          |
| ------------------ | -------------------------------------------------------------------------------------- |
| Photo books        | `Highlights.pdf` for a quick look and `Complete.pdf` for the full selection            |
| Daily reels        | Different stories from each day when there’s enough distinct footage                   |
| `Timeline.mp4`     | Widescreen excerpts in capture order with the original sound                           |
| `Documentary.mp4`  | One film with chapters connecting the whole trip                                       |
| `Time Capsule.zip` | A private memory book, previews and searchable indexes. Unzip it and open `index.html` |

**Want just one thing?** Try `$memory-curator Make only the photo books for this trip.`

**Want a revision?** Try `$memory-curator Give the Day 1 climb more time and hold the wide shot at the summit.`

## How it works

The agent plans each edition using the steps below. The diagram also shows how it reviews and delivers the results.

| Step                | What it does                                                                                                               |
| ------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Inventory           | Lists photos and clips from each camera and puts them in capture order.                                                    |
| Duplicate detection | Skips exact copies and flags similar shots for review. A second recording may have better sound or a different expression. |
| Quality scoring     | Checks sharpness, exposure and stability, then ranks each file for different uses.                                         |
| Media intelligence  | Looks for people, scenery and signs, and transcribes speech when local models are available.                               |
| Video processing    | Finds usable excerpts and flags problems such as a hand covering the lens.                                                 |
| Story builder       | Chooses moments for distinct daily stories and connects the days into one documentary.                                     |

The agent then **reviews private drafts** for missing days, repeated footage, awkward crops and audio issues. It fixes problems and checks the revised drafts again. Before delivery, MemoryCurator verifies that the sources and reviewed files still match.

![The Codex agent runs the skill, plans stories from the media, builds five types of output, repeats review after fixes and delivers a verified edition.](docs/MemoryCurator_Flow_Diagram.png)

[Edit the workflow diagram in draw.io](docs/MemoryCurator_Flow_Diagram.drawio) · [Mac reel and timeline checks](docs/v2/LONG_FORM.md#runtime-controls)

## Privacy and originals

The compatibility CLI uses `.hikes/` in its working directory. Linux V2 uses `~/.local/share/memory-curator/installation/studio/`. Mac V2 stores plans, drafts and reviews under `~/Library/Application Support/MemoryCurator Source/installation/studio/`. It leaves originals in place and never posts to social media.

**Keep the Time Capsule private.** It can contain names, sign text and conversations. It includes previews and references, so keep your original media and backups.

## Explore further

[V2 architecture and roadmap](docs/V2_DESIGN.md) · [Detailed diagrams](docs/v2/README.md) · [R0 compatibility plan](docs/R0_COMPATIBILITY_PLAN.md)

[Workflow and CLI](docs/trip-editions.md) · [Technical design](docs/TECHNICAL_DESIGN.md) · [Project story](docs/MEMORYCURATOR_PROJECT_STORY.md)

[Prompt library](docs/PROMPT_ONLY_WORKFLOW.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md) · [MIT license](LICENSE) · [Third-party notices](NOTICE.md)
