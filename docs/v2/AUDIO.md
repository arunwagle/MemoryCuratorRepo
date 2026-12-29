# Speech, cost and mix review

[Studio guide](../trip-editions.md) · [Architecture](README.md)

## What a prompt costs

**The default budget is $10 per run.** The skill compares the projected cost of assistant work and new API calls with that cap. At or below the cap it proceeds without another budget question. Above it, the skill asks whether to increase the budget, reduce scope or abort. It pauses if the full estimate is unknown. Separate permission is always required to upload audio.

The launcher enforces the approved transcription cap. An external assistant controls its own usage and billing. The skill can pause work between stages, but it cannot stop a host from charging for a turn already in progress. If the host does not expose enough information to bound its cost, choose whether to proceed with only direct API charges capped or abort.

## Token pricing

The offline calculator accepts one entry per model call. Use projected token allowances before a run and provider usage records after a call. Subtract cached input from total input before charging the fresh input rate. Include the full output count, including any reasoning tokens already in that count. Add other API costs once across all products.

For example, these illustrative [GPT-5.4 standard rates](https://developers.openai.com/api/docs/models/gpt-5.4) give a combined estimate of **$1.145**, rounded up to **$1.15** for budgeting.

| Item                 | Quantity | USD per million tokens |   Cost |
| -------------------- | -------: | ---------------------: | -----: |
| Fresh input          |   80,000 |                  $2.50 |  $0.20 |
| Cached input         |   20,000 |                  $0.25 | $0.005 |
| Output               |   10,000 |                 $15.00 |  $0.15 |
| Separate audio quote |        1 |                      — |  $0.79 |

```sh
/usr/bin/python3 -IB scripts/private_studio.py estimate <<'JSON'
{
  "budget_cents": 1000,
  "other_api_nano_usd": 790000000,
  "requests": [{
    "model": "gpt-5.4",
    "usage": {
      "input_tokens": 100000,
      "input_tokens_details": {"cached_tokens": 20000},
      "output_tokens": 10000
    }
  }]
}
JSON
```

The example leaves $8.85 in whole cents. `non_token_cap_cents` is the total allowance for non-token work after setting aside the token estimate. `remaining_cents` also deducts the other API amounts. Enter these amounts in billionths of a dollar and include earlier reservations only once.

If token counts are missing, replace `usage` with `"input_text": "Sample text", "max_output_tokens": 500` in the request. This budgets up to one token per UTF-8 byte of supplied text. It cannot measure hidden context, images, audio, tool calls or future turns. Do not use a prompt alone as a whole-run estimate.

The [rate table](../../memory_curator_engine/studio/token_cost.py) is a snapshot of [standard API pricing](https://developers.openai.com/api/docs/pricing). Check rates before relying on a quote. Unsupported models and tiers return `cost_unknown`. The calculator makes no network calls and grants no spending authority.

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

A new preview compares against $10 by default. It grants no permission to send audio. Save `run_budget.run_id` from the first quote. Use it for every scope and retry in that production. The skill does this for you. In Terminal, omitting the ID starts a separate run. The limits apply to calls MemoryCurator makes, not your entire OpenAI account.

1. Quote each distinct audio folder. Use `--run-id RUN_ID` for the next folder. A preview can compare against a proposed `--run-budget-cents` without authorizing payment.
2. Compare all new upper bounds plus existing reservations with the approved total. For example, $0.62 reserved plus a $0.48 maximum needs $1.10. With a $1.00 budget the skill stops and asks whether to approve another $0.10, narrow the scope or continue locally.
3. An approved call needs consent for the provider, voices and exact scope. Replace `DIGEST` and `RUN_ID` below and use the approved amounts. Set `--max-cents` for the individual scope and `--run-budget-cents` for all audio in the run, including earlier reservations. Deduct the assistant token allowance first. To increase a saved limit or exceed the default, explicitly approve the new total and include `--approve-increase` with the same run ID. Omitting that flag leaves any higher proposal on hold.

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
