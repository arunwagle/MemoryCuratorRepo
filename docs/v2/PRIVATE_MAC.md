# Private collections from a Mac source checkout

Use a trusted GitHub checkout or extracted source ZIP containing [the launcher](../../scripts/private_studio.py). These instructions apply to Apple Silicon and macOS 14 or newer. See the [Linux guide](PRIVATE_LINUX.md) for Ubuntu. No Apple Developer Program membership, Go installation, Docker, configuration file, hosted AI account or separate database installation is required.

## Make a collection

Open Terminal in the extracted repository. If the Apple command line tools are missing, install them once with `xcode-select --install`. You need those tools for Python 3 and Swift. Then run one command.

```sh
/usr/bin/python3 -IB scripts/private_studio.py create "/path/to/your/collection"
```

You can add `--only slideshows`, `--only albums`, `--only reels`, `--only timeline`, `--only documentary` or `--only capsule`. The skill can use the usual `--stage plan`, `--stage review` and `--stage deliver` sequence. Keep the folder, scope and launcher consistent across stages.

- On first use, the launcher downloads about 343 MB of pinned dependencies. Allow 5 GiB free for setup plus working space for your media. Verified downloads can be reused. Interrupted setup leaves the active installation untouched.
- Dependencies and private workspaces live under `~/Library/Application Support/MemoryCurator Source/`. The source checkout remains necessary. The launcher verifies the runtime, acquires a private lease and starts PostgreSQL and Temporal. Keychain stores the database credentials. Renderers run without provider credentials or network access and can write only to the product workspace and the null device. Services stop at the end of the invocation.
- Find finished files in `MemoryCurator Output/Edition 01/` under the collection. An identical replay verifies the original edition. A new reviewed revision uses a new number. The media engine can hold a draft for inspection. Read its printed workspace and review messages. Keep outputs private. This build has local conformance checks. Independent subjective quality calibration and verified speech censorship remain outstanding. Check voices, captions, faces and archive contents before sharing.
- Use `/usr/bin/python3 -IB scripts/private_studio.py doctor` to verify the installed runtime. This checks files and dependencies only. It does not assert service health or release qualification.
- For a first offline installation use `/usr/bin/python3 -IB scripts/private_studio.py --archive /path/to/probe.zip setup` with a [matching dependency archive](../plans/R1_CHECKPOINT_A.md). Later invocations reuse that installation.

## Trust and upgrades

The operator trusts the checkout, including its source, dependency URLs and hashes. Verify the repository origin and revision. Anyone who can replace the checkout or control your account can change what runs. A local manifest detects accidental changes and does not prove publisher identity. The installer checks hashes and lengths against the checkout lock, prepares a separate generation and only promotes a complete build. An incompatible lock or changed runtime stops execution. Preserve the installation and review migration before switching versions. Never remove quarantine attributes or turn off Gatekeeper.

For a distributed executable, follow [the separate Mac release procedure](../release/MAC_RELEASE.md) and [Apple's guidance on downloaded software](https://support.apple.com/en-us/102445). Public release trust, TUF signatures, notarization and independent qualification remain separate from a private build.

The original `scripts/private_mac.py` command still works. For editing, speech, music and preferences use the [shared studio guides](../README.md).
