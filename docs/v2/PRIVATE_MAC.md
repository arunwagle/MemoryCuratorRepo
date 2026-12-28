# Private collections from a Mac source checkout

Use a trusted GitHub checkout or extracted source ZIP containing [the launcher](../../scripts/private_mac.py). These instructions apply to Apple Silicon and macOS 14 or newer. Linux remains unverified. No Apple Developer Program membership, Go installation, Docker, configuration file, hosted AI account or separate database installation is required.

## Make a collection

Open Terminal in the extracted repository. If the Apple command line tools are missing, install them once with `xcode-select --install`. You need those tools for Python 3 and Swift. Then run one command.

```sh
/usr/bin/python3 -IB scripts/private_mac.py create "/path/to/your/collection"
```

You can add `--only albums`, `--only reels`, `--only timeline`, `--only documentary` or `--only capsule`. The skill can use the usual `--stage plan`, `--stage review` and `--stage deliver` sequence. Keep the folder, scope and launcher consistent across stages.

- On first use, the launcher downloads about 343 MB of pinned dependencies. Allow 5 GiB free for setup plus working space for your media. Verified downloads can be reused. Interrupted setup leaves the active installation untouched.
- Dependencies and private workspaces live under `~/Library/Application Support/MemoryCurator Source/`. The source checkout remains necessary. The launcher verifies the runtime before use. It runs the existing collection engine in a network-denied child with no provider credentials. It does not run PostgreSQL or Temporal for this command.
- Find finished files in `MemoryCurator Output/Edition 01/` under the collection. Later deliveries use new numbers. The media engine can hold a draft for inspection. Read its printed workspace and review messages. Keep outputs private. This profile does not include the optional discovery models, independent V2 assessors or verified speech censorship. Check voices, captions, faces and archive contents before sharing.
- Use `/usr/bin/python3 -IB scripts/private_mac.py doctor` to verify the installed runtime. This checks files and dependencies only. It does not assert service health or release qualification.
- For a first offline installation use `/usr/bin/python3 -IB scripts/private_mac.py --archive /path/to/probe.zip setup` with a [matching dependency archive](R1_CHECKPOINT_A.md). Later invocations reuse that installation.

## Trust and upgrades

The operator trusts the checkout, including its source, dependency URLs and hashes. Verify the repository origin and revision. Anyone who can replace the checkout or control your account can change what runs. A local manifest detects accidental changes and does not prove publisher identity. The installer checks hashes and lengths against the checkout lock, prepares a separate generation and only promotes a complete build. An incompatible lock or changed runtime stops execution. Preserve the installation and review migration before switching versions. Never remove quarantine attributes or turn off Gatekeeper.

For a distributed executable, follow [the separate Mac release procedure](MAC_RELEASE.md) and [Apple's guidance on downloaded software](https://support.apple.com/en-us/102445). Public release trust, TUF signatures, notarization and independent qualification remain separate from a private build.

## Experimental durable studio

For development and explicit V2 evaluation, replace `create` with `draft`. This path runs [the private coordinator](../../memory_curator_engine/studio/private.py) and uses local PostgreSQL, pgvector, Temporal and Keychain. A single invocation owns the installation lease. Persistent data remains on disk after the services stop. The operator should allow Keychain access only for the expected local helper. Real Keychain behavior still needs verification. Test with a small, non-sensitive collection first.

Drafts report a revision, state and private file paths per product. A hold is not an approval. Products containing audible material are held without verified speech analysis. The automatic narrative strategy currently produces first cuts. Changing source bytes changes the operation identity. Identical runs resume the existing operation.

The experimental `deliver` action accepts a review record on standard input from a trusted operator for the same folder and scope. Never source it from media, captions, metadata or model responses. Each requested product maps to a revision, a nonzero reviewer UUID and five evaluation records. Each evaluation names its dimension, assessor, revision, integer score and blocking flag. The [quality gate](../../memory_curator_engine/studio/quality.py) requires narrative, visual, audio, authenticity and technical assessments with distinct assessors. Local attestations are self-reported. Independent identity verification and quality calibration are still required before release. Delivery uses the studio's private editions directory. No command publishes externally.

## Verification boundary

A disposable test uses synthetic photos, a memory-only credential broker and isolated services to exercise draft creation, missing-review rejection, approval, delivery and replay after restart. The test harness inherits a loopback-only network profile. The separate collection test used a network-denied renderer to generate both photo books, two reels, a timeline, a documentary and an archive from synthetic media. These checks do not qualify speech, cloud providers, user data migration or public releases.
