# C04 · Secure runtime acquisition

> Planning record. For what runs today, see the [private studio architecture](../v2/README.md).

[Accepted decisions](R1_LOCAL_FOUNDATIONS.md#accepted-acquisition-decisions) · [Commit boundaries](R1_IMPLEMENTATION_PLAN.md)

C04.1 evaluates TUF and defines trust and manifest contracts. C04.2 restricts connected and offline acquisition. C04.3 validates archives and manages private cache recovery. C04.4 exercises A01–A24. C05 owns installation. Linux remains unverified.

## C04.1 · Feasibility decision

**Adopt the trusted metadata API from [go-tuf v2.6.0](https://github.com/theupdateframework/go-tuf/tree/v2.6.0/metadata/trustedmetadata)** for the four top-level roles. The isolated Apple Silicon evaluation passed the upstream trusted metadata suite and a generated in-memory chain with independent Ed25519 keys. It accepted a root transition signed by both authorities and rejected an unauthorized transition, stale timestamp, older version and changed payload. The [repeatable chain test](../../bootstrap/internal/acquisition/chain_test.go) retains the experiment. MemoryCurator supplies the bytes and persists version history. The TUF client never selects a network destination.

The module requires Go 1.27. The development toolchain moved from 1.26.12 to 1.27.5. The test compiler was checksum-verified in temporary storage. The verification library adds 12 modules including its own module, pinned in [go.mod](../../bootstrap/go.mod) and [go.sum](../../bootstrap/go.sum). The previous probe still builds without importing them. Release engineering must maintain the dependency inventory, review redistribution terms and qualify the eventual combined binary.

## C04.2 · Who can authorize acquisition?

![Runtime trust and acquisition](../V2_r1_acquisition.png)

[Editable source](../v2/r1_acquisition.drawio) · [Distribution overview](../V2_r1_distribution.png) · [Developer checks](../../bootstrap/README.md)

1. The [controller](../../bootstrap/internal/acquisition/acquire.go) accepts trusted lifecycle state, a private cache directory and an optional offline directory. A healthy installation skips update checks. Changing an installed version requires explicit upgrade authorization. The zero controller denies acquisition. Only package tests create an authorized policy today. No production keys, endpoints, model permissions or acquisition flags ship with the CLI.
2. The release build will embed the initial root and independently pin a target, build, release number, dependency lock, compatibility record and permitted origin. The C03 report must match that policy before acquisition. An agent, environment variable, downloaded manifest or supplied kit cannot select a different authority. Production provisioning and C14 integration remain pending.
3. The [source adapters](../../bootstrap/internal/acquisition/source.go) use fixed file names. Supplying a kit disables networking even if distribution access exists. Without a kit, prefer the verified cache. A cold offline miss stops. An authorized connected request uses HTTPS with no ambient proxy or credentials, at most two explicitly approved redirect hops, a ten-minute request limit and a fifteen-minute acquisition deadline. The synthetic server supplies a single pinned release directory. GitHub asset redirects and separate metadata publication require live qualification.
4. The [verifier](../../bootstrap/internal/acquisition/trust.go) starts from the pinned root and replays successive signed roots. It requests numbered root updates until absent, then checks timestamp, snapshot, targets and manifest in order. The profile permits 16 root transitions, top-level targets only and 1 MiB per metadata file. Snapshot and targets references require SHA-256 and length. Reject expired metadata, a clock earlier than the last checkpoint, rollback and changed bytes at equal versions. A broken chain never selects a fallback release.
5. The [version 2 manifest](../../bootstrap/internal/acquisition/manifest.go) uses exact Go JSON serialization. C05 supersedes the development-only mode inventory with authenticated sizes, SHA-256 digests and modes for every file. Regenerate old test fixtures. Pin the release, minimum safe release, build, platform, OS floor, launcher, dependency lock, Python, database, extensions, Temporal, SDK, schema, worker and reader compatibility. Bind runtime length and SHA-256 to the TUF target. Record the SBOM digest. Checking an actual SBOM, native signatures, live schema compatibility and Apple distribution tickets remains release and staging work.

## C04.3 · Cache, offline recovery and handoff

Use one owner-only directory per trust channel. An exclusive directory lock serializes acquisition. Persist accepted metadata versions, referenced version floors, release identity and the root chain through a synced temporary file and rename. Keep this history when removing cached archives. It assumes intact private local state and a trustworthy system clock. Deleting all state removes local rollback history. Re-provision the trusted launcher on a replacement machine.

An offline kit contains any required numbered root updates, `timestamp.json`, `snapshot.json`, `targets.json`, `manifest.json` and `runtime.zip`. A metadata-only kit can refresh eligibility for an identical cached artifact. An expired cache needs a fresh kit or an explicit authorized refresh. Missing files report a bounded error. The caller can identify the required pinned release without printing paths. The offline kit never chooses a trust anchor.

Allow two full payload attempts on interruption. Restart at byte zero to avoid combining different responses. Reserve room for compressed and expanded content plus policy headroom. Rehash full bytes on reuse. Validate the ZIP central directory, exact inventory, modes, CRC and decompressed sizes without extracting. Reject links, special files, traversal, ambiguous paths and case collisions. Initial limits are 2 GiB compressed, 6 GiB expanded, 10,000 files and an 8 MiB central directory. The fixture format permits regular files only, portable ASCII names and a comment-free ZIP32 container. Qualify those limits against the curated runtime before release.

After successful verification, sync and rename the private partial file to its digest. Return the digest and manifest. [C05](C05_INSTALLATION.md) rechecks the opened object under the staging lock and enforces safe extraction. No downloaded code executes in C04. C12 owns activation.

## C04.4 · Apple Silicon evidence

The [acquisition tests](../../bootstrap/internal/acquisition/acquire_test.go) use disposable keys, synthetic ZIPs and a loopback TLS server. All 24 scenarios passed at development scope. The offline suite passed under macOS network denial with an additional guard before DNS resolution. Go vet, module verification and race tests passed. Acquisition statement coverage was 80.1%.

| Cases   | Evidence                                                                                                                                                                 |
| ------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| A01–A03 | Authorized TLS transfer, offline kit and warm cache with no additional requests                                                                                          |
| A04–A07 | Tampering, invalid signature, unrelated trust root and denial by an unprovisioned controller. Recheck test-key isolation with the actual release binary before shipping. |
| A08–A11 | Expiration, persisted rollback, inconsistent snapshot and authorized root rotation with a metadata-only refresh                                                          |
| A12–A14 | Wrong target, no network grant and prohibited redirect                                                                                                                   |
| A15–A16 | Truncated transfer recovery, exhausted retries and insufficient space using a synthetic reserve                                                                          |
| A17–A18 | Traversal, symlink, mode and expansion violations                                                                                                                        |
| A19–A20 | Four concurrent callers shared one download. Offline acquisition attempted no dial.                                                                                      |
| A21–A23 | Healthy reuse, failed upgrade preserving a sentinel and bounded requests with proxy and credential canaries. The library emits no logs.                                  |
| A24     | C03 probe and CLI tests, 11 qualification runner checks, 71 R0 tests, 11 repeats and two decoded smoke runs with zero skips                                              |

These checks contribute to L01 and L11. They do not close clean-host installation, real distribution or release qualification. Linux execution remains unverified.
