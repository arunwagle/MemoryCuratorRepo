# Private collections from a Mac source checkout

Use a trusted GitHub checkout or extracted source ZIP containing [the launcher](../../scripts/private_mac.py). These instructions apply to Apple Silicon and macOS 14 or newer. Linux remains unverified. No Apple Developer Program membership, Go installation, Docker, configuration file, hosted AI account or separate database installation is required.

## Make a collection

Open Terminal in the extracted repository. If the Apple command line tools are missing, install them once with `xcode-select --install`. You need those tools for Python 3 and Swift. Then run one command.

```sh
/usr/bin/python3 -IB scripts/private_mac.py create "/path/to/your/collection"
```

You can add `--only albums`, `--only reels`, `--only timeline`, `--only documentary` or `--only capsule`. The skill can use the usual `--stage plan`, `--stage review` and `--stage deliver` sequence. Keep the folder, scope and launcher consistent across stages.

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

The direct command combines the stages. It cannot infer an editorial review. A heuristic narrative remains a draft until the agent records a new grounded decision. Missing required audio coverage also blocks delivery. Exit status 3 signals a hold or incomplete delivery. Inspect the JSON for product status, reason and paths. Other eligible products may finish. No command posts externally. API spend is capped at zero in this private profile.

The older `draft` and `deliver` actions use the same coordinator. Explicit `deliver` takes trusted operator assessments on standard input. Use the normal skill workflow for everyday runs. No user-authored configuration or scores are required by the skill.

## Verification boundary

On Apple Silicon, the installed repository CLI created synthetic two-day plans using the real Keychain helper, PostgreSQL and Temporal. After an editorial decision, it rendered both books, two reels, the timeline, documentary and archive. Delivery replay reused the same edition. An unreviewed video stayed a first cut. An audible synthetic test was held for missing speech analysis. No personal media or paid service was used. A separate disposable lab exercises missing-review rejection and restart with a synthetic credential broker.

This verifies a private development path. See [implementation status](IMPLEMENTATION_REVIEW.md) for release blockers and the unverified Linux target.
