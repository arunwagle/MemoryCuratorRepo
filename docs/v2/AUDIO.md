# Speech, cost and mix review

[Studio guide](../trip-editions.md) · [Architecture](README.md)

## What a prompt costs

**The default budget is $10 per run.** Check the full production offline before setup or rendering. Use the same product arguments as the intended production.

```sh
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/trip" --request "a reel of pushups" --quote-only
```

The human summary goes to stderr. The JSON report on stdout includes each projected call, stage, input and output quantities, rates, costs, forecast and decision. Use `expected` for the estimate and `planning_upper` for approval. Both cover planning through delivery. Rechecking the same forecast at each stage does not create three costs.

| Setting                 | Meaning                                                                                                                                                         |
| ----------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `--pricing-model MODEL` | Price the expected assistant model. The default is the observed Codex model when supported, then a labeled GPT-6.3 Astra reference if no model ID is available. |
| `--review-model MODEL`  | Use a separate model for source inspection and final review.                                                                                                    |
| `--other-api-cents N`   | Include other provider reservations and new upper quotes once, rounded up to whole cents.                                                                       |
| `--rerender`            | Match prior rerenders of reviewed edits separately from first productions.                                                                                      |
| `--extra-edits N`       | Include additional edit and review passes, reusing the initial inventory.                                                                                       |
| `--budget-cents N`      | Set the whole-run threshold. Increasing the default requires confirmation.                                                                                      |
| `--approve-quote ID`    | After explicit approval, repeat the production command without `--quote-only` and with this exact ID.                                                           |

The launcher recomputes the forecast before production. An over-budget run exits with status 3 before setup. Approve the displayed increase or abort. Equality passes. Carry the same arguments and approved quote ID through each stage. A changed source inventory, subject, product, rate or edit count invalidates that confirmation. An approval is a local CLI confirmation, not an account permission or authority to upload media.

### How to interpret the forecast

[Workload assumptions](../../memory_curator_engine/studio/forecast.py) are initial heuristics. They count planning once, allow 80 input tokens per photo and 320 per video for compact source review, and add product-specific allowances for editorial work, tool results and checks. A focused reel still requires examining all candidate videos. Every extra review batch carries 8,000 input tokens of repeated context. The planning allowance increases projected input and output by 50% before batching to allow for retries and longer exchanges. Additional provider fees are added once at their quoted upper amount. Comparison rounds up to cents only after summation.

The starting estimate uses the offline [standard pricing snapshot](https://developers.openai.com/api/docs/pricing) without cache discounts. Historical calibration uses observed cached token counts. The planning allowance remains at least as high as the uncalibrated allowance. It is a forecast, not a guaranteed ceiling. Models specified here change the estimate only. Unknown explicit model IDs stop the run. A direct command with no assistant can incur no token charge even though the forecast shows an assistant-guided equivalent. The local renderer itself has no API fee. Replace estimates with provider usage when available. Codex account billing remains external.

For paid audio, continue to use the separate run ID and reservation ledger below. Limit the audio cap to `planning_upper.non_token_cap_cents` under the approved budget. When a higher quote has been approved, recalculate the available cents from the approved amount less the rounded-up token allowance. The production estimator does not issue audio grants or automatically import the audio ledger.

## Usage history and calibration

Ask “What did my last run cost?”, “How much was Edition 08?” or “Show my daily and monthly usage.” The skill queries the local database without rendering. Command-line examples follow.

```sh
/usr/bin/python3 -IB scripts/private_studio.py usage --question "last"
/usr/bin/python3 -IB scripts/private_studio.py usage --question "cost of run 8f998863"
/usr/bin/python3 -IB scripts/private_studio.py usage --question "daily 2026-12"
/usr/bin/python3 -IB scripts/private_studio.py usage --question "monthly"
```

Use `memory-curator usage "all"` for run IDs and editions. An ID prefix must contain at least eight hexadecimal characters and match one run. Editions can repeat across trips. Receipts without attributable usage appear under `unmetered_run_ids`. A null amount means there was no matched usage. Daily and monthly reports use local response dates and count only matched deliveries. Provider charges, subscriptions and unrelated work outside production turns are excluded.

The run ID is the delivered Studio operation UUID. Each delivery gets at most one tenant-scoped `assistant-usage-v1` event in PostgreSQL. It records fresh, cached and output counts by model, context tier and local date with the rates used for the API-equivalent calculation. Reasoning is already included in output. No prompts, images, file paths or raw chat logs go into the usage event. A private local projection lets quote previews run without starting PostgreSQL.

Codex reports final counters after its turn ends. The next production or usage lookup reconciles the linked session against finished Studio deliveries. Quote previews can read completed observations without writing. The importer checks response totals, ignores unfinished or ambiguous turns and deduplicates repeated deliveries. It uses the active Codex session and sessions linked by the launcher. To check older sessions explicitly, run `memory-curator usage --backfill "all"`. This considers only session headers matching this checkout and requires structured Studio results and local receipts. Unsupported or missing telemetry stays unpriced. A historical turn can include implementation or other work accompanying the edit. These are whole-turn equivalents, not account invoices.

The [forecast](../../memory_curator_engine/studio/forecast.py) uses up to 20 recent matching runs. It matches product, focused reel status, first edit versus rerender, model set and photo/video counts within 25%. It blends measured token counts with two heuristic runs of prior weight. As observations accumulate the prior has less influence. Stage costs apportion the estimate according to each stage's original weight within that model. They are estimates because telemetry exposes turns rather than individual editorial stages. Multi-pass forecasts with explicit extra edits use the workload assumptions. Compare actual usage on later runs to judge accuracy.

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
