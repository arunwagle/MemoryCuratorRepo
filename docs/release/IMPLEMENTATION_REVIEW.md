# V2 implementation review

This is a historical record of development checks. See the [release guide](README.md) for current qualification requirements.

[ADR register](../V2_DESIGN.md) · [R1 plan](../plans/R1_IMPLEMENTATION_PLAN.md) · [Qualification](R1_QUALIFICATION.md)

**Development build on Apple Silicon.** A disposable test drives a two-day collection through real PostgreSQL, Temporal and native media tools. The repository Mac `create` command and skill now run the private V2 workflow. Automatic migration, external publication, installed production services and release approval remain outside the verified path. Explicitly authorized transcription runs separately from offline production. The [Linux development workflow](LINUX.md) checks the shared implementation on Ubuntu x86-64.

## Private source builds

The [private Mac launcher](../v2/PRIVATE_MAC.md) provisions the pinned dependencies from an extracted checkout. The collection command uses PostgreSQL, Temporal and isolated offline renderers. The workflow validates proposals and executable plans, records conformance checks and reconciles numbered private editions. Private use does not authorize public distribution.

The installed Mac run verified service restarts, real Keychain-backed credentials, the direct CLI, editable product plans, immutable render revisions, local measurements, first-cut and audio holds, and replay. The synthetic baseline used generated inputs. A subsequent private camera collection exercised source fingerprinting, multilingual listening review, shot selection, the archive and independent export checks. External QA calibration, the complete privacy and retention lifecycle, general hosted routing, release qualification, migration and rollback remain open. Linux CI uses synthetic fixtures only.

## Long-form review

The [long-form workflow](../v2/LONG_FORM.md) adds bounded selection retries, sampled scene comparisons, score identity checks, chapter transitions and measured checks of compiled cuts. Every new sanitation scan includes a shot overview for editorial inspection. Confirmed exclusions follow the original content hash and source time across products within the private installation. The editor can reverse an incorrect decision. A clean scan does not establish semantic quality or complete speech coverage.

Private review renders exercise the media pipeline. They remain separate from workflow delivery and release qualification. A change to the picture, mix or exclusions requires renewed review.

## Reel and timeline controls

The [studio diagram](../v2/LONG_FORM.md#runtime-controls) traces a private production. The [non-rendering Mac checks](#non-rendering-checks) exercise policy, replay, cancellation, feedback and review logic. The installed-package smoke tests use synthetic media. Commercial release requires separate evidence.

Whisper Tiny previously scored 25% word error on each of two synthetic Spanish samples and 0% on English. The pinned Small model scored 0% on those same three clips and three additional sentences at the unchanged 10% limit. The original public-audio review holds still fired. These are controlled speech checks. They do not estimate error rates on field recordings.

### Current Mac model and recovery checks

- [Speaker grouping](../../scripts/check_mac_voices.py) used two phrases per synthetic voice. The initial short-window test left two turns unresolved. With longer windows the offline worker assigned all six turn midpoints to the expected three anonymous groups in a continuous recording with one-second pauses. The fixture informed calibration. Accurate transcription in wind and separation or transcription of overlapping voices are outside the [private Mac acceptance scope](../v2/decisions/ADR-002.md#audio-intelligence-and-audio-director). Uncertain speech still requires review.
- [CLIP critique](../../memory_curator_engine/studio/semantic.py) measured visual similarity for two alternatives across 36 existing Patagonia thumbnails. Repeating the check produced identical JSON. Separate reel and timeline plans ran through the read-only sandbox. No source edits or captions changed. No factual or geographic inference is authorized.
- [Recovery exercise](../../scripts/check_mac_recovery.py) completed 24 cycles in 120.76 seconds on Apple Silicon. Eight cancellations, eight timeouts and eight storage holds each stopped writes and were followed by a new decodable synthetic output. This covers local renderer interruption. Supervisor loss, reboot, sleep and sustained machine pressure require the independent lab.
- [Mac-only verification](R1_QUALIFICATION.md#private-apple-silicon-host-evidence) keeps the public release gate separate. The private launcher reported a verified installation with release qualification false. There is no trusted independent controller or verification key in this checkout.

Reproduce the checks offline with the pre-provisioned dependencies. The optional checkout environment supplies inference packages. Use the installed media runtime for the recovery exercise.

```sh
.venv/bin/python -B scripts/check_mac_speech.py --model small "$HOME/.cache/huggingface/hub/models--Systran--faster-whisper-small/snapshots/536b0662742c02347bc0e980a01041f333bce120"
.venv/bin/python -B scripts/check_mac_voices.py
python -B scripts/check_mac_recovery.py
```

- [Story criticism](../../memory_curator_engine/studio/story_review.py) compares proposals against eligible evidence and checks caption words and timing. It cannot verify arbitrary factual claims.
- [Listening checks](../../memory_curator_engine/studio/listening.py) flag sensitive context across nearby turns and match reviewed dialogue to final mix spans. Voice hints remain provisional.
- [Stage permissions](../../memory_curator_engine/studio/policy.py) bind local actions to the product and active profile. Speech acquisition has its own priced scope, expiry and durable reservations. A pending receipt blocks blind retries.
- [Stored preferences](../v2/CONTROLS.md#studio-preferences) carry explicit feedback across collections. The studio stores corrections and deletions separately from immutable production records.
- [Worker recovery](../../memory_curator_engine/workers/production.py) gives selected transient preparation failures one recovery workflow per product. Cancellation propagates to the parent and children. Workers check cancellation during encoding and before committing drafts and editions. A blocking native call may finish before the next check. A completed rename requires reconciliation.

## Private Mac memory and spending controls

The [collection memory controls](../v2/CONTROLS.md#collection-memory) provide tenant-scoped pgvector retrieval, expiry and explicit removal of derived indexes. Speech identities and raw text do not enter the new image index. The [shared budget](../v2/CONTROLS.md#recovery-and-approval-limits) binds distinct edits to the parent production. The isolated database tests cover two tenants, opt-out and resume, replacement, deletion, replay and over-budget rejection. Publication and paid remote production remain disabled.

## Five-area Mac verification

1. The story critic checks each day's eligible shots in capture order, reports gaps across thirds of that sequence and proposes unused references for review. This measures coverage by shot count. It cannot establish that every landmark appears.
2. Audio screening checks mixed-language number sequences and nearby phrases. A trusted diarizer can supply speaker boundaries for timestamped words. Overlap stays uncertain. All output speech still requires review.
3. The worker checks deadlines and workspace growth during encoding, rechecks the audience before delivery and holds mismatched billing receipts for reconciliation. Storage checks are periodic and can overshoot between samples.
4. The [preference index](../v2/CONTROLS.md#opt-in-feedback-examples) combines text search and three presence indicators. Tests cover correction, deletion, tenant isolation and a dissenting 1,001st collection. Removing that example restores consensus. These features do not measure semantic similarity between images.
5. A synthetic live FFmpeg test triggers cancellation after output starts and checks termination. The service lab exercises retries and recovery. Independent host qualification remains a separate release requirement.

## Default scored photo stories

The private Mac workflow now schedules up to six products. With photos, the [slideshow child](../../memory_curator_engine/studio/slideshows.py) proposes an overview and a scored movie per chapter. It uses local music and keeps listening approval separate. [Workflow and limits](../v2/PHOTOS.md#daily-floating-slideshows-with-music).

On a temporary two-day collection, missing listening evidence held only the slideshows. After an exact listening review, two daily movies, one scored overview, two books and a capsule matched their reviewed files at delivery. A mixed collection with widescreen clips reached planning for all six products. The separate native installer test exercised all six products together with synthetic media, test approvals and recovery from an interrupted receipt. The synthetic results establish execution and delivery behavior. Creative quality still needs separate evaluation. Six focused album tests passed separately from the baseline and overlap the offline checks.

## Coverage against the five decisions

| Decision | Implemented and exercised                                                                                                                                                    | Outstanding                                                                                                                                   |
| -------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| ADR-001  | Versioned catalogs, shot references, per-day observations, proposal validation and render bindings. A first cut stays in the workspace.                                      | Semantic checking of factual claims and translations, full editorial revision migration and semantic evaluation on diverse material.          |
| ADR-002  | Bounded local tools and separate checks for narrative structure, sampled frames, decoded audio, authenticity and technical integrity.                                        | Independent expert calibration, multilingual and code-switched speech coverage, sensitive text and visual redaction.                          |
| ADR-003  | Offline renderers, separately budgeted audio transcription, disabled publication, worker limits, approval and copy checks.                                                   | Full policy hierarchy, cross-provider budgets, exceptional approval authority, audience-specific privacy verification and isolated publisher. |
| ADR-004  | PostgreSQL events, tenant scoping, stable content IDs, plan archives, hash lineage and [native visual statistics](../../memory_curator_engine/studio/memory.py) in pgvector. | Cross-collection semantic search, erasure of archived workspaces, legacy promotion and optional object storage.                               |
| ADR-005  | Temporal product workflows, retries, service restarts, private delivery and reconciliation of [numbered editions](../../memory_curator_engine/studio/edition.py).            | Sustained encoder load and telemetry, longer fault and load trials, accelerator qualification and full release evidence.                      |

**Interpreting results.** The Mac checks are private conformance tests. They measure concrete properties and do not assign a subjective quality score. A direct CLI invocation cannot attest to editorial review. The skill needs to inspect the material and record its decision before a narrative can be delivered. The current private profile does not provision a qualified speech model. An audible final mix without an exact editor review or a qualified model stops at `audio_model_required`. There is no fallback to a paid provider.

## Speech and revision handling

The [Mac workflow](../v2/AUDIO.md#review-voices-and-final-mixes) reuses decoded audio fingerprints and separates untrusted suggestions from reviewed excerpts. The editor can correct an excerpt, preserve a sentence across a cut and inspect an audio-only preview. Reviewed mix evidence covers the final decoded timeline. Replacing the audio invalidates that evidence. The source recording remains unchanged.

The [analysis cache](../../memory_curator_engine/studio/analysis_cache.py) shares verified camera observations across eligible video-only products. The [coordinator](../../memory_curator_engine/studio/coordinator.py) branches an immutable revision from the editable workspace. An identical, previously assessed product in a sibling branch can reuse a verified draft. The new branch records its origin and runs the delivery gates again. No approval transfers between branches.

## Start with the end-to-end test

Read [the production fixture](../../tests/integration/test_studio.py) alongside [the worker](../../memory_curator_engine/workers/production.py). The fixture generates two images and two clips and runs the same local builders used by the CLI. Each run creates a new temporary root and removes it on exit.

![Five product types, review and private delivery](../V2_studio_lab.png)

[Edit the production diagram](../v2/studio_lab.drawio)

1. A scoped submission records its experience, products and operation UUID. The [Temporal parent and children](../../memory_curator_engine/orchestration/temporal/production.py) keep workflow history small. A failed product reports a hold while siblings can finish.
2. The [studio](../../memory_curator_engine/studio/production.py) owns a separate directory per product. It reserves resources, fingerprints sources, invokes plan and review in bounded native processes and records content hashes. The development worker allows at most two simultaneous activities. A timeout stops the process group.
3. [Editorial reasoning](../../memory_curator_engine/studio/editor.py) accepts evidence IDs, compares proposals and compiles a selected order. The default creates labeled heuristic first cuts. The [editorial contracts](../../memory_curator_engine/studio/contracts.py) verify the selected order and observed days against each narrative edit before render. The reel builder applies the selected order to its eligible beats. Other formats still use their existing selection rules. This is a specialist contract and a fallback implementation. No live reasoning model was evaluated.
4. [Quality checks](../../memory_curator_engine/studio/quality.py) reject missing, duplicate, low-scoring, blocking or stale evaluations. Decisions are tied to exact bytes. The development threshold of 80 is provisional. The lab supplies five synthetic assessments and a synthetic reviewer. Those records exercise control flow only. Technical checks independently decode video, check aspect ratio and validate PDF and ZIP structure.
5. Approval archives the plan. Private delivery stages copies, checks their hashes and renames the directory before writing a SQL receipt. A fault between rename and receipt is injected for the albums. Replay must reconcile the matching directory. A conflict or changed source holds delivery. No public destination is available.

## Local runtime

See the [Mac build, installer test and release boundaries](MAC_RELEASE.md).

![Coordinator startup, recovery and shutdown](../V2_r1_services_lab.png)

[Edit the service diagram](../v2/r1_services_lab.drawio)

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

Use the [C02 archive procedure](../plans/R1_CHECKPOINT_A.md) on Apple Silicon. With the reviewed archive available, the following development checks require no personal files or provider credentials.

```sh
python -m unittest discover -s tests/qualification
python scripts/check_r1.py --registry-only
python scripts/check_r0.py --smoke
/usr/bin/sandbox-exec -p '(version 1)(allow default)(deny network-outbound)(allow network-outbound (remote ip "localhost:*"))' python scripts/check_postgres.py /path/to/probe.zip
```

The macOS lab requires loopback and shared memory. It uses synthetic database credentials and a fixture release manifest. macOS rejects nested sandbox profiles. The production fixture therefore runs the media subprocess inside the existing loopback-only controller sandbox. The installed worker was also exercised with the stricter child sandbox on this Mac.

The independent lab must still demonstrate clean installation, network denial, reboot, sleep, sustained pressure, recovery after supervisor loss and the full target matrix. A local test count never substitutes for signed evidence. No personal workstation reboot or destructive host fault is authorized by these commands.

## Local results and open evidence

| Check                    | Apple Silicon result                                                                                                                                                                   |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Mac integration          | 140 tests passed in a disposable runtime, including real PostgreSQL and Temporal, cancellation, selective retry, synthetic media production and receipt recovery.                      |
| Studio controls          | 93 offline checks passed. These overlap the integration suite and are counted separately.                                                                                              |
| Private media            | In a previous run, one reel and a chronological four-day timeline passed the five review dimensions. An audio timestamp gap and ambiguous lens findings were caught during validation. |
| Qualification unit tests | 26 passed, including source setup integrity and incomplete evidence rejection                                                                                                          |
| Native launcher          | Four Go packages passed with loopback access and offline dependencies                                                                                                                  |
| R0 compatibility         | 71 tests, 11 repeats and two decoded media smoke checks passed with zero skips                                                                                                         |
| Packaging                | Built the source distribution and wheel, checked the Python modules and exercised both entry points outside the repository                                                             |
| Release evidence         | Blocked as expected without a signed report                                                                                                                                            |
| Mac installer            | Three native tests passed against a temporary source snapshot with test keys and a synthetic credential broker. Both studio tests passed again under the installed interpreter.        |
| Offline speech           | Small passed six synthetic samples. Tiny exceeded the threshold on both original Spanish samples.                                                                                      |

The private source launcher passed fresh network acquisition, cached setup without Git metadata, offline archive setup and integrity verification. Before the slideshow split, the installed collection command delivered seven synthetic artifacts across the original five product types. The [source studio lab](../../scripts/exercise_private_mac.py) passed draft, missing-review rejection, private delivery and replay with a memory-only credential broker. The separate installed CLI exercise verified Keychain reuse across service restarts. Real-world speech remains unqualified.

All 22 case methods are discoverable across integration and resilience suites. Development tests do not establish clean-host qualification. A production-signed kit, independent lab driver, protected key and both target reports remain prerequisites. Do not promote a public distribution on this evidence.

## Non-rendering checks

Run `python scripts/check_postgres.py ARCHIVE --controls-only` on Apple Silicon with the reviewed local probe archive. The first suite prohibits subprocesses and network connections. The second uses disposable PostgreSQL and Temporal services on loopback with a simulated preparation activity. It exercises preference scope, deletion, failure isolation, replay and cancellation. Neither suite certifies the final audiovisual output or replaces [release qualification](R1_QUALIFICATION.md).
