# Speech, cost and mix review

[Studio guide](../trip-editions.md) · [Architecture](README.md)

## What a prompt costs

The skill reports **estimated new MemoryCurator API charges** before production. The private launcher prints a local breakdown on standard error so scripts can still read JSON on standard output. A request for a reel and a timeline might look like this.

| Item                                                              | New API charges   |
| ----------------------------------------------------------------- | ----------------- |
| Reel with local analysis                                          | $0.00             |
| Timeline using existing speech evidence                           | $0.00             |
| Total for private production                                      | **$0.00**         |
| Codex or other assistant usage, subscriptions and local resources | Unknown, excluded |

If both products need the same new paid transcription, count its quote once. The combined estimate is then the transcription range. If pricing is unavailable, show a pending or unknown total and hold paid work. A ceiling limits spending and is never added to the estimate.

OpenAI’s [organization cost reports](https://developers.openai.com/cookbook/examples/completions_usage_api) aggregate API charges by project and line item. They cannot reliably attribute a charge to one Codex prompt. Check [chat usage](https://help.openai.com/en/articles/20001478-reviewing-work-and-codex-usage-and-using-personal-analytics-in-chatgpt-desktop) for a separate estimate where available. MemoryCurator does not read account billing.

![Cost estimate, approval threshold and recovery for one production](../V2_run_budget.png)

[Editable run diagram](run_budget.drawio) · [Original cost design](../V2_r1_cost.png) · [Planning example and future settlement](../plans/C06_MODELS_AND_COSTS.md#preview-before-paid-execution)

## Optional GoPro audio evidence

Run the following from the trusted repository. The preview scans only top-level GX and GH clips with six digits and an MP4 extension. It decodes a single audio track locally and skips trackless clips. Inspect the scope and estimate before granting access.

```zsh
/usr/bin/python3 -IB scripts/private_studio.py transcribe "/path/to/GoPro"
```

Read `estimated_usd` as a range and `bounded_usd` as the conservative upper bound. Compare it with `proposed_ceiling_usd`. If `proposal_covers_bound` is false, the proposed cap is too low. A preview does not authorize a charge.

The preview shows one `transcribe` stage with its model and the full audio scope. Each `clip_breakdown` entry identifies an audio-bearing clip by number in scan order. It shows duration, requests, conservative billable seconds and the maximum in billionths of a dollar. Multiply `bounded_seconds` by `nano_usd_per_second` to check each line. Sum the amounts before rounding up to cents. The full-scope estimate may exceed new charges when receipts can be reused.

On Linux, use [Secret Service](PRIVATE_LINUX.md#privacy-and-recovery). On macOS, use Keychain Access to create a generic password named `MemoryCurator.OpenAI` under your macOS short account name. Paste the full project key in the password field. Avoid entering a long project key with the Terminal password prompt because some versions truncate it. Choose **Allow** for a single read when macOS asks. Never put a key in chat, arguments or a repository file.

### One budget across the run

A preview starts with no approved spending. Save `run_budget.run_id` from the first quote. Use it for every scope and retry in that production. The skill does this for you. In Terminal, omitting the ID starts a separate run. The limits apply to calls MemoryCurator makes, not your entire OpenAI account.

1. Quote each distinct audio folder. Use `--run-id RUN_ID` for the next folder. A preview can compare against a proposed `--run-budget-cents` without authorizing payment.
2. Compare all new upper bounds plus existing reservations with the approved total. For example, $0.62 reserved plus a $0.48 maximum needs $1.10. With a $1.00 budget the skill stops and asks whether to approve another $0.10, narrow the scope or continue locally.
3. An approved call needs consent for the provider, voices and exact scope. Replace `DIGEST` and `RUN_ID` below and use the approved amounts. The per-scope limit (`--max-cents`) remains 1–100 cents. The run limit (`--run-budget-cents`) is the total across scopes, including earlier reservations. The first single-scope approval defaults to its per-scope limit if you omit the run limit.

For example, after approval for a $1.00 run and a $0.62 scope, use the following command.

```zsh
/usr/bin/python3 -IB scripts/private_studio.py transcribe "/path/to/GoPro" --run-id RUN_ID --run-budget-cents 100 --approve-scope DIGEST --max-cents 62
```

The [run ledger](../../memory_curator_engine/studio/run_budget.py) reserves the full upper bound before credential access. A repeated scope under the same ID consumes one reservation. A hold leaves the reservation in place. If the cap is insufficient, `shortfall_cents` shows the gap and `minimum_total_cents` shows the required total. Only pass a larger run limit with a newly authorized command. Local scratch cleanup never resets the ledger. These controls use the configured rate card and cannot guarantee the provider’s final invoice.

The [adapter](../../memory_curator_engine/studio/transcription.py) checks decoded audio against the quote. It sends mono WAV chunks of up to ten minutes with a generic filename to [GPT-Transcribe](https://developers.openai.com/api/docs/models/gpt-transcribe). Video, source names and metadata stay local. The budget uses a dated per-minute rate with a rounding allowance. It limits estimated work per scope, without controlling provider billing. An expired rate card blocks new requests. Receipts and private transcript text live under `~/Library/Application Support/MemoryCurator Source/<scope>/`. Incomplete receipts require reconciliation before retry. Protect that folder and keep it out of Git.

Transcripts are untrusted evidence. They do not establish speaker identity, precise speech boundaries or clearance for delivery. For a fully auditioned mix a trusted editor can add `audio-review.json` to the original plan workspace. Each output name maps to schema 1, method `full-listen`, the decoded mix digest and contiguous spans with increasing `end_ms`, language and kind. Use `mask-overlap` to suppress unclear conversations. Review the result for audible gaps. Missing coverage or a different mix blocks the review. See [audio decisions](../../memory_curator_engine/studio/audio.py).

## Review voices and final mixes

The skill manages these steps. No user configuration file is required. From the repository CLI, `transcribe`, `speech-review` and `audio-preview` use the same private launcher.

1. After authorized transcription, run `/usr/bin/python3 -IB scripts/private_studio.py speech-review COLLECTION`. Use one matching private cache. The optional local recovery pass needs an existing checkout discovery environment and a locally cached and hash-verified Faster Whisper Small snapshot or the Tiny fallback. It runs offline and records local hypotheses and speech activity windows separately from provider responses. An empty segment list never establishes silence.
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
4. Run `/usr/bin/python3 -IB scripts/private_studio.py audio-preview PLAN_WORKSPACE` after editing each narrative. The [preview tool](../../memory_curator_engine/studio/audio_preview.py) writes AAC files and a timing manifest outside the plan. Listen to every mix and save `audio-review.json` in the original plan. Map each export name to `schema` 1, `method` of `full-listen`, the manifest's `mix` digest and an ordered list of `spans`. Each span supplies `end_ms`, `language` and `kind`. Start at zero and use the previous end as each subsequent start. Match the last end to the manifest. Use `ambience` for environmental audio, `clear` for reviewed speech, `profanity` for contextual profanity, and `sensitive` or `mask-overlap` for redaction. Private review retains profanity. Verify muted intervals after encoding. Resolve uncertain intervals or leave the product held.
5. Run review, inspect each generated product, then deliver. A revised product can reuse checked sibling drafts only within the same tenant, parent operation, policy and exact input inventory. Reuse verifies files, records lineage and requires new checks and approval. A failed or interrupted provider request cannot initiate a new charge automatically.

## Local verification limits

The source workflow supports editor-reviewed multilingual excerpts and mix decisions. Speaker diarization, fully automatic multilingual sensitivity classification and speech recall on noisy outdoor recordings remain unqualified. This path does not claim public release readiness.
