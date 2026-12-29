# Apple Silicon build and release checks

[Implementation review](IMPLEMENTATION_REVIEW.md) · [Trust model](../plans/C03_BOOTSTRAP_REVIEW.md) · [Qualification procedure](R1_QUALIFICATION.md)

For a private collection from source, use [the private Mac guide](../v2/PRIVATE_MAC.md). This procedure applies to the prebuilt distribution.

**Status — development only.** The Mac can build and exercise a throwaway offline distribution. It has no provisioned Developer ID Application identity, authorized TUF root or independent lab key. Existing CLI and skill media requests stay on the existing implementation. No user media, login Keychain or hosted provider is needed for this lab. Linux remains unverified.

## Reproduce the development checks

On the Mac build host, prepare the [pinned C02 archive](../plans/R1_CHECKPOINT_A.md), Swift compiler, Python development environment and cached [Go dependencies](../../bootstrap/README.md). Use a writable temporary directory and an environment allowing shared memory and loopback. Run from the repository root. The following commands use separate throwaway service clusters.

```sh
export GOPROXY=off GOTOOLCHAIN=local PYTHONDONTWRITEBYTECODE=1
profile='(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote ip "localhost:*"))'
/usr/bin/sandbox-exec -p "$profile" python scripts/check_postgres.py /path/to/probe.zip
/usr/bin/sandbox-exec -p "$profile" python scripts/test_mac_install.py /path/to/probe.zip
```

The [installer exercise](../../scripts/test_mac_install.py) uses an all-zero test commit, ephemeral TUF keys and a synthetic credential broker. Its keys confer no release authority. It runs the following checks.

1. Verify archive inputs, build the private distribution and embed its separate test anchor in a disposable launcher.
2. Reject corrupt content, a mismatched platform and incomplete metadata before installation. Probe with an empty executable search path.
3. Start with an empty temporary home, verify setup and reuse of the same processes, inspect health, drain, restart and shut down.
4. Use the installed isolated Python interpreter to replay the migration and five-product tests against separate disposable services. The lab supplies synthetic assessments and reviewer identities. This does not exercise a real review or production cutover.

### Offline speech benchmark

With a separately provisioned faster-whisper environment and a matching local tiny model snapshot, run the [speech check](../../scripts/check_mac_speech.py).

```sh
HF_HUB_OFFLINE=1 python scripts/check_mac_speech.py /path/to/verified/snapshot
```

The check pins four model files, synthesizes fixed sentences with three installed Mac voices, reports word error rate after punctuation and case normalization, and requires a review hold without a verified classifier and diarizer. Its provisional development limit is 10% per sample. The English sample scored 0% and both Spanish samples scored 25%. The model identified the correct language on each sample and all three outputs were held. The command exited unsuccessfully as required. These three clips cannot qualify natural speech, code switching, speaker changes or contextual censorship. The adapter is optional and its dependencies are outside the current C02 bundle.

## Protected build sequence

These steps belong on a controlled build host. End users do not supply release settings. Never substitute lab keys. Signing requires access to the approved signing identity and timestamp service. Use a clean reviewed commit and keep outputs outside the checkout.

1. Run the [kit builder](../../scripts/build_mac_kit.py) with the archive, empty destination path, `--release`, `--identity` and `--team`. Use the Developer ID Application certificate fingerprint and approved team ID. The [signer](../../scripts/mac_signing.py) signs staged native components and verifies the team and certificate requirements. The builder binds Temporal's original hashes to the signed files in packaged code. It computes the manifest after signing. The source lock describes inputs. Final component inventory, licensing and vulnerability review remain required.
2. Have release engineering authorize the exact manifest and runtime ZIP through the separate TUF release process. Supply targets, snapshot and timestamp metadata and any sequential root rotations. Keep the protected root outside the kit.
3. Run the [launcher builder](../../scripts/build_mac_launcher.py) with kit directory, protected anchor, new output directory, reviewed commit, release number and the same signing options. It stages regular files, verifies the staged chain and targets with the embedded policy, signs the launcher and promotes the verified directory. Validate the resulting launcher and sibling offline kit as a unit.
4. Sign, notarize and staple the final distribution container. Validate the exact candidate on an isolated Mac with Gatekeeper, genuine Keychain access, network isolation, restarts, rollback and pressure tests. None of the public distribution steps has been completed by the fixture.
5. Obtain independent signed evidence and maintainer approval under the existing release policy. The verifier requires separate receipts for every observation. A Mac development result cannot satisfy the two-target release matrix.

## Remaining work before personal media cutover

- Supply the protected signing infrastructure and independent controller. Rehearse candidate upgrades and rollback against retained histories.
- Complete governed memory, deletion and migration parity, production model provisioning and approved provider cost enforcement through the live submission path.
- Qualify the editorial selection for each narrative format, speaker separation and contextual speech policy, privacy across captions and archives, and independent assessors on cleared representative media.
- Connect the qualified worker and review flow to the existing headless CLI and skill. Keep publication disabled without separate authorization.
