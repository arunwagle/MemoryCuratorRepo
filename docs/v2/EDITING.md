# Editing a production

[Studio guide](../trip-editions.md) · [Architecture](README.md)

## Plan, review and deliver

The [skill](../../.agents/skills/memory-curator/SKILL.md) and repository CLI enter the same [V2 coordinator](../../memory_curator_engine/studio/coordinator.py) on Apple Silicon and supported Linux hosts. Run from the project root or use the repository virtual environment. A standalone wheel without the source launcher and other platforms retain the compatibility path. The launcher does not automatically import legacy edits. Keep the same source and product scope for all stages.

```sh
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/your/collection" --stage plan
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/your/collection" --stage review
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/your/collection" --stage deliver
```

1. Planning records the source snapshot and opens a separate editable workspace for each product. The JSON response lists each location. Keep the evidence catalog intact. For narrative products, the agent inspects the shots, compares alternatives, records observations and selects an order in `story-proposal.json`. The chosen beats must exactly match the edit. See the [compiler](../../memory_curator_engine/studio/contracts.py).
2. Review copies the editable work into a revision keyed by the plans and policy. The worker validates the evidence bindings, compiles `render-plan.json`, renders and verifies the results. Edit the original plan workspace to request a revision. Do not edit delivered files or their review snapshots.
3. Delivery rechecks the sources, decisions, audio and rendered bytes. The [five local checks](../../memory_curator_engine/studio/assess.py) record measurements, including day and shot coverage, sampled frames or contact sheets, decoded audio, source matches and output counts. These are binary checks. They do not measure artistry or replace editorial inspection. The [edition exporter](../../memory_curator_engine/studio/edition.py) records intent before copying and verifies the numbered directory before recording the final receipt.
4. An unchanged retry checks the existing files. Missing or conflicting published bytes stop the affected delivery. A changed plan produces a distinct revision. Each approved product also retains its internal studio copy.

The direct command combines the stages. It cannot infer an editorial review. A heuristic narrative remains a draft until the agent records a new grounded decision. Missing required audio coverage also blocks delivery. Exit status 3 signals a hold or incomplete delivery. Inspect the JSON for product status, reason and paths. Other eligible products may finish. No command posts externally. The production workers have zero API budget. Only the separate, explicitly authorized transcription command below can spend money.

The older `draft` and `deliver` actions use the same coordinator. Explicit `deliver` takes trusted operator assessments on standard input. Use the normal skill workflow for everyday runs. No user-authored configuration or scores are required by the skill.

### Correcting a camera clock

When clocks disagree, verify day boundaries against independent evidence before editing the narrative. In the editable plan, keep the original catalog unchanged. Record the catalog revision in `chapter-review.json` under `catalog`, identify the versioned `editor`, explain the `basis` and supply `days` keyed by every source SHA-256 represented in the original moments. Each value is a day number from 1 through 366 or `null` to omit the entire asset from this story. Keep the source and moment day labels consistent in `knowledge.json` and rebuild the proposals and edit order. The compiler rejects partial mappings, changes to the cataloged shot times, stale revisions and inconsistent day labels. The review is bound to the resulting render plan. This does not rewrite capture metadata or remove originals.

## Long-form production

Read [the editorial targets, local music library and review checks](LONG_FORM.md) for chaptered films, chronological edits and multiple daily reels.

### Automatic reel orientation

Each daily, individually selected or custom reel gets its own canvas. Two reels from the same day can use different formats. No prompt is needed. Review compares portrait and landscape crops for each selected interval. It weights retained motion (45%), image detail (30%) and picture area (25%) by screen time. With no preview frames it uses area alone. Missing dimensions cast no vote. A tie favors portrait. These scores estimate visual coverage. Inspect faces, hands, action and landmarks in the actual draft.

For each selected shot the bundled YuNet detector checks four local video samples upright and sideways. Framing moves crop centers and pan endpoints to include whole detected faces with room around them. When several faces cannot fit together, the fraction of face detections retained reduces the score for that orientation. No identities or face images are saved. Inspect fast movement, occlusions and groups in the draft because sampling can miss faces.

The renderer fills the screen with the original picture and preserves its proportions. Use normalized `center` and `end_center` for a horizontal pan or `center_y` for a vertical crop. Review checks all four edges of every reel frame for solid black strips, ignoring dark fades. A detected strip blocks delivery for review. Delivery checks the exact planned dimensions for each file.

Use `--request "a landscape reel of pushups"` or `--request "a vertical reel of pushups"` to specify a format. Without an explicit request, an editor can override the choice with a boolean `landscape` in the corresponding `reels/*/edit.json`. Omit that key to keep automatic selection when revising the shots.

### Develop one reel and the timeline

Use the same original collection path throughout. For the first numbered reel and the complete timeline, create two independent plans.

```zsh
/usr/bin/python3 -IB scripts/private_studio.py create COLLECTION --only reels --reel 1 --stage plan
/usr/bin/python3 -IB scripts/private_studio.py create COLLECTION --only timeline --stage plan
```

The number selects a recipe, not a day. Keep the same flags when running review and delivery after the editorial and listening steps. The single-reel workflow uses its own production identity. Only that recipe is active, and the scope records its original day. The timeline continues to require all days. Omitting `--reel` restores normal batch planning in a separate workspace. The two commands do not render documentaries.

When a listening record is supplied, the engine checks its structure, output name and approximate coverage before encoding. Minor AAC padding is allowed at this step. After encoding, exact decoded audio and full millisecond coverage are mandatory for editor-reviewed audio. Any change to the mix requires a fresh listen.
