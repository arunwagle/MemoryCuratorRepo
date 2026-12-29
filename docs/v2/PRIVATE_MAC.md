# Private collections from a Mac source checkout

Use a trusted GitHub checkout or extracted source ZIP containing [the launcher](../../scripts/private_mac.py). These instructions apply to Apple Silicon and macOS 14 or newer. Linux remains unverified. No Apple Developer Program membership, Go installation, Docker, configuration file, hosted AI account or separate database installation is required.

## Make a collection

Open Terminal in the extracted repository. If the Apple command line tools are missing, install them once with `xcode-select --install`. You need those tools for Python 3 and Swift. Then run one command.

```sh
/usr/bin/python3 -IB scripts/private_mac.py create "/path/to/your/collection"
```

You can add `--only slideshows`, `--only albums`, `--only reels`, `--only timeline`, `--only documentary` or `--only capsule`. The skill can use the usual `--stage plan`, `--stage review` and `--stage deliver` sequence. Keep the folder, scope and launcher consistent across stages.

- On first use, the launcher downloads about 343 MB of pinned dependencies. Allow 5 GiB free for setup plus working space for your media. Verified downloads can be reused. Interrupted setup leaves the active installation untouched.
- Dependencies and private workspaces live under `~/Library/Application Support/MemoryCurator Source/`. The source checkout remains necessary. The launcher verifies the runtime, acquires a private lease and starts PostgreSQL and Temporal. Keychain stores the database credentials. Renderers run without provider credentials or network access and can write only to the product workspace and the null device. Services stop at the end of the invocation.
- Find finished files in `MemoryCurator Output/Edition 01/` under the collection. An identical replay verifies the original edition. A new reviewed revision uses a new number. The media engine can hold a draft for inspection. Read its printed workspace and review messages. Keep outputs private. This build has local conformance checks. Independent subjective quality calibration and verified speech censorship remain outstanding. Check voices, captions, faces and archive contents before sharing.
- Use `/usr/bin/python3 -IB scripts/private_mac.py doctor` to verify the installed runtime. This checks files and dependencies only. It does not assert service health or release qualification.
- For a first offline installation use `/usr/bin/python3 -IB scripts/private_mac.py --archive /path/to/probe.zip setup` with a [matching dependency archive](R1_CHECKPOINT_A.md). Later invocations reuse that installation.

## Trust and upgrades

The operator trusts the checkout, including its source, dependency URLs and hashes. Verify the repository origin and revision. Anyone who can replace the checkout or control your account can change what runs. A local manifest detects accidental changes and does not prove publisher identity. The installer checks hashes and lengths against the checkout lock, prepares a separate generation and only promotes a complete build. An incompatible lock or changed runtime stops execution. Preserve the installation and review migration before switching versions. Never remove quarantine attributes or turn off Gatekeeper.

For a distributed executable, follow [the separate Mac release procedure](MAC_RELEASE.md) and [Apple's guidance on downloaded software](https://support.apple.com/en-us/102445). Public release trust, TUF signatures, notarization and independent qualification remain separate from a private build.

## Plan, review and deliver

The [skill](../../.agents/skills/memory-curator/SKILL.md) and repository CLI enter the same [V2 coordinator](../../memory_curator_engine/studio/coordinator.py) on Apple Silicon. Run from the project root or use the repository virtual environment. A standalone wheel without the source launcher and other platforms retain the compatibility path. The launcher does not automatically import legacy edits. Keep the same source and product scope for all stages.

```sh
/usr/bin/python3 -IB scripts/private_mac.py create "/path/to/your/collection" --stage plan
/usr/bin/python3 -IB scripts/private_mac.py create "/path/to/your/collection" --stage review
/usr/bin/python3 -IB scripts/private_mac.py create "/path/to/your/collection" --stage deliver
```

1. Planning records the source snapshot and opens a separate editable workspace for each product. The JSON response lists each location. Keep the evidence catalog intact. For narrative products, the agent inspects the shots, compares alternatives, records observations and selects an order in `story-proposal.json`. The chosen beats must exactly match the edit. See the [compiler](../../memory_curator_engine/studio/contracts.py).
2. Review copies the editable work into a revision keyed by the plans and policy. The worker validates the evidence bindings, compiles `render-plan.json`, renders and verifies the results. Edit the original plan workspace to request a revision. Do not edit delivered files or their review snapshots.
3. Delivery rechecks the sources, decisions, audio and rendered bytes. The [five local checks](../../memory_curator_engine/studio/assess.py) record measurements, including day and shot coverage, sampled frames or contact sheets, decoded audio, source matches and output counts. These are binary checks. They do not measure artistry or replace editorial inspection. The [edition exporter](../../memory_curator_engine/studio/edition.py) records intent before copying and verifies the numbered directory before recording the final receipt.
4. An unchanged retry checks the existing files. Missing or conflicting published bytes stop the affected delivery. A changed plan produces a distinct revision. Each approved product also retains its internal studio copy.

The direct command combines the stages. It cannot infer an editorial review. A heuristic narrative remains a draft until the agent records a new grounded decision. Missing required audio coverage also blocks delivery. Exit status 3 signals a hold or incomplete delivery. Inspect the JSON for product status, reason and paths. Other eligible products may finish. No command posts externally. The production workers have zero API budget. Only the separate, explicitly authorized transcription command below can spend money.

The older `draft` and `deliver` actions use the same coordinator. Explicit `deliver` takes trusted operator assessments on standard input. Use the normal skill workflow for everyday runs. No user-authored configuration or scores are required by the skill.

### Correcting a camera clock

When clocks disagree, verify day boundaries against independent evidence before editing the narrative. In the editable plan, keep the original catalog unchanged. Record the catalog revision in `chapter-review.json` under `catalog`, identify the versioned `editor`, explain the `basis` and supply `days` keyed by every source SHA-256 represented in the original moments. Each value is a day number from 1 through 366 or `null` to omit the entire asset from this story. Keep the source and moment day labels consistent in `knowledge.json` and rebuild the proposals and edit order. The compiler rejects partial mappings, changes to the cataloged shot times, stale revisions and inconsistent day labels. The review is bound to the resulting render plan. This does not rewrite capture metadata or remove originals.

## Optional GoPro audio evidence

Run the following from the trusted repository. The preview scans only top-level GX and GH clips with six digits and an MP4 extension. It decodes a single audio track locally and skips trackless clips. Inspect the scope and estimate before granting access.

```zsh
/usr/bin/python3 -IB scripts/private_mac.py transcribe "/path/to/GoPro"
```

Use Keychain Access to create a generic password named `MemoryCurator.OpenAI` under your macOS short account name. Paste the full project key in the password field. Avoid entering a long project key with the Terminal password prompt because some versions truncate it. Choose **Allow** for a single read when macOS asks. Never put a key in chat, arguments or a repository file.

After obtaining explicit consent for the voices, provider and budget, substitute the preview digest and approved whole cents (1–100).

```zsh
/usr/bin/python3 -IB scripts/private_mac.py transcribe "/path/to/GoPro" --approve-scope DIGEST --max-cents 100
```

The [adapter](../../memory_curator_engine/studio/transcription.py) checks decoded audio against the quote. It sends mono WAV chunks of up to ten minutes with a generic filename to [GPT-Transcribe](https://developers.openai.com/api/docs/models/gpt-transcribe). Video, source names and metadata stay local. The budget uses a dated per-minute rate with a rounding allowance. It limits estimated work per scope, without controlling provider billing. An expired rate card blocks new requests. Receipts and private transcript text live under `~/Library/Application Support/MemoryCurator Source/<scope>/`. Incomplete receipts require reconciliation before retry. Protect that folder and keep it out of Git.

Transcripts are untrusted evidence. They do not establish speaker identity, precise speech boundaries or clearance for delivery. For a fully auditioned mix a trusted editor can add `audio-review.json` to the original plan workspace. Each output name maps to schema 1, method `full-listen`, the decoded mix digest and contiguous spans with increasing `end_ms`, language and kind. Use `mask-overlap` to suppress unclear conversations. Review the result for audible gaps. Missing coverage or a different mix blocks the review. See [audio decisions](../../memory_curator_engine/studio/audio.py).

## Review voices and final mixes

The skill manages these steps. No user configuration file is required. From the repository CLI, `transcribe`, `speech-review` and `audio-preview` use the same private Mac launcher.

1. After authorized transcription, run `/usr/bin/python3 -IB scripts/private_mac.py speech-review COLLECTION`. Use one matching private cache. The optional local recovery pass needs an existing checkout discovery environment and a locally cached and hash-verified Faster Whisper Small snapshot or the Tiny fallback. It runs offline and records local hypotheses and speech activity windows separately from provider responses. An empty segment list never establishes silence.
2. In the returned private workspace, listen to the audio associated with each candidate. Copy the returned evidence revision into `speech-decisions.json`. Key each excerpt list by its record digest from `speech-candidates.json`. The four fields are chunk-relative start and end seconds, heard text and language code. Use `mul` for a mixed-language excerpt. A listening window can include additional unquoted dialogue. These are editorial references, not word-aligned subtitles.

```json
{
  "schema": 1,
  "reviewer": "listening-editor-v1",
  "evidence": "<evidence revision>",
  "excerpts": {
    "<record digest>": [[2.1, 4.8, "Day three starts here.", "en"]]
  }
}
```

3. Repeat `speech-review` to validate. Replan with the same collection path. The [speech compiler](../../memory_curator_engine/studio/speech_review.py) binds decisions to source bytes, decoded chunk, offset and reviewer revision. Corrections produce a new production identity. Only accepted excerpts are searchable in the private archive when this review is active. Rejected suggestions remain local. A shot option such as `"speech_window": [2.0, 5.0]` must overlap its original moment, contain a reviewed line and fit within 14 seconds of the recording.
4. Run `/usr/bin/python3 -IB scripts/private_mac.py audio-preview PLAN_WORKSPACE` after editing each narrative. The [preview tool](../../memory_curator_engine/studio/audio_preview.py) writes AAC files and a timing manifest outside the plan. Listen to every mix and save `audio-review.json` in the original plan. Map each export name to `schema` 1, `method` of `full-listen`, the manifest's `mix` digest and an ordered list of `spans`. Each span supplies `end_ms`, `language` and `kind`. Start at zero and use the previous end as each subsequent start. Match the last end to the manifest. Use `ambience` for environmental audio, `clear` for reviewed speech, `profanity` for contextual profanity, and `sensitive` or `mask-overlap` for redaction. Private review retains profanity. Verify muted intervals after encoding. Resolve uncertain intervals or leave the product held.
5. Run review, inspect each generated product, then deliver. A revised product can reuse checked sibling drafts only within the same tenant, parent operation, policy and exact input inventory. Reuse verifies files, records lineage and requires new checks and approval. A failed or interrupted provider request cannot initiate a new charge automatically.

## Local verification limits

The source workflow supports editor-reviewed multilingual excerpts and mix decisions. Speaker diarization, fully automatic multilingual sensitivity classification and speech recall on noisy outdoor recordings remain unqualified. This path does not claim public release readiness.

## Long-form production

Read [the editorial targets, local music library and review checks](LONG_FORM.md) for chaptered films, chronological edits and multiple daily reels.

### Develop one reel and the timeline

Use the same original collection path throughout. For the first numbered reel and the complete timeline, create two independent plans.

```zsh
/usr/bin/python3 -IB scripts/private_mac.py create COLLECTION --only reels --reel 1 --stage plan
/usr/bin/python3 -IB scripts/private_mac.py create COLLECTION --only timeline --stage plan
```

The number selects a recipe, not a day. Keep the same flags when running review and delivery after the editorial and listening steps. The single-reel workflow uses its own production identity. Only that recipe is active, and the scope records its original day. The timeline continues to require all days. Omitting `--reel` restores normal batch planning in a separate workspace. The two commands do not render documentaries.

When a listening record is supplied, the engine checks its structure, output name and approximate coverage before encoding. Minor AAC padding is allowed at this step. After encoding, exact decoded audio and full millisecond coverage are mandatory for editor-reviewed audio. Any change to the mix requires a fresh listen.

## Verification boundary

On Apple Silicon, the installed repository CLI created synthetic two-day plans using the real Keychain helper, PostgreSQL and Temporal. After an editorial decision, it rendered both books, two reels, the timeline, documentary and archive. Delivery replay reused the same edition. An unreviewed video stayed a first cut. An audible synthetic test was held for missing speech analysis. No personal media or paid service was used. A separate disposable lab exercises missing-review rejection and restart with a synthetic credential broker.

This verifies a private development path. See [implementation status](IMPLEMENTATION_REVIEW.md) for release blockers and the [Linux source workflow](PRIVATE_LINUX.md).

## Studio preferences

The skill and CLI use the same [policy](../../memory_curator_engine/studio/policy.py). No preferences are needed for private use. Read both scopes by piping `{}` to `memory-curator preferences COLLECTION`. To save explicit feedback, send a single replacement on standard input.

```json
{"scope":"studio","replace":{"landscape":2,"people":1,"dialogue":0,"audience":"family"}}
```

Use `studio` for a lasting preference across this installation's collections or `collection` for the current source path. Read before replacing. Omitted keys fall back to the wider scope or defaults. Send `null` as the replacement to clear that scope. Stored preferences contain only the three optional integer weights from −2 to 2 and an optional audience. They never include quotations, speaker identities or footage. Changing the source path changes the collection identity. Clearing preferences leaves historical editions and decision hashes intact.

The default audience is private. A studio-wide family restriction survives collection overrides. Family mode supports reels and timelines. It mutes classified profanity and rejects flagged captions. Both profiles protect flagged sensitive speech. Keep other products on hold under family restrictions. Changes create a distinct planning context. Replan and review before delivery. Distribution outside the private studio remains disabled.

### Collection memory

The [private governance module](../../memory_curator_engine/studio/governance.py) separates derived indexes from durable preferences, decisions and delivery history. New installations and existing development workspaces use the transactional `studio_002` migration. Tenant isolation applies to image vectors and text indexes. Queries restrict results to the active collection and product. A changed frame or model replaces the corresponding entry. A new selection removes obsolete frame references.

Send one of these objects to the preferences command for the relevant collection.

| Request                | Effect                                                                                                                           |
| ---------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `{"memory":"inspect"}` | Read indexing status, lifetime and retained frame count.                                                                         |
| `{"memory":"forget"}`  | Delete derived database indexes and the collection's feedback example. Disable future indexing and learning for this collection. |
| `{"memory":"resume"}`  | Permit future indexing and explicit feedback. Previously deleted examples stay deleted.                                          |

Only forget a collection on explicit instruction. The default lifetime of derived database rows is 30 days. The next studio session removes expired rows and new analysis may regenerate them if enabled. Explicit preferences, privacy restrictions, original files, on-disk analysis, existing workspaces, billing receipts and approved editions have separate lifetimes. Forgetting the index does not erase those files. Replace or clear preferences separately.

## Offline model review

The source launcher's `--stage plan` response includes `semantic_review` for narrative products. The [critic](../../memory_curator_engine/studio/semantic.py) runs in the optional checkout environment with file writes and network access denied. It verifies the cached CLIP image, text and tokenizer files and compares each proposed sequence with at most 256 eligible frame references. When the alternatives exceed that frame budget, it samples neighboring pairs across each edit, reports the sampled and total shot counts, and never counts gaps as adjacent cuts. It reports visually similar neighboring shots and contrasting unused alternatives. The mean nearest cosine score measures how closely a selection represents the sampled frames. A longer edit can score higher simply by using more shots. Always inspect the actual pictures and story before choosing an alternative. When collection memory is enabled, PostgreSQL stores up to 256 normalized 512-dimensional frame embeddings per narrative product. The plan identifies up to three similar shots for the opening within that product. Only references and aggregate measurements appear in the response. A missing model, exceeded bound, changed catalog or timeout leaves the advisory report unavailable.

New local speech suggestions prefer [Whisper Small](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120). The optional [speaker model](../../memory_curator_engine/studio/voices.py) reads a pinned WeSpeaker ResNet34 file from `~/.cache/memorycurator/wespeaker-resnet34.onnx`. The worker never downloads it. Voice numbers restart per chunk and cannot identify people. Short, silent and ambiguous turns may remain unknown. A missing speaker model falls back to spectral hints. Preserve previously reviewed evidence and check its recorded model before comparing new suggestions.

## Non-rendering checks

Run `python scripts/check_postgres.py ARCHIVE --controls-only` on Apple Silicon with the reviewed local probe archive. The first suite prohibits subprocesses and network connections. The second uses disposable PostgreSQL and Temporal services on loopback with a simulated preparation activity. It exercises preference scope, deletion, failure isolation, replay and cancellation. Neither suite certifies the final audiovisual output or replaces [release qualification](R1_QUALIFICATION.md).

### Opt-in feedback examples

A single example such as `{"feedback":{"landscape":2,"dialogue":1}}` replaces this collection's earlier example. Only use this for feedback the user wants remembered. Send `{"feedback":null}` to remove it. No examples are inferred from footage. At least two examples from distinct collection identities must agree in sign before a weight of +1 or −1 applies. An explicit studio or collection value overrides learned weights. Privacy is never learned. Every distinct collection with an active example can veto consensus, even when there are more than 1,000 examples.

During planning, the studio indexes eligible sources in PostgreSQL by collection and product. It stores a controlled set of scene tags and three presence indicators for scenes, people and reviewed dialogue. This index excludes names, raw transcripts, OCR and coordinates. The underlying private review files have their own retention rules. Replanning refreshes changed entries and removes obsolete ones for that product.

Positive weights can produce a private `preference-candidates.json` shortlist of source hashes and matching categories. Suggestions are limited to the current collection. Clearing feedback changes future planning and leaves existing reviewed editions intact.

### Recovery and approval limits

Before copying plans for review, the coordinator atomically reserves one entry per distinct product edit under its parent production. A transaction lock prevents competing submissions from allocating the same capacity twice. Revisiting the same edit reuses its reservation. Each product has up to three distinct edits. The shared ceiling is 256 GiB of estimated scratch allocations and 97,200 nominal processing seconds across the edit reservations. These are reservation limits. They do not measure actual cumulative disk writes or elapsed time across retries. Live checks independently enforce host capacity, two workers, a 5,400-second stage deadline and per-worker workspace growth.

Private production permits zero billable provider calls and zero paid model tokens. The separate transcription command requires its own exact provider, price, source and spending authorization. Adding a new provider requires a separate supported adapter and a priced grant. No provider can spend another provider's grant.

Product scopes, reserved local resources and capability decisions are recorded alongside the effective profile hash. The separate transcription command binds each paid scope to a provider, price version, expiration, amount and reservation receipts. A changed grant or a missing response requires reconciliation before sending again. There is no automatic cloud fallback.

The worker checks elapsed time and temporary storage while encoders run. The Swift compiler creates short-lived lock links during image analysis. The [storage monitor](../../memory_curator_engine/studio/guard.py) skips link targets inside the running renderer's disposable directory and counts its ordinary files. It rejects links elsewhere and scans the workspace again after cleanup. A saved link raises `unsafe_plan_link`. Keep reviewed workspaces free of symbolic links.

A resubmission of an interrupted plan or preparation can resume a cancelled workflow once. Normal replays reuse the same recovery ID. Delivery cancellations require reconciliation. An editorial hold is never a transient retry. The [review guide](LONG_FORM.md#review-a-lens-alert) describes recovery from a false lens warning. Shared code and persisted receipts do not confer commercial release approval.

## Photo stories

Ask the MemoryCurator skill to make an Instagram album with floating photos. It uses the same local `--only albums` plan, review and delivery stages as the two PDF books. No Instagram login, upload or music service is involved.

- Swipe through the numbered `Carousel 01.jpg` files in order. Each pair shares a panoramic scene across two 1080 × 1350 pages.
- Play `Floating photos.mp4` for automatic progression. It is a silent 1080 × 1920 H.264 video at 30 fps. Each print gets 3.5 seconds including its transition. Add music when posting if desired.
- Keep `Highlights.pdf` and `Complete.pdf` as the short and extended private editions.

For manual CLI editing, set `"social": true` in the planned `albums/book.json` to sample up to 20 photos in Highlights order. Omit the field to keep the two-book workflow. For custom sequencing, use one to five spreads like this example, replacing the names with relative paths from the complete selection.

```json
{
  "social": [
    {
      "title": "The coast",
      "caption": "Our first morning by the water",
      "photos": ["bay.jpg", "walking.jpg", "pier.jpg", "friends.jpg"]
    }
  ]
}
```

Use one to four unique photos per spread. The first fills the backdrop. Remaining photos appear as prints. All photos appear individually in the motion edition. Avoid repeating a photo between spreads. The first spread is the cover. Keep titles and captions brief. The credit uses the author field, so check it for private information. Review both sides of each seam and the movement before delivery. The checks enforce photo membership, output count, JPEG dimensions and EXIF removal, video length, frame decoding and silence. They cannot judge whether a face is obscured by a print.

### Daily floating slideshows with music

A standard Mac V2 collection with photos automatically schedules `slideshows` alongside `albums`. Video-only collections skip both. Use `--only slideshows` at each stage for a focused run. The standalone product owns `Floating photos - Overview.mp4` and one `Floating photos - Day NN.mp4` for each approved photo chapter. The separate albums product owns books, optional carousel and silent slideshow. Older scored album plans still work in album-only runs. Avoid enabling legacy inline music when the separate product is scheduled.

The [planner](../../memory_curator_engine/studio/slideshows.py) selects distinct, long-enough tracks from the verified local catalog. It proposes a separate book, chooses up to 24 photos per day, and prepares AAC previews. A collection may reuse music from a prior trip. No paid call, publication or download is authorized by planning. See `music` in the plan response and `slideshow-request.json` in the editable workspace.

- `listening_required` means previews are ready in `slideshow-auditions`. Review the edit and listen before recording evidence. The CLI holds unreviewed mixes.
- `slideshow_music_required` means the local catalog could not supply suitable scores. The skill can prepare authorized music for this plan using the procedure below.
- `slideshow_day_limit` means more than ten photo chapters need editorial grouping or separate runs. Never silently omit a day.

1. **Executive Producer and photo director.** Inspect the source sheets and chronology. Group the complete book into one chapter per actual day, correcting camera clocks or missing markers from evidence. Pick an opening, progression, personal moments and payoff. Compare the chronological sample with a manually directed selection. Favor distinct moments and check every caption. A group of up to four photos shares one background and caption. Short days keep their real photo count.
2. **Audio director.** Choose a different authorized instrumental for each film. When generating music through Sound, send only a generic musical description and target duration. Keep raw recordings and continuation files private. Workers stay offline. Prepare a stereo 48 kHz PCM16 WAV per cut. Listen for natural endings and adjust daily pacing within 2 to 4.5 seconds per photo. The overview stays at 3.5 seconds per photo.
3. **Proposal and independent checks.** For a new or revised score the editor calls [motion.prepare](../../memory_curator_engine/albums/motion.py) with the absolute plan workspace, edited book, trusted WAV paths in overview then day order, and a fresh private preview directory outside the plan. Optional `selections`, `captions` and `seconds` refine the draft. Defaults sample up to 24 photos per day in chapter order. The director supports one to ten days per edition. The critic rejects invalid references, missing days, changed order, sparse cuts, duplicated audio samples across tracks, clipping and extended silence. Review the proposed story against the sheets and revise it before rendering.
4. **Listening review.** Listen to each complete AAC preview and inspect `listening.json`. Only after review, put the selected `proposal.json` in `albums/book.json` and record the existing full-listen contract in `audio-review.json` for each scored MP4. For verified instrumentals use `ambience` and `zxx` through the rounded-up last millisecond. Never infer approval from the filename or the director's proposal.
5. **Render, critique and delivery.** The compiler binds score hashes, the plan, listening evidence and `compiled-critique.json`. The renderer stages cuts sequentially and copies the AAC stream. The studio verifies the decoded mix against listening evidence, frame counts, portrait dimensions, audio length, artifact set and source fingerprints. Inspect all transitions, crop safety, pacing and emotional fit. Corrections go to the editable parent plan and require a fresh review. Only a reviewed private revision is deliverable.

The automated critic checks structure and measurable media properties. The skill makes the creative judgment. Scores and private previews stay outside the published file set. No Instagram credentials are required.
