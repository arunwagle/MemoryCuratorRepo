# C03 · Bootstrap technology and distribution decisions

> Planning record. For what runs today, see the [private studio architecture](../v2/README.md).

[Checkpoint A](R1_CHECKPOINT_A.md) · [Commit plan](R1_IMPLEMENTATION_PLAN.md) · [Installation requirements](R1_LOCAL_FOUNDATIONS.md#accepted-installation-requirements)

**Decision status.** The maintainer accepted macOS arm64 feasibility at C02 (`39f249f`). Linux x86-64 runtime execution remains unverified. Both targets stay in the qualification registry. The maintainer accepted [all twelve decisions](R1_LOCAL_FOUNDATIONS.md#accepted-bootstrap-decisions). Only the read-only Go probe is in C03. The [C04 feasibility evaluation](C04_ACQUISITION.md) selected Go TUF for metadata verification.

## Local C03 results

The [Go probe and build instructions](../../bootstrap/README.md) are available for development. On the Apple Silicon development Mac, two builds produced identical bytes. With an empty temporary home, networking denied and no executables on the search path, the launcher reported `macos-arm64` and `target_match`. Denying writes also produced `storage_not_writable`. Go tests and vet passed. The R0 run passed 71 tests, 11 repeat checks and both smoke runs with zero skips.

Translated execution, low disk space and the Linux hold were tested with synthetic facts. Linux execution, clean-machine qualification, production signing and installation remain outstanding.

## One launcher before Python

The skill and terminal should find the same trusted executable. The launcher identifies a compatible runtime and, after later installation work, hands off to the private interpreter by absolute path. Python continues to own media processing, PostgreSQL and Temporal lifecycle, governance and editorial work. Preserve the existing Python console entry point for developer installations. Avoid resolving the launcher recursively through `PATH`.

| Candidate         | Fit for this project                                                                                                                                                                                             | Cost to evaluate                                                                                                                                    |
| ----------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Go · selected** | A small team can implement the native entry point, JSON report, process handoff and later network client in one language across the two targets. Start with the standard library and isolated platform adapters. | Adds a pinned build toolchain. Validate native dependencies, binary size, Gatekeeper behavior and any macOS-specific calls.                         |
| Rust              | Strong alternative for systems work, with explicit target support and memory safety.                                                                                                                             | More compiler and dependency management for a thin launcher. Prefer it if the maintainers already support Rust or the launcher grows substantially. |
| Swift             | Strong macOS integration and available Apple development tooling.                                                                                                                                                | Budget for independent Linux runtime packaging and parity tests. Reconsider if product scope becomes Apple-only.                                    |
| Frozen Python     | Reuses familiar code and can embed its own interpreter.                                                                                                                                                          | Duplicates interpreter packaging before selecting the real runtime. Adds another interpreter and dependency set to patch and verify.                |

The selection is an engineering judgment. No comparative size or speed benchmark was run. Compare [Go executable builds](https://go.dev/doc/tutorial/compile-install), [Rust targets](https://doc.rust-lang.org/rustc/platform-support.html) and [Swift platforms](https://www.swift.org/install/).

## Commit boundaries

- **C03** builds a standalone host probe under `bootstrap/`. Return a versioned report containing OS, native and process architecture, translation state, resource availability, installation status, compatible target and a safe reason code. Distinguish a translated process on Apple Silicon from an Intel host. Resolve only a local trusted target description. On Linux identify the candidate and report unverified status. Never imply runtime support. No downloads, package activation, database start or media inspection.
- **C04** verifies release metadata and acquires only the selected signed artifacts from an authorized origin or offline kit. Verify before extraction. Keep provider, model and media permissions separate.
- **C05–C06** stage immutable versioned components under a per-user lock and independently govern model requests. **C12** activates a generation after mandatory checks. **C14** wires the skill and CLI to the launcher. Keep the R0 route available throughout qualification.
- **C17–C19** qualify actual clean hosts, including offline first launch, invalid signatures, old metadata, bad redirects, key rotation, missing dependencies and rollback. Retain separate engineering, maintainer and release decisions.

C03 passes its focused review when an ordinary Apple Silicon user can obtain an accurate report without system Python, Go on the end-user path, network access, privilege elevation or side effects. Test unsupported hosts, translated execution, low space, existing state and missing state. A cross-build cannot close the Linux gate.

## Distribution design

Publish one immutable release per version and platform. A protected build resolves upstream dependencies once. The user's machine only acquires curated MemoryCurator artifacts. Start with an approved HTTPS release origin such as GitHub Releases, subject to repository access and distribution rights. Do not require an end-user GitHub token in the standard path. If an origin is private, provide an authorized offline kit or another approved channel.

| Unit            | Contents                                                                                                                                         | Update rule                                                                                                           |
| --------------- | ------------------------------------------------------------------------------------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------------------- |
| Launcher        | Native executable, trusted initial metadata and skill integration files                                                                          | Deliver through an independently trusted distribution channel. Replace via a new approved launcher package initially. |
| Managed runtime | Application, Python, curated native libraries, media tools, PostgreSQL with pgvector and btree_gin, Temporal, matching schema assets and notices | Start with one coherent runtime per target. Reuse it until an approved upgrade. Keep user state outside the package.  |
| Optional models | Independently versioned model files and license metadata                                                                                         | Acquire per capability and permission. Support preloaded copies.                                                      |

Offer a small connected package plus a full offline kit carrying the same runtime bytes and signed metadata. A healthy installed runtime stays usable without update checks. Reject expired metadata for new installs or upgrades and request an updated offline kit. Never silently connect from offline mode. Keep application release versions separate from the minimum safe release authorized by signed metadata.

The C02 ZIP is a laboratory input archive. It contains unused upstream files, including an additional PostgreSQL distribution. Build a curated payload before release. Clear redistribution obligations for codecs, bundled libraries, extensions and models. Validate the pgvector binary against the actual server, retain the Temporal membership port constraint and resolve the PyAV/OpenCV library collision. No release size or minimum OS is certified yet.

## Signing and release gates

1. **Trust the launcher first.** For public Mac distribution, use Developer ID Application signing for executable components, hardened runtime where required, notarization and a stapled, signed disk image. A disk image is a transport container. The application stays headless. Validate the actual offline launch path after copying out of the image. Follow Apple's [packaging guide](https://developer.apple.com/documentation/xcode/packaging-mac-software-for-distribution) and [custom installer notarization workflow](https://developer.apple.com/documentation/security/customizing-the-notarization-workflow). Standalone CLI executables and ZIP files cannot be stapled directly. For custom installers, qualify the payload and installer separately, with the payload first.
2. **Authorize updates separately.** Evaluate [The Update Framework](https://theupdateframework.io/docs/metadata/) with the maintained [Go client](https://github.com/theupdateframework/go-tuf). Bootstrap trust from root metadata in the trusted launcher. Keep root keys offline, separate routine signing authority and rehearse rotation. Pin target OS, CPU, build ID, dependency lock, size, digest and compatibility. A public key packaged beside a test archive is insufficient.
3. **Protect signing authority.** Keep signing identities outside source control, developer fixtures, agents and ordinary pull-request jobs. Use a protected signing job and explicit release approval. Separate test and production trust roots. The production launcher rejects test signatures. Local C03 development does not require release credentials.
4. **Freeze final bytes.** Sign nested native code first. Notarize and staple eligible final containers before computing their release digests. Verify platform signatures, package identity and update metadata independently. Test the exact artifacts that will ship. Preserve the last compatible generation on rejection and never downgrade a live database.

**Release boundary.** Keep actual distribution blocked until compatibility, rights, production signing and clean-host evidence are reviewed.
