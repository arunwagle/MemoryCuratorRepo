# V2 implementation review

[ADR register](../V2_DESIGN.md) · [R1 plan](R1_IMPLEMENTATION_PLAN.md) · [Qualification](R1_QUALIFICATION.md)

**Development build on Apple Silicon.** A disposable test drives a two-day collection through real PostgreSQL, Temporal and native media tools. The repository Mac `create` command and skill now run the private V2 workflow. No automatic migration, hosted inference, publication, installed production service or release approval has taken place. Linux remains unverified.

## Private source builds

The [private Mac launcher](PRIVATE_MAC.md) provisions the pinned dependencies from an extracted checkout. The collection command uses PostgreSQL, Temporal and isolated offline renderers. The workflow validates proposals and executable plans, records conformance checks and reconciles numbered private editions. Private use does not authorize public distribution.

The installed Mac run verified service restarts, real Keychain-backed credentials, the direct CLI, editable product plans, immutable render revisions, local measurements, first-cut and audio holds, and replay. Inputs were generated images and clips. No private source collection was used. External QA calibration, the complete privacy and retention lifecycle, live hosted routing, release qualification, migration and rollback remain open. Linux stays unverified.

## Coverage against the five decisions

| Decision | Implemented and exercised                                                                                                                                                    | Outstanding                                                                                                                                   |
| -------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| ADR-001  | Versioned catalogs, shot references, per-day observations, proposal validation and render bindings. A first cut stays in the workspace.                                      | Independent checking of factual claims and quotes, full editorial revision migration and semantic evaluation on diverse material.             |
| ADR-002  | Bounded local tools and separate checks for narrative structure, sampled frames, decoded audio, authenticity and technical integrity.                                        | Independent expert calibration, speaker separation, multilingual and code-switched speech coverage, sensitive text and visual redaction.      |
| ADR-003  | Local-only execution, no API spend, disabled publication, worker limits, renderer write confinement, approval and copy checks.                                               | Full policy hierarchy, cross-provider budgets, exceptional approval authority, audience-specific privacy verification and isolated publisher. |
| ADR-004  | PostgreSQL events, tenant scoping, stable content IDs, plan archives, hash lineage and [native visual statistics](../../memory_curator_engine/studio/memory.py) in pgvector. | Learned embeddings, cross-experience corrections and retention, complete memory governance, legacy promotion and optional object storage.     |
| ADR-005  | Temporal product workflows, retries, service restarts, private delivery and reconciliation of [numbered editions](../../memory_curator_engine/studio/edition.py).            | End-to-end cancellation and telemetry, longer fault and load trials, accelerator qualification and full release evidence.                     |

**Interpreting results.** The Mac checks are private conformance tests. They measure concrete properties and do not assign a subjective quality score. A direct CLI invocation cannot attest to editorial review. The skill needs to inspect the material and record its decision before a narrative can be delivered. The current private profile does not provision a qualified speech model. An audible final mix stops at `audio_model_required`. There is no fallback to a paid provider.

## Start with the end-to-end test

Read [the production fixture](../../tests/integration/test_studio.py) alongside [the worker](../../memory_curator_engine/workers/production.py). The fixture generates two images and two clips and runs the same local builders used by the CLI. Each run creates a new temporary root and removes it on exit.

![Five product types, review and private delivery](../V2_studio_lab.png)

[Edit the production diagram](studio_lab.drawio)

1. A scoped submission records its experience, products and operation UUID. The [Temporal parent and children](../../memory_curator_engine/orchestration/temporal/production.py) keep workflow history small. A failed product reports a hold while siblings can finish.
2. The [studio](../../memory_curator_engine/studio/production.py) owns a separate directory per product. It reserves resources, fingerprints sources, invokes plan and review in bounded native processes and records content hashes. The development worker allows at most two simultaneous activities. A timeout stops the process group.
3. [Editorial reasoning](../../memory_curator_engine/studio/editor.py) accepts evidence IDs, compares proposals and compiles a selected order. The default creates labeled heuristic first cuts. The [editorial contracts](../../memory_curator_engine/studio/contracts.py) verify the selected order and observed days against each narrative edit before render. The reel builder applies the selected order to its eligible beats. Other formats still use their existing selection rules. This is a specialist contract and a fallback implementation. No live reasoning model was evaluated.
4. [Quality checks](../../memory_curator_engine/studio/quality.py) reject missing, duplicate, low-scoring, blocking or stale evaluations. Decisions are tied to exact bytes. The development threshold of 80 is provisional. The lab supplies five synthetic assessments and a synthetic reviewer. Those records exercise control flow only. Technical checks independently decode video, check aspect ratio and validate PDF and ZIP structure.
5. Approval archives the plan. Private delivery stages copies, checks their hashes and renames the directory before writing a SQL receipt. A fault between rename and receipt is injected for the albums. Replay must reconcile the matching directory. A conflict or changed source holds delivery. No public destination is available.

## Local runtime

See the [Mac build, installer test and release boundaries](MAC_RELEASE.md).

![Coordinator startup, recovery and shutdown](../V2_r1_services_lab.png)

[Edit the service diagram](r1_services_lab.drawio)

| Area    | Behavior and source                                                                                                                                                                                                                                                                                                                                                                                                                          |
| ------- | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| C09–C10 | [Temporal](../../memory_curator_engine/operations/temporal.py) verifies pinned assets, initializes persistence 1.19 and visibility 1.15, checks a private namespace and requires mutual TLS. The [recovery fixture](../../tests/integration/test_local_lifecycle.py) resumes a waiting workflow after worker and service restart. The startup probe runs independently.                                                                      |
| C11–C13 | [Reservations](../../memory_curator_engine/operations/resources.py) account for CPU, RAM, disk, connections, GPU and workers. GPU capacity defaults to zero. The [supervisor](../../memory_curator_engine/operations/lifecycle.py) releases installation ownership, checks SQL, pollers and visibility, drains workers and stops dependencies in order. [Health](../../memory_curator_engine/operations/health.py) expires after 30 seconds. |
| C14     | The CLI and skill share `local setup`, `start`, `status`, `doctor` and `stop`. Status and doctor require no service imports. The [native launcher](../../bootstrap/internal/installation/launch_darwin.go) requires a verified distribution. Source builds report `release_unavailable` on setup or start. The distribution trust root is intentionally unprovisioned.                                                                       |
| C15–C16 | [Compatibility checks](../../memory_curator_engine/operations/compatibility.py) block mismatched or missing state. The development path reuses an identical generation. Compatible cross-version upgrades and rollback still need candidate histories and migration rehearsal.                                                                                                                                                               |
| C17–C19 | [Lab dispatch](../../scripts/qualify_local.py) requires an allowlisted external controller. [Verification](../../scripts/evidence.py) requires signed, complete observations. The candidate CI job accepts a trusted evidence run ID. No disposable-host controller or signing authority is provisioned in this checkout.                                                                                                                    |

## Data, audio and release boundaries

- [Studio SQL](../../memory_curator_engine/studio/storage.py) is an isolated development migration. Append-only events and row-level security protect scoped calls. The tenant selector is set by the trusted process. Granting arbitrary SQL access would invalidate this trust model. A three-dimensional pgvector fixture exercises hybrid retrieval, provenance filtering and deletion. Production embedding models, retention enforcement and the full governed memory lifecycle need qualification.
- [Audio Intelligence and Audio Director](../../memory_curator_engine/studio/audio.py) accept timestamped multilingual speaker evidence from a provider. Unsupported or ambiguous speech holds the affected derivative. A synthetic test covers two languages, anonymous speakers, repeated intervals, muting and decoded leak checks. The fixture supplies labels. Real diarization, code-switch detection, contextual classification, subtitle and archive privacy, and audience-specific quality thresholds remain open.
- [Migration](../../memory_curator_engine/studio/migration.py) inventories selected legacy JSON files and copies them into a separate immutable-by-convention shadow directory. It checks parity on rerun. Imported review notes confer no authority. Production migration, rollback and canary promotion remain blocked.
- The production test invokes the worker directly under the lab controller. The installed Mac CLI also runs this studio through the private coordinator. A signed distribution, independently verified quality evidence, privacy and failure testing, real upgrade rehearsal and maintainer approval are required before public cutover.

## Reproduction and limitations

Use the [C02 archive procedure](R1_CHECKPOINT_A.md) on Apple Silicon. With the reviewed archive available, the following development checks require no personal files or provider credentials.

```sh
python -m unittest discover -s tests/qualification
python scripts/check_r1.py --registry-only
python scripts/check_r0.py --smoke
/usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote ip "localhost:*"))' python scripts/check_postgres.py /path/to/probe.zip
```

The macOS lab requires loopback and shared memory. It uses synthetic database credentials and a fixture release manifest. macOS rejects nested sandbox profiles. The production fixture therefore runs the media subprocess inside the existing loopback-only controller sandbox. The installed worker was also exercised with the stricter child sandbox on this Mac.

The independent lab must still demonstrate clean installation, network denial, reboot, sleep, sustained pressure, recovery after supervisor loss and the full target matrix. A local test count never substitutes for signed evidence. No personal workstation reboot or destructive host fault is authorized by these commands.

## Local results and open evidence

| Check                    | Apple Silicon result                                                                                                                                                      |
| ------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Offline integration      | 41 service tests and five focused studio checks passed, including restart and replay, both albums, reels, timeline, documentary, archive and interrupted receipt recovery |
| Qualification unit tests | 26 passed, including source setup integrity and incomplete evidence rejection                                                                                             |
| Native launcher          | Four Go packages passed with loopback access and offline dependencies                                                                                                     |
| R0 compatibility         | 71 tests, 11 repeats and two decoded media smoke checks passed with zero skips                                                                                            |
| Packaging                | Built the source distribution and wheel, checked the Python modules and exercised both entry points outside the repository                                                |
| Release evidence         | Blocked as expected without a signed report                                                                                                                               |
| Mac installer            | Three native tests passed with temporary test keys and a synthetic credential broker. Both studio tests passed again under the installed interpreter.                     |
| Offline speech           | Language detection passed for three synthetic clips. Both Spanish samples exceeded the provisional word error threshold. All clips held for review.                       |

The private source launcher passed fresh network acquisition, cached setup without Git metadata, offline archive setup and integrity verification. The installed collection command delivered seven synthetic artifacts across all five product types. The [source studio lab](../../scripts/exercise_private_mac.py) passed draft, missing-review rejection, private delivery and replay with a memory-only credential broker. The separate installed CLI exercise verified Keychain reuse across service restarts. Real-world speech remains unqualified.

All 22 case methods are discoverable across integration and resilience suites. Development tests do not establish clean-host qualification. A production-signed kit, independent lab driver, protected key and both target reports remain prerequisites. Do not promote a public distribution on this evidence.
