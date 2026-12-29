# Designing an AI That Understands Memories, Not Just Media

[V1 architecture](README.md) · [Run V2 today](../../README.md#quick-start)

I built the first version of MemoryCurator in about a week. This is how a folder of vacation photos became a reusable workflow for trips, albums, reels and documentaries.

## 1. Why I Built It

This started as a very personal problem. I went to Bali with my engineering friends, and the trip quickly became a greatest-hits album of bad jokes, old stories, rafting splashes, ATV mud, beach walks, waterfalls, temples, rice fields, restaurants, and Savaya nights.

Then I went to India to spend time with my parents. Somewhere between family time and trying to make a simple reel, I opened the media folder.

**That folder did not look like a vacation. It looked like a production backlog.**

There were iPhone photos, GoPro videos, Meta glasses clips, tour company photos, rafting videos, ATV clips, beach shots, restaurant photos, waterfall videos, and hundreds of small friend moments in between. The trip was amazing. The media folder was chaos.

I wanted three things: **a beautiful photo album, Instagram-style reels for each activity, and longer timeline/documentary-style videos** that captured the real feeling of the trip.

The problem was time. I did not want to manually inspect every photo and video, remove duplicates, find the best faces, identify the right moments, slice clips at the right timestamps, preserve chronology, and then create albums and reels by hand.

So I asked myself a simple question: **Can I use AI, prompt engineering, and product thinking to build a reusable media curation engine in a week?**

That became **MemoryCurator**.

## 2. The Problem

**Most media tools think in files. People do not.**

Nobody remembers a trip as `IMG_2623.HEIC`, `GX010679.MP4`, or `IMG_2255.MOV`. We remember moments: reaching the rafting center, putting on helmets, walking down to the river, the first rapid, the big splash, the ATV tunnel, the muddy turns, the beach walk, the waterfall, and the group photo at the end.

**That difference matters.** If a system optimizes only for sharpness, smiles, duration, or file metadata, it creates media that feels technically correct but emotionally flat.

A rafting reel should not feel like this: **arrival, friends standing, river, smile, selfie, water, lunch, bye.** That is a travel slideshow.

It should feel like rafting: **quick setup, walking to the raft, first rapid, big splash, GoPro POV, friends screaming, another rapid, waterfall, celebration, group closing.**

That became the real product question: **How do you build software that understands why the memory matters, not just what media files exist?**

## 3. Product Thinking

The first design decision was to treat **MemoryCurator as a product, not a script.** Original media should never be deleted or moved. Every phase should generate reports, manifests, or curated outputs that point back to the original source. The system should support one activity at a time, such as rafting first and ATV later, and also support a full trip run once all activities are ready.

The second decision was to make the system **activity-aware.** Rafting, ATV, beach, restaurants, temples, waterfalls, and night clubs should not be scored the same way.

Rafting should maximize water, rapids, splashes, group reactions, GoPro-style action, and adventure energy. ATV should maximize mud, speed, tunnel shots, water crossings, turns, and slopes. Beach should optimize more for people, group moments, scenic beauty, natural chronology, and clean faces.

This became the idea of **Activity Intelligence.** Instead of one generic media score, each activity gets a profile. That profile influences quality scoring, selected timelines, reels, and documentary planning.

The third decision was to separate outputs by purpose. Album Builder optimizes for people, memories, faces, emotion, and photo diversity. Reel Builder optimizes for movement, clarity, energy, pacing, chronological flow, vertical composition, and activity-specific highlights. Documentary Builder optimizes for story, continuity, chapters, emotional rhythm, and narrative flow.

**The same asset can be excellent for one output and wrong for another.**

## 4. Architecture

The repository skill `$memory-curator` takes a trip from original media through planning, review and delivery. It reads capture times and optional spoken markers, inspects contact sheets and edits private drafts before delivering a numbered edition. The Python engine also retains its configurable phase commands for existing workflows.

![The MemoryCurator agent plans, reviews and delivers a trip](../V2_current.png)

The skill stores plans, transcripts, review sheets and rendered drafts in the private `.hikes/` workspace. The trip's `MemoryCurator Output/` directory contains finished editions. The optional phase commands keep their separate report layout.

That separation keeps the **original media immutable** and makes the pipeline **explainable.** If a generated reel has a bad clip, I can inspect the selected timeline and see the source video, timestamp, score, tags, and selection reason.

## 5. AI Workflow

The most useful pattern was not **“ask AI to build everything.”** The useful pattern was: design the phase, write the prompt/spec, implement the module, run it on real media, review the output like a product user, tighten the algorithm, cache expensive analysis, and repeat.

I used Codex as the engineering partner to move quickly from design to implementation. But the quality came from turning each vague idea into a clear product contract.

For example, **Duplicate Detection is not just “find duplicates.”** It has to find exact duplicates, near-duplicate photos, visually similar videos, and produce a keeper manifest without deleting originals.

**Selected Timeline is not just “pick video clips.”** It has to inspect videos, reject boring setup/floor/sideways clips, preserve chronology, identify action windows, include faces when people matter, cache frame audits, preserve natural audio when useful, and generate a master timeline that Reel Builder can consume.

**The stack is intentionally hybrid: deterministic Python first, AI where semantics matter.**

The deterministic layer uses Python standard libraries for file scanning and manifests, Pillow and pillow-heif for images and HEIC support, ImageHash for perceptual photo similarity, OpenCV for frame sampling and video introspection, FFmpeg through imageio-ffmpeg for rendering, librosa and soundfile for audio analysis, and ReportLab for PDF album generation.

The skill uses local CLIP and Whisper models when available. On supported Macs, Apple Vision can detect people and read text in images. The configurable pipeline also supports **OpenCV YuNet face detection, OpenCLIP with PyTorch for semantic frame embeddings, and configurable transcription backends.** The current OpenCLIP setup uses `ViT-B-32` with the `openai` pretrained checkpoint.

**OpenCLIP helps with a specific problem:** deterministic signals can say a frame is sharp, bright, and has motion, but they may not know whether two clips are semantically the same kind of moment. Selected Timeline can sample representative frames, encode them with OpenCLIP, compare embeddings, and reduce repeated views with similar compositions. Visual similarity cannot establish identity.

Model loading is configurable. YuNet is stored locally in the repo. OpenCLIP weights are managed by the `open_clip` and PyTorch stack, and the first run may download model weights through Hugging Face Hub or OpenCLIP’s configured source depending on the installed package version. For privacy and reproducibility, the config can disable implicit Hugging Face tokens and point to a local checkpoint path.

**Caching is critical.** MemoryCurator caches segment frame audits, OpenCLIP semantic embeddings, audio analysis windows, and transcript outputs. This makes iteration practical because scoring rules can change without reprocessing every frame from scratch.

## 6. Why a quality score alone falls short

The best media depends on the activity. A slightly shaky GoPro splash may be the best rafting moment. A clean group selfie may be perfect for an album but boring for a reel. A conversation clip may be useless for Instagram but valuable for a documentary. A dark restaurant photo may not score high technically, but it may capture the exact friendship moment you want to remember.

MemoryCurator asks different questions: What activity is this? What is the purpose of this output? What makes this activity memorable? Is this clip in the right chronological place? Is this scene visually distinct from the previous scene? Is there a usable face when the clip is person-focused? Is the audio part of the memory or noise to suppress?

Those questions make the system feel less like a generic editor and more like a **memory-aware curator.**

## 7. Designing MemoryCurator

The [technical design](REFERENCE.md) describes all eleven phases. Here’s what each one contributes to the trip.

| Phase                  | What I wanted to preserve                                                                                                          |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------- |
| 01 Inventory           | The order of events, even when copying files changed their modification dates.                                                     |
| 02 Duplicate detection | One working copy of each exact match and a chance to review similar shots with different expressions or sound.                     |
| 03 Quality scoring     | Different priorities for a photograph, a short reel and a long story.                                                              |
| 04 Media intelligence  | Clues from scenes, people, signs and speech. I still check the original before naming a place or quoting someone.                  |
| 05 Story builder       | A reason to connect the approach, the challenge and the payoff.                                                                    |
| 06 Album builder       | A short book to share and a fuller collection with quieter moments.                                                                |
| 07 Video processing    | Usable excerpts with enough context to catch an obstruction or a cut in the middle of a sentence.                                  |
| 08 Selected timeline   | A way to replay the trip in order with the sounds we heard.                                                                        |
| 09 Reel builder        | Distinct stories from the same day. The skill defaults to widescreen drafts. The configured pipeline also supports vertical reels. |
| 10 Documentary builder | One film that connects all the days through chapters.                                                                              |
| 11 Time Capsule        | A private, searchable record of previews, notes and conversations that might never make a final cut.                               |

For a waterfall outing, the order matters. I want to see the approach, the reveal and the group’s reaction. If the edit returns to the approach after the reveal, the story can feel like it has started over. That’s the kind of decision I check when reviewing a draft.

## 8. Lessons Learned

The biggest lesson is that **AI products still need product thinking.** AI helped me move fast, but the quality improved only when the product goals became precise.

**“Create a reel” is vague.** “Create a rafting reel where most of the video is water adventure, rapids, splashes, GoPro POV, group reactions, and waterfall moments, in chronological order, with natural water audio preserved and unwanted GoPro command phrases muted” is much better.

The second lesson is that **deterministic systems and AI systems work well together.** Rules are excellent for file safety, manifests, chronology, folder-based activity tags, CSV contracts, reproducible scoring, cache keys, and rendering decisions. AI is better for semantic scene understanding, moment classification, captioning, story summaries, similarity search, emotion detection, and natural-language search.

The third lesson is that **every AI workflow needs inspectability.** If the system picks a bad clip, I need to know why. That is why MemoryCurator writes reports, candidates, edit decisions, selected manifests, scores, and rejection tags.

The fourth lesson is that **media curation is not one problem.** It is many product problems stacked together: duplicate detection, quality scoring, face detection, activity understanding, timeline selection, semantic similarity, audio filtering, reel pacing, album layout, and documentary storytelling.

## 9. Try it on your own trip

Open the [MemoryCurator repository](https://github.com/arunwagle/MemoryCuratorRepo) in Codex and follow the [quick start](../../README.md#quick-start). A folder is enough to get started. The optional YAML workflow gives developers control over activity profiles, model paths and rendering rules.

## 10. What I want to improve

I’d like to improve local scene descriptions, make similar moments easier to find across large collections and give people a simpler way to review a cut before the final render.

The original test still matters most to me. When I watch the rafting video, can I hear my friends laughing after the biggest rapid?
