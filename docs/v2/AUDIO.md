# Speech, cost and mix review

[Studio guide](../trip-editions.md) · [Architecture](README.md)

## Optional GoPro audio evidence

Run the following from the trusted repository. The preview scans only top-level GX and GH clips with six digits and an MP4 extension. It decodes a single audio track locally and skips trackless clips. Inspect the scope and estimate before granting access.

```zsh
/usr/bin/python3 -IB scripts/private_studio.py transcribe "/path/to/GoPro"
```

Read `estimated_usd` as a range and `bounded_usd` as the conservative upper bound. Compare it with `proposed_ceiling_usd`. If `proposal_covers_bound` is false, the proposed cap is too low. A preview does not authorize a charge.

On Linux, use [Secret Service](PRIVATE_LINUX.md#privacy-and-recovery). On macOS, use Keychain Access to create a generic password named `MemoryCurator.OpenAI` under your macOS short account name. Paste the full project key in the password field. Avoid entering a long project key with the Terminal password prompt because some versions truncate it. Choose **Allow** for a single read when macOS asks. Never put a key in chat, arguments or a repository file.

After obtaining explicit consent for the voices, provider and budget, substitute the preview digest and approved whole cents (1–100).

```zsh
/usr/bin/python3 -IB scripts/private_studio.py transcribe "/path/to/GoPro" --approve-scope DIGEST --max-cents 100
```

The [adapter](../../memory_curator_engine/studio/transcription.py) checks decoded audio against the quote. It sends mono WAV chunks of up to ten minutes with a generic filename to [GPT-Transcribe](https://developers.openai.com/api/docs/models/gpt-transcribe). Video, source names and metadata stay local. The budget uses a dated per-minute rate with a rounding allowance. It limits estimated work per scope, without controlling provider billing. An expired rate card blocks new requests. Receipts and private transcript text live under `~/Library/Application Support/MemoryCurator Source/<scope>/`. Incomplete receipts require reconciliation before retry. Protect that folder and keep it out of Git.

Transcripts are untrusted evidence. They do not establish speaker identity, precise speech boundaries or clearance for delivery. For a fully auditioned mix a trusted editor can add `audio-review.json` to the original plan workspace. Each output name maps to schema 1, method `full-listen`, the decoded mix digest and contiguous spans with increasing `end_ms`, language and kind. Use `mask-overlap` to suppress unclear conversations. Review the result for audible gaps. Missing coverage or a different mix blocks the review. See [audio decisions](../../memory_curator_engine/studio/audio.py).

## Review voices and final mixes

The skill manages these steps. No user configuration file is required. From the repository CLI, `transcribe`, `speech-review` and `audio-preview` use the same private Mac launcher.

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
