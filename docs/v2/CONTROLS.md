# Preferences, memory and limits

[Studio guide](../trip-editions.md) · [Architecture](README.md)

## Temporary storage

Private runs release their managed temporary directories on completion and ordinary errors. After a crash, the next production or setup command checks for abandoned scratch before starting work. The [cleanup code](../../memory_curator_engine/operations/scratch.py) requires a matching ownership marker and an exclusive lock. It examines known private working locations only. It leaves older unmarked folders, system temp folders, original media, editions, approvals, recovery records and persistent caches alone.

Preview the cleanup without installing dependencies or starting services.

```sh
/usr/bin/python3 -IB scripts/private_studio.py cleanup
```

To remove eligible scratch immediately, run the following from the checkout.

```sh
/usr/bin/python3 -IB scripts/private_studio.py cleanup --apply
```

The repository CLI also accepts `memory-curator cleanup` and `memory-curator cleanup --apply`. The JSON report shows eligible and removed directory counts, their logical bytes and skipped candidates. Disk space recovered may differ on compressed or shared storage. If the studio is busy, wait for the active run. Never delete a lock to force cleanup.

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

### Opt-in feedback examples

A single example such as `{"feedback":{"landscape":2,"dialogue":1}}` replaces this collection's earlier example. Only use this for feedback the user wants remembered. Send `{"feedback":null}` to remove it. No examples are inferred from footage. At least two examples from distinct collection identities must agree in sign before a weight of +1 or −1 applies. An explicit studio or collection value overrides learned weights. Privacy is never learned. Every distinct collection with an active example can veto consensus, even when there are more than 1,000 examples.

During planning, the studio indexes eligible sources in PostgreSQL by collection and product. It stores a controlled set of scene tags and three presence indicators for scenes, people and reviewed dialogue. This index excludes names, raw transcripts, OCR and coordinates. The underlying private review files have their own retention rules. Replanning refreshes changed entries and removes obsolete ones for that product.

Positive weights can produce a private `preference-candidates.json` shortlist of source hashes and matching categories. Suggestions are limited to the current collection. Clearing feedback changes future planning and leaves existing reviewed editions intact.

### Recovery and approval limits

Before copying plans for review, the coordinator atomically reserves one entry per distinct product edit under its parent production. A transaction lock prevents competing submissions from allocating the same capacity twice. Revisiting the same edit reuses its reservation. Reels allow seven distinct edits. Each other product allows three. The shared ceiling is 256 GiB of estimated scratch allocations and 97,200 nominal processing seconds across the edit reservations. These are reservation limits. They do not measure actual cumulative disk writes or elapsed time across retries. Live checks independently enforce host capacity, two workers, a 5,400-second stage deadline and per-worker workspace growth.

Private production permits zero billable provider calls and zero paid model tokens. The separate transcription command requires its own exact provider, price, source and spending authorization. Adding a new provider requires a separate supported adapter and a priced grant. No provider can spend another provider's grant.

Product scopes, reserved local resources and capability decisions are recorded alongside the effective profile hash. The separate transcription command binds each paid scope to a provider, price version, expiration, amount and reservation receipts. A changed grant or a missing response requires reconciliation before sending again. There is no automatic cloud fallback.

The worker checks elapsed time and temporary storage while encoders run. The Swift compiler creates short-lived lock links during image analysis. The [storage monitor](../../memory_curator_engine/studio/guard.py) skips link targets inside the running renderer's disposable directory and counts its ordinary files. It rejects links elsewhere and scans the workspace again after cleanup. A saved link raises `unsafe_plan_link`. Keep reviewed workspaces free of symbolic links.

A resubmission of an interrupted plan or preparation can resume a cancelled workflow once. Normal replays reuse the same recovery ID. Delivery cancellations require reconciliation. An editorial hold is never a transient retry. The [review guide](LONG_FORM.md#review-a-lens-alert) describes recovery from a false lens warning. Shared code and persisted receipts do not confer commercial release approval.

## Offline model review

The source launcher's `--stage plan` response includes `semantic_review` for narrative products. The [critic](../../memory_curator_engine/studio/semantic.py) runs in the optional checkout environment with file writes and network access denied. It verifies the cached CLIP image, text and tokenizer files and compares each proposed sequence with at most 256 eligible frame references. When the alternatives exceed that frame budget, it samples neighboring pairs across each edit, reports the sampled and total shot counts, and never counts gaps as adjacent cuts. It reports visually similar neighboring shots and contrasting unused alternatives. The mean nearest cosine score measures how closely a selection represents the sampled frames. A longer edit can score higher simply by using more shots. Always inspect the actual pictures and story before choosing an alternative. When collection memory is enabled, PostgreSQL stores up to 256 normalized 512-dimensional frame embeddings per narrative product. The plan identifies up to three similar shots for the opening within that product. Only references and aggregate measurements appear in the response. A missing model, exceeded bound, changed catalog or timeout leaves the advisory report unavailable.

New local speech suggestions prefer [Whisper Small](https://huggingface.co/Systran/faster-whisper-small/tree/536b0662742c02347bc0e980a01041f333bce120). The optional [speaker model](../../memory_curator_engine/studio/voices.py) reads a pinned WeSpeaker ResNet34 file from `~/.cache/memorycurator/wespeaker-resnet34.onnx`. The worker never downloads it. Voice numbers restart per chunk and cannot identify people. Short, silent and ambiguous turns may remain unknown. A missing speaker model falls back to spectral hints. Preserve previously reviewed evidence and check its recorded model before comparing new suggestions.
