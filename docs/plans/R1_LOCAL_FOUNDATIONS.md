# R1 · Local foundations

> Planning record. For what runs today, see the [private studio architecture](../v2/README.md).

[End-to-end development review](../release/IMPLEMENTATION_REVIEW.md) · [Editable managed service diagram](../v2/r1_services_lab.drawio)

[Checkpoint A results](R1_CHECKPOINT_A.md) · macOS feasibility accepted. Linux execution remains unverified. [C03 technology decisions](C03_BOOTSTRAP_REVIEW.md) · [Local probe results](C03_BOOTSTRAP_REVIEW.md#local-c03-results).

**Design and implementation plan accepted.** R1 has 40 baseline requirements across installation (6), storage and orchestration (10), lifecycle (10) and qualification (14). The twelve [bootstrap decisions](#accepted-bootstrap-decisions) refine these requirements. R1.6 defines the scope of local rollback and fresh installation. The maintainer [accepted R0](../release/R0_BASELINE.md#maintainer-decision) at `55af2a5`. C01 isolates R0 discovery. C02 builds test bundles and probes native feasibility. C03 provides host detection. [C04](C04_ACQUISITION.md) verifies synthetic releases before installation. [C05](C05_INSTALLATION.md) stages a private candidate without activating it. [C06](C06_MODELS_AND_COSTS.md) provisions synthetic models and previews simulated costs. [C07](C07_POSTGRES.md) provisions isolated PostgreSQL stores on Apple Silicon. R1 qualification is pending. Proposed commands and paths below describe the target.

[Review the 19 commits](R1_IMPLEMENTATION_PLAN.md) · [Qualification procedure](../release/R1_QUALIFICATION.md) · [Dependency graph](#dependency-order-and-change-sets) · [Case matrix](#acceptance-matrix) · [V2 architecture](../V2_DESIGN.md)

## What R1 delivers

A trusted launcher provisions a private local stack on demand. A short synthetic workflow demonstrates readiness. A second workflow proves durable recovery after interruption on the same installation. On a new machine, supply the media again. R1 leaves existing media commands on their R0 path. Production orchestration, governed memory import, provider routing and release authorization remain later work.

| Design boundary                                                                      | Accepted scope                 | Implementation review                   |
| ------------------------------------------------------------------------------------ | ------------------------------ | --------------------------------------- |
| [R1.1–R1.2 installation](#accepted-installation-requirements)                        | R1-Z01–Z06                     | C02–C06 and activation in C12           |
| [R1.3–R1.4 storage and orchestration](#accepted-storage-and-orchestration-decisions) | R1-D01–D10                     | C07–C11, C15 and reboot in C17          |
| [R1.5 lifecycle](#r15--lifecycle-management)                                         | R1-L01–L10                     | C11–C14                                 |
| [R1.6 fresh starts](#r16--local-upgrade-safety-and-fresh-starts)                     | No disaster recovery subsystem | C15–C16                                 |
| [R1.7 qualification](#r17--qualification-and-governance)                             | R1-Q01–Q14                     | C01, tests with each change and C17–C19 |

## Accepted installation requirements

![Go probe reports host compatibility without installing anything](../V2_r1_bootstrap.png)

[Editable draw.io source](../v2/r1_bootstrap.drawio) · [Full-size PNG](../V2_r1_bootstrap.png)

| ID     | Accepted requirement                                                                                                                                                        | Qualification |
| ------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------- |
| R1-Z01 | Ship a trusted self-contained native launcher with the skill and CLI distribution. It can verify and install the bundled interpreter before importing any application code. | L10           |
| R1-Z02 | Detect OS, architecture, CPU, available RAM, accelerators, free space, permissions, ports and existing state. Resolve one compatible signed lock automatically.             | L01, L10      |
| R1-Z03 | Prefer verified local resources. Automatically acquire the pinned bundle when policy permits. Always support fully offline setup and repair.                                | L01, L11      |
| R1-Z04 | Use private, versioned per-user releases. Preserve durable data and system installations. Require no routine administrator access.                                          | L02, L10      |
| R1-Z05 | Run readiness checks on demand. Bound repair attempts, verify the result and stop on unsafe conditions.                                                                     | L05, L12      |
| R1-Z06 | Provision only requested model capabilities under separate policy. Support preloaded models and a documented fallback or hold.                                              | L13           |

**What the user supplies.** After obtaining the trusted launcher through the distribution channel, the user supplies a folder to the skill or CLI. The launcher owns installation before Python is available. The agent never constructs shell installation commands. Defaults cover ports, database names, credentials, resource limits and service startup. An exceptional permission request names the action, purpose and scope. Unattended execution returns a safe hold. No mandatory UI, cloud account, Docker, YAML or system package manager.

**Rollout boundary.** R1 proves the launcher through a synthetic lifecycle request. Existing R0 media commands remain service-free during qualification. When production adopts the V2 path, the same `ensure_ready` operation will run automatically before processing a folder. Help and diagnostics remain read-only. The launcher's built-in status can report an absent runtime without installing Python.

## Accepted bootstrap decisions

The [technology comparison and signing design](C03_BOOTSTRAP_REVIEW.md) records the rationale. Acceptance authorizes the C03 probe. Later work retains its own checks and permissions.

| ID        | Decision                                                                                                     | Boundary                            |
| --------- | ------------------------------------------------------------------------------------------------------------ | ----------------------------------- |
| R1-C03-01 | Use Go for the standalone native launcher.                                                                   | C03                                 |
| R1-C03-02 | Retain Python for application logic and reasoning.                                                           | C14 handoff                         |
| R1-C03-03 | Keep bootstrap separate from service, editorial and production logic.                                        | C03–C14                             |
| R1-C03-04 | Version the launcher, managed runtime and optional models separately.                                        | C04–C06                             |
| R1-C03-05 | Select a curated, pinned runtime using target metadata.                                                      | C03 selection, C04 verification     |
| R1-C03-06 | Use authorized GitHub Releases and offline kits with identical runtime artifacts.                            | C04, subject to distribution rights |
| R1-C03-07 | Require Developer ID signing and notarization for public Mac distribution. Test offline ticket availability. | C17–C19 and R6                      |
| R1-C03-08 | Evaluate TUF before adopting an update verification implementation.                                          | C04 feasibility decision            |
| R1-C03-09 | Separate test, production release and root signing authority.                                                | C04 and release gates               |
| R1-C03-10 | Stage immutable versions and permit rollback only when compatible with live state.                           | C05, C12, C15                       |
| R1-C03-11 | Require read-only host assessment with no system Python, network or service dependency.                      | C03, L10                            |
| R1-C03-12 | Target Apple Silicon first. Keep Linux execution unverified until separately qualified.                      | C03, C17                            |

![Distribution units, signing authorities and offline and connected delivery](../V2_r1_distribution.png)

[Editable draw.io source](../v2/r1_distribution.drawio) · [Full-size PNG](../V2_r1_distribution.png)

## Accepted acquisition decisions

These fourteen refinements of R1-Z03 retain the 19-commit plan. [C04 evaluation and acceptance evidence](C04_ACQUISITION.md) covers the client decision and test boundaries.

| ID        | Decision                                                                                                                       |
| --------- | ------------------------------------------------------------------------------------------------------------------------------ |
| R1-C04-01 | Ship one immutable, curated runtime for each qualified platform.                                                               |
| R1-C04-02 | Version the launcher, runtime and optional models independently.                                                               |
| R1-C04-03 | Use authorized GitHub Releases for immutable assets after redistribution review. Maintain fresh metadata separately.           |
| R1-C04-04 | Evaluate the Go TUF client before adoption. Require offline operation, rotation, rollback protection and restricted transport. |
| R1-C04-05 | Embed the initial trusted root in the independently trusted launcher. Reject roots supplied solely by the kit.                 |
| R1-C04-06 | Separate offline root, production release, timestamp, Apple and disposable test authorities.                                   |
| R1-C04-07 | Require Developer ID signing, notarization and offline ticket validation for public Mac releases.                              |
| R1-C04-08 | Authenticate a versioned manifest covering build identity, dependencies, compatibility, size and integrity.                    |
| R1-C04-09 | Use identical runtime bytes offline. Accept refreshed signed metadata for an unchanged eligible package.                       |
| R1-C04-10 | Keep private partial files and a verified digest cache. Serialize writers and recover interrupted transfers safely.            |
| R1-C04-11 | Enforce network, archive, storage and privacy limits in the launcher independently of agent reasoning.                         |
| R1-C04-12 | Allow authorized first acquisition and repair. Require explicit upgrades. Skip background checks.                              |
| R1-C04-13 | Preserve healthy generations on failure. Enforce minimum safe versions and compatibility before any downgrade.                 |
| R1-C04-14 | Use synthetic releases, isolated test keys and the A01–A24 matrix. Keep Linux unverified.                                      |

![Acquisition channels and verification before handoff](../V2_r1_acquisition.png)

[Editable draw.io source](../v2/r1_acquisition.drawio) · [Full-size PNG](../V2_r1_acquisition.png)

## Accepted staging decisions

[Installation contract and evidence](C05_INSTALLATION.md) · R1-Z04 · Linux unverified

| ID        | Decision                                                                                                                   |
| --------- | -------------------------------------------------------------------------------------------------------------------------- |
| R1-C05-01 | Resolve a private per-user root under macOS Application Support.                                                           |
| R1-C05-02 | Derive routine settings. Require no administrator, YAML or system Python for staging.                                      |
| R1-C05-03 | Create immutable native runtime generations.                                                                               |
| R1-C05-04 | Separate releases, staging, acquisition history, persistent data, models, credential references and logs.                  |
| R1-C05-05 | Use a versioned installation journal with synced atomic replacement.                                                       |
| R1-C05-06 | Validate and seal a candidate before activation eligibility. C12 owns activation.                                          |
| R1-C05-07 | Authenticate each file’s size, SHA-256 and mode in the release manifest.                                                   |
| R1-C05-08 | Enforce safe extraction, ownership and containment at the destination.                                                     |
| R1-C05-09 | Release the C04 cache lock before taking a bounded exclusive installation lock. Recheck state under lock.                  |
| R1-C05-10 | Hand one inherited lock to the isolated Python coordinator. Prevent inheritance by services.                               |
| R1-C05-11 | Reconcile disk state after interruption. Restart owned partial extraction from verified bytes.                             |
| R1-C05-12 | Protect active and previous compatible generations. C12 and C15 own selection.                                             |
| R1-C05-13 | Require release authorization and live compatibility evidence for rollback. Preserve TUF history.                          |
| R1-C05-14 | Clean only positively identified obsolete resources. Defer retirement of installed generations until eligibility is known. |
| R1-C05-15 | Exercise I01–I28 with fault injection, concurrency, offline checks and regression tests.                                   |

![Private generation staging and handoff](../V2_r1_staging.png)

[Editable staging diagram](../v2/r1_staging.drawio) · [Full size](../V2_r1_staging.png)

![Reconciliation and rollback boundaries](../V2_r1_reconcile.png)

[Editable recovery diagram](../v2/r1_reconcile.drawio) · [Full size](../V2_r1_reconcile.png)

## Accepted model and spending decisions

[Capability and forecast contracts](C06_MODELS_AND_COSTS.md) · R1-Z06 · L13

| ID        | Decision                                                                                         | Owner         |
| --------- | ------------------------------------------------------------------------------------------------ | ------------- |
| R1-C06-01 | Use V2 capability contracts without inheriting V1 model choices or performance assumptions.      | C06           |
| R1-C06-02 | Target OpenAI first for commercial inference. Use synthetic offers only during R1.               | C06, R4B      |
| R1-C06-03 | Keep provider-independent capability, resource and price contracts.                              | C06           |
| R1-C06-04 | Offer hybrid operation after explicit authorization. Keep the unconfigured default local.        | R2, R4B       |
| R1-C06-05 | Keep media processing, rendering, storage and orchestration local.                               | R1–R4B        |
| R1-C06-06 | Require no model for installation or core readiness.                                             | C06, C12      |
| R1-C06-07 | Acquire only requested, licensed local models under a separate grant.                            | C06           |
| R1-C06-08 | Select eligible models by capability, quality, privacy, capacity and cost.                       | C06, C11, R4B |
| R1-C06-09 | Analyze progressively and minimize approved external payloads.                                   | R2, R4B       |
| R1-C06-10 | Reuse valid evidence across products and reprice only remaining work.                            | C06, R4A      |
| R1-C06-11 | Reserve hierarchically across period, experience, product, agent and request in one transaction. | R2–R3         |
| R1-C06-12 | Never escalate to paid inference, switch provider or buy credits automatically.                  | C06, R2–R4B   |
| R1-C06-13 | Adapt Mac concurrency to pressure without silently lowering quality.                             | C11, R4B      |
| R1-C06-14 | Allow labeled local fallback, preserve work and hold required checks offline.                    | C06, R3, R5   |
| R1-C06-15 | Protect initial provider authorization and reuse within scope. Require no routine setup.         | R2, R4B       |
| R1-C06-16 | Estimate costs before any paid work, including mandatory evaluation and retries.                 | C06, R2–R3    |
| R1-C06-17 | Separate the estimated range and bounded maximum from an approved spending ceiling.              | C06, R2       |
| R1-C06-18 | Require renewed approval for higher spending or a changed scope.                                 | R2–R3         |
| R1-C06-19 | Report estimated, reserved, actual and unresolved spending by production stage.                  | R3–R4B        |
| R1-C06-20 | Measure forecast accuracy and calibrate estimates against reconciled usage.                      | R5            |

![Local model selection, verification and fallback](../V2_r1_models.png)

[Editable provisioning diagram](../v2/r1_models.drawio) · [Full size](../V2_r1_models.png)

![Cost estimation and later spending controls](../V2_r1_cost.png)

[Editable spending diagram](../v2/r1_cost.drawio) · [Full size](../V2_r1_cost.png)

## Accepted storage and orchestration decisions

| ID     | Decision                                                                                                                            | Qualification |
| ------ | ----------------------------------------------------------------------------------------------------------------------------------- | ------------- |
| R1-D01 | Operate one private PostgreSQL cluster with separate application, Temporal persistence and visibility databases.                    | L02, L03      |
| R1-D02 | Separate administrative, migration and runtime credentials. Scope each login to its database and purpose.                           | L03           |
| R1-D03 | Keep original media and generated binaries outside SQL. Record references, lineage and digests in application storage.              | L17           |
| R1-D04 | Use SQLAlchemy for application persistence and Alembic for application migrations. Temporal owns its schemas through its own tools. | L03, L16      |
| R1-D05 | Use a persistent private self-hosted Temporal Service with an authenticated namespace and native workers.                           | L04, L05      |
| R1-D06 | Assign an application operation ID independent of workflow, run and retry IDs. Reuse it on retries and reject conflicting inputs.   | L14           |
| R1-D07 | Separate a short startup readiness workflow from the interruptible recovery qualification workflow.                                 | L04, L18      |
| R1-D08 | Require crash, retry, service restart and real host reboot evidence before qualification.                                           | L04, L14      |
| R1-D09 | Budget PostgreSQL, Temporal and workers together. Reserve headroom for the host and recovery.                                       | L15           |
| R1-D10 | Version the workflow, payload and database compatibility contracts. Require replay and migration evidence before activation.        | L16           |

## Implementation choices and constraints

| Approach                                                                                                            | Why choose it                                                                                                        | Cost and constraint                                                                                                                                           |
| ------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Start with native, per-user bundles for Apple Silicon macOS and x86-64 Linux.                                       | No mandatory container runtime, administrator account, cloud or web interface. Native workers can use local devices. | Separate builds, signatures and redistribution review for each platform. Full R1 qualification still requires both targets. Keep the R0 compatibility matrix. |
| Accepted · Use one managed PostgreSQL cluster with three databases and one persistent self-hosted Temporal Service. | One lifecycle and shared local administration. Separate application and service credentials.                         | One host is a shared failure domain. Keep SQL connections and storage bounded. No high availability claim.                                                    |
| Expose additive lifecycle operations in the existing CLI and skill. Exercise a synthetic worker first.              | Users keep the folder-only workflow. R1 can prove durable execution without moving a single production.              | Existing media commands remain on R0 during R1. Reuse the same startup function on demand when a production path adopts V2.                                   |

**Open implementation choices.** Host coverage and the staging boundary still require qualification. If native packaging fails on either target, bring evidence and a separately costed service-container option back for review. Never install an alternate runtime silently.

## Dependency order and change sets

![Implementation prerequisites across C01 through C19](../V2_r1_dependencies.png)

[Editable draw.io source](../v2/r1_dependencies.drawio) · [Full-size PNG](../V2_r1_dependencies.png) · [Commit scopes and proof](R1_IMPLEMENTATION_PLAN.md#dependency-graph)

Each row describes a work package. C01 establishes test isolation and case registration before feature work. The two branches after staging join at C12. Final activation requires real service checks. Keep the [R0 checks](../../scripts/check_r0.py) running throughout. Paths under `operations/`, `persistence/`, `workers/` and `orchestration/` are relative to `memory_curator_engine/`.

| Step                                         | Requires                      | Proposed files and interfaces                                                                                                                                                                             | Proof before proceeding                                                                                                                                                                                                                    |
| -------------------------------------------- | ----------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| R1.1 · Feasibility and locks                 | Plan approval and C01         | `bootstrap/` native launcher, `deploy/local/targets.json`, `deploy/local/locks/`, `scripts/build_local_bundle.py`, [pyproject.toml](../../pyproject.toml) optional local dependencies                     | Build a minimal signed bundle for each host. Record exact versions, binary provenance, licensing, sizes, OS floors, CPU requirements and offline dependencies. Boot the real server with both SQL schemas. Block unsupported combinations. |
| R1.2 · Installer                             | R1.1                          | `bootstrap/` host detection, acquisition and verification. `operations/state.py`, `locking.py` and `models.py` for managed resources. Define `probe_host`, `verify_bundle` and `ensure_installed`.        | Verify before execution. Repeated installs converge. Faults leave the active generation and unrelated services intact.                                                                                                                     |
| R1.3 · Storage                               | R1.2                          | `operations/postgres.py`, `persistence/engine.py`, `migrations/env.py`, `migrations/versions/`. Define `ensure_cluster` and `check_schema`.                                                               | Reopen a synthetic SQL row after restart. Verify pgvector and full-text queries and denied cross-role access.                                                                                                                              |
| R1.4 · Orchestration                         | R1.3                          | `operations/temporal.py`, `deploy/local/temporal/`, `orchestration/temporal/probe.py`, `workers/probe.py`. Define `ensure_namespace`, `run_readiness_probe` and `run_recovery_fixture`.                   | Resume a waiting workflow after service and worker loss. Verify original run identity and visibility.                                                                                                                                      |
| R1.5 · Control and diagnostics               | R1.2–R1.4                     | `operations/lifecycle.py`, `health.py`, `resources.py`, `compatibility.py`, `telemetry.py`, [CLI dispatch](../../memory_curator_engine/cli.py) and [skill](../../.agents/skills/memory-curator/SKILL.md). | Two clients share one stack. Read-only commands leave it stopped. Diagnose missing dependencies without private data.                                                                                                                      |
| R1.6 · Local upgrade safety and fresh starts | R1.5                          | Reuse lifecycle and compatibility checks. Exercise fresh setup independently of any old host.                                                                                                             | Fresh installation accepts available inputs. Failed upgrades leave existing state intact.                                                                                                                                                  |
| R1.7 · Qualification                         | C01 first, all steps for exit | `scripts/check_r1.py`, [CI](../../.github/workflows/ci.yml), release checklist, this report and diagrams                                                                                                  | Attach evidence for the exact candidate, including offline and reboot runs. Require maintainer acceptance before R2.                                                                                                                       |

### What the bundle must contain

Lock PostgreSQL, matching pgvector binaries, Temporal Server and schema tools, persistence and visibility schema assets, a compatible Python interpreter and wheelhouse, Temporal Python SDK, SQLAlchemy, PostgreSQL driver, Alembic, local OpenTelemetry components and probe code. Include native libraries and codec probes. Provide a manifest slot for separately licensed optional models. The mandatory probe requires no model or provider key.

Separate the connected build from offline execution. The builder emits a signed manifest with format version, target, build ID, component versions, relative paths, lengths, digests, license notices, schema ranges and required free space. Ship the verification key with the trusted installer independently of the bundle. Reject unknown signers, unsupported versions, unexpected files, escaping paths, links and oversized expansion. Verify staged bytes again before activation. Resolve versions at build time. The launcher can fetch the exact signed target from an approved source. Never invoke an online package solver during setup or repair.

### Acquisition and permissions

1. Inspect the active generation and cached manifest locally. For a compatible healthy installation skip acquisition. A supplied offline bundle or offline policy disables all outbound access including update checks and DNS. A missing offline artifact returns its identifier and a local remediation step.
2. When no usable local copy exists, check an independently trusted installation policy before contacting the approved distribution origin. Limit requests to the release and platform identifiers. Reject unapproved redirects. Bound attempts, total time and bytes. Cache partial transfers privately and verify the complete package before use. Never fall back to a different version after a failed signature check.
3. Keep distribution access, model acquisition, paid inference, media egress and publication separate. Before the full governance runtime exists, the launcher enforces a narrow local allowlist with deny-by-default behavior. A bundle cannot grant itself permission. Verify optional model license, target compatibility, size, digest and storage budget before activating it. A denied model request cannot trigger remote inference.
4. R1 exercises `ensure_capability` with a signed synthetic model fixture and an offline cache. No model is needed for installation or the readiness probe. R4B and R5 qualify real model routing, intelligence and quality. Block only the affected capability if there is no permitted fallback.

## Setup and interrupted installation

![Bundle verification, lock, reusable resources and activation](../V2_r1_setup.png)

[Editable draw.io source](../v2/r1_setup.drawio) · [Full-size PNG](../V2_r1_setup.png)

1. Use the launcher’s verified local package from the acquisition step. Accept a supplied bundle for air-gapped transfers. No YAML, database password prompt or media input is required.
2. Preflight OS, architecture, permissions, execution policy, ports and free space including staging and recovery headroom. Use a private per-user state root under macOS Application Support or Linux XDG state storage outside the checkout, originals and `.hikes`. Reject unexpected ownership and symlink traversal.
3. Acquire an OS-backed exclusive lock with a deadline. Recheck mutable conditions. Persist installation ID, generation, bundle digest, data directory identity, endpoints, schema versions and phase in an atomically replaced journal. Flush updates before proceeding. Store secret references only. A second caller waits or returns a retryable busy result.
4. Stage immutable binaries under a new generation. Keep database files, logs and credentials in separate private directories. Allocate free loopback ports on first install and record successful binds. Never take over an occupied endpoint. On retry verify process owner, executable, start identity, cluster identifier and authenticated endpoint before reuse. A PID file alone grants no authority.
5. Initialize only an empty managed data directory. Probe actual resources after each interruption. Complete missing compatible steps. Hold unknown or conflicting data for diagnosis. Switch the active generation atomically after the application, RPC and worker checks pass. Never delete or downgrade a cluster to repair an install. Require a separately reviewed upgrade with compatibility and replay evidence for incompatible versions.

## R1.3 · Storage

![Separate migration and runtime ownership for three PostgreSQL databases](../V2_r1_stores.png)

[Editable draw.io source](../v2/r1_stores.drawio) · [Full-size PNG](../V2_r1_stores.png)

**Accepted design.** Use one private cluster per installation with three databases. This keeps local provisioning and upgrades simple. A cluster outage affects all three, so set connection limits per role and reserve capacity for recovery. Revisit separate instances if measured contention justifies the extra operations.

1. Under the lifecycle lock, `ensure_cluster` verifies the managed root and cluster identity. Initialize only a new, empty, owned directory. Bind privately, generate credentials and verify authenticated access. A local PostgreSQL instance installed by the user remains untouched.
2. Create `memorycurator`, `temporal` and `temporal_visibility` with distinct owners and restricted login roles. Remove default cross-database access. Use short-lived administrative access for setup. The launcher and agent never retain migration credentials in workflow inputs.
3. In `memorycurator`, install pgvector through the privileged setup path. Run the pinned Alembic revision with the application migrator. Use SQLAlchemy for application queries. Verify a known nearest vector and a full-text match on synthetic rows. Use a separate transaction to exercise a rollback. R2 and R4A own real tenancy and governed memory.
4. Initialize both Temporal stores using matching server schema assets and tools before starting Temporal. Check each version independently. A second setup is a no-op at the expected revision. An incompatible or partially applied revision blocks activation and reports the affected store. Never run automatic destructive downgrade or silently create a replacement.
5. `check_schema` returns the three revisions, extension availability and permission test results. Test that runtime roles cannot perform DDL, read another store or assume migration roles. Keep only opaque identifiers in evidence.

### Accepted PostgreSQL decisions

[C07 scope, contracts and evidence](C07_POSTGRES.md) · R1-D01 and D02 · Linux unverified

| ID        | Decision                                                                                                   |
| --------- | ---------------------------------------------------------------------------------------------------------- |
| R1-C07-01 | Manage one private cluster per installation.                                                               |
| R1-C07-02 | Separate application, persistence and visibility databases.                                                |
| R1-C07-03 | Use the verified native PostgreSQL runtime only.                                                           |
| R1-C07-04 | Derive routine settings without administrator access or user configuration.                                |
| R1-C07-05 | Separate replaceable binaries from durable data.                                                           |
| R1-C07-06 | Initialize only a confirmed fresh and empty private directory.                                             |
| R1-C07-07 | Separate bootstrap, non-login owner, migration and runtime roles.                                          |
| R1-C07-08 | Enforce least privilege and test denied operations across stores.                                          |
| R1-C07-09 | Generate credentials through a broker. Qualify Keychain access under the signed macOS identity.            |
| R1-C07-10 | Use automatic loopback endpoints with strict authentication. Evaluate authenticated TLS before production. |
| R1-C07-11 | Check installation, cluster, directory, executable and process identity before reuse or stop.              |
| R1-C07-12 | Provision approved extensions through privileged setup only.                                               |
| R1-C07-13 | Keep durability enabled and initialize with data checksums.                                                |
| R1-C07-14 | Support on-demand start, verified restart and controlled stop. C12 coordinates the stack.                  |
| R1-C07-15 | Bound retries and preserve unknown state. Never reset or downgrade data automatically.                     |
| R1-C07-16 | Derive initial settings and measure shared capacity at C11.                                                |
| R1-C07-17 | Install fresh on replacement machines. Exclude disaster recovery.                                          |
| R1-C07-18 | Exercise P01–P30 with isolated real databases and regressions.                                             |

![Private PostgreSQL startup, verification and safe holds](../V2_r1_postgres.png)

[Editable lifecycle diagram](../v2/r1_postgres.drawio) · [Full size](../V2_r1_postgres.png)

### Accepted application persistence decisions

[C08 implementation and evidence](C08_PERSISTENCE.md) · R1-D03, D04 and D06 · Linux unverified

| ID        | Decision                                                                                         |
| --------- | ------------------------------------------------------------------------------------------------ |
| R1-C08-01 | Use SQLAlchemy 2.x and Psycopg 3 for application persistence.                                    |
| R1-C08-02 | Start with Core and consider ORM mappings selectively as domain models mature.                   |
| R1-C08-03 | Run synchronous SQL in bounded workers outside workflow code.                                    |
| R1-C08-04 | Separate administrative, migration and application runtime connections.                          |
| R1-C08-05 | Release installation ownership before routine transactions.                                      |
| R1-C08-06 | Use Alembic only for the application database.                                                   |
| R1-C08-07 | Bind approved revisions and migration asset hashes to the verified release.                      |
| R1-C08-08 | Serialize migrations. Refuse unknown histories and automatic destructive changes.                |
| R1-C08-09 | Use a dedicated qualification schema with explicit runtime privileges.                           |
| R1-C08-10 | Application services own commit and rollback.                                                    |
| R1-C08-11 | Keep media processing, file hashing and external calls outside short transactions.               |
| R1-C08-12 | Use a stable application operation ID across attempts and workflow runs.                         |
| R1-C08-13 | Resolve concurrent writes through uniqueness and canonical digest comparison.                    |
| R1-C08-14 | Keep operation identity distinct from evidence cache keys and new creative revisions.            |
| R1-C08-15 | Bound connection pools, pre-ping and roll back on return.                                        |
| R1-C08-16 | Retire engines on endpoint, trust, process or credential change.                                 |
| R1-C08-17 | Use Read Committed and bounded whole-transaction retries.                                        |
| R1-C08-18 | Store only opaque external references, lineage and digests for media.                            |
| R1-C08-19 | Initialize the approved schema without user credentials, environment variables or configuration. |
| R1-C08-20 | Exercise S01–S35 on isolated PostgreSQL with faults, concurrency and regression checks.          |

![Application-only migrations and runtime connections](../V2_r1_persistence.png)

[Editable persistence diagram](../v2/r1_persistence.drawio) · [Full size](../V2_r1_persistence.png)

![Transaction and replay outcomes](../V2_r1_idempotency.png)

[Editable retry diagram](../v2/r1_idempotency.drawio) · [Full size](../V2_r1_idempotency.png)

### Ownership and credentials

| Resource                                      | Sole owner of changes                                                                                            | Required invariant                                                                                                                                                                                          |
| --------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Installation journal and process handles      | Local lifecycle coordinator                                                                                      | Operational metadata only. Reconstruct liveness by probing. No production history here.                                                                                                                     |
| Application database                          | Bootstrap role installs pgvector. Application migrator uses Alembic. SQLAlchemy runtime role has restricted DML. | A minimal probe table keyed by operation ID with a separate schema revision is enough for R1. Test vector and text queries on synthetic data. No personal memory import.                                    |
| Temporal persistence and visibility databases | Separate service roles with matching Temporal schema tools under migration credentials                           | Never point Alembic at either database. The application reads workflow history and visibility through authenticated RPC only.                                                                               |
| Namespace, task queue and workflow history    | Temporal Service and SDK                                                                                         | Private namespace and dedicated probe queue. No media, transcript or secret payloads. Workflow code schedules activities. SQL I/O stays in activities.                                                      |
| Credentials and telemetry                     | Per-user secret storage and local diagnostics                                                                    | Generate separate credentials. Restrict files to the owner. Use authenticated private database connections and mutually authenticated loopback RPC. Deny anonymous access. No external exporter by default. |

## R1.4 · Orchestration

![A retry recovers the committed SQL result and the same workflow resumes after reboot](../V2_r1_resume.png)

[Editable draw.io source](../v2/r1_resume.drawio) · [Full-size PNG](../V2_r1_resume.png)

**Accepted design.** Start one persistent self-hosted Temporal Service after the R1.3 checks. Authenticate the SDK client, verify the expected namespace and poll a dedicated probe queue from a native worker. Refuse a foreign namespace or incompatible endpoint. No development server, production queue or provider credential is required.

| Question                               | Authority                                                                                        | Recovery rule                                                                                                                                                       |
| -------------------------------------- | ------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Was the logical operation committed?   | Application SQL row keyed by `operation_id` with input digest, result digest and schema revision | Insert once inside a transaction. On conflict compare the digest and return the stored result or hold. Never overwrite a conflicting row.                           |
| Which workflow steps finished?         | Temporal history accessed through the SDK                                                        | Start with a stable workflow ID derived from the request. On a lost start response, attach to the existing execution. Reject duplicate starts for the same request. |
| Can I find the run in a status search? | Temporal visibility through RPC                                                                  | Poll within a deadline. Report lag separately. An empty search never justifies repeating the operation.                                                             |

**Two separate probes.** The short readiness workflow schedules a bounded activity and returns without waiting for user input. The recovery fixture deliberately waits for a signal after a committed activity. It exercises a crash window that a basic health check cannot detect. Both use synthetic inputs and distinct IDs. Workflow code contains deterministic decisions. Activities own SQL and other I/O.

**Retry policy.** Retry transient connection failures and worker loss under explicit per-attempt and overall deadlines. A digest conflict, denied permission or incompatible schema is terminal for the attempt chain. On exhausted retries return the workflow identity and reason. Do not start another production or reset the database. A worker may run the same activity twice. The application guarantees one committed result for its key. External effects require separate R2 and R3 safeguards.

**Scope.** Create the application operation ID once before dispatch and keep it stable through worker replacement and replay. A deliberate new request gets a new key. R1 proves this with a synthetic row. Production effects, external reconciliation and memory import remain later work.

### Capacity and version compatibility

![Verify database and workflow compatibility, then reserve capacity across the three runtime components](../V2_r1_limits.png)

[Editable draw.io source](../v2/r1_limits.drawio) · [Full-size PNG](../V2_r1_limits.png)

**R1-D09.** Propose a versioned resource profile in the target lock. Derive limits automatically from measured host capacity. Reserve OS, maintenance and recovery headroom first. Bound aggregate SQL connection pools including Temporal clients, PostgreSQL memory, Temporal concurrency and memory, worker CPU slots, resident memory and scratch bytes. Count each allocation once. Under the admission lock subtract existing reservations and check each requested dimension before dispatch. Reduce optional parallelism first. If a single task cannot fit, defer it with a reason and preserve running work. If the core services cannot fit, block startup. Release reservations after confirmed completion or reconciled worker loss. Record enforced limits and observed peaks separately. Set numerical defaults only after testing both host targets.

**R1-D10.** The signed release manifest declares supported PostgreSQL and extension versions, application revision range, both Temporal schema ranges, server and SDK versions, worker build ID, workflow versions and payload readers. Validate the live inventory before mutation. Rehearse migrations on a disposable synthetic database and replay retained synthetic histories with the candidate worker, including workflows waiting for a signal. Verify completed activities are not repeated. Reject unknown versions, unreadable payloads or nondeterministic replay. Keep the compatible worker available for existing histories. A failed check leaves the active generation intact. A binary rollback requires explicit compatibility with current data. Never downgrade SQL automatically.

## R1.5 · Lifecycle management

**Accepted operating model.** One per-user coordinator owns the managed processes. The CLI and skill request operations and can disconnect. A lifecycle lock serializes changes. Long-running activities never hold that lock. The coordinator records an intake barrier before releasing the lock to drain. Concurrent starts must respect it. Reacquire the lock and verify the same generation before stopping dependencies.

![Separate paths for observation, bounded repair and controlled stop](../V2_r1_health.png)

[Editable draw.io source](../v2/r1_health.drawio) · [Full-size PNG](../V2_r1_health.png)

| Accepted decision    | Default behavior                                                                                                                                                                              | Check         |
| -------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------- |
| R1-L01 · Startup     | Start on demand. Reuse a healthy stack. Keep work running after the CLI exits. No automatic login service in R1.                                                                              | L02, L06      |
| R1-L02 · Readiness   | Evaluate process liveness, core readiness, requested capability and current capacity independently. Report unavailable optional features independently.                                       | L05, L18      |
| R1-L03 · Contention  | Serialize startup and repair. On insufficient worker capacity return a retryable busy result without launching duplicate work.                                                                | L02, L15      |
| R1-L04 · Repair      | One safe repair and recheck under a deadline. Persist a cooldown across clients and restarts after a failed repair.                                                                           | L12           |
| R1-L05 · Observation | Keep status and doctor read-only, versioned and safe to share. Treat expired probe evidence as unknown.                                                                                       | L08, L09, L18 |
| R1-L06 · Stop        | Require an explicit stop during R1. Close intake, confirm safe completion or checkpoints, drain and stop in reverse order. On timeout keep dependencies running and allow a later stop retry. | L06, L19      |
| R1-L07 · Resume      | After sleep or reboot, recheck identities, credentials, versions, capacity, worker polling and unfinished operations before admitting work.                                                   | L04, L19      |
| R1-L08 · Profiles    | Select Balanced automatically. Background favors interactive use. Performance favors throughput within the same safety limits.                                                                | L15, L20      |
| R1-L09 · Intent      | Keep service start, stop and restart separate from production pause, resume, cancellation and data deletion.                                                                                  | L06, L21      |
| R1-L10 · Telemetry   | Classify failures consistently across local traces, logs and machine-readable responses. Keep diagnostics separate from memory and audit.                                                     | L08, L22      |

![Lifecycle commands, resource admission and production intent have separate owners](../V2_r1_operations.png)

[Editable draw.io source](../v2/r1_operations.drawio) · [Full-size PNG](../V2_r1_operations.png)

**Resource profiles.** Use Balanced when no preference is supplied. Derive the effective profile from measured capacity and report it with the admission decision. Background can reduce parallelism. Performance may use more eligible slots but cannot consume the host or recovery reserve. R1 tests admission with synthetic requests. R4B qualifies adaptive scheduling on actual hardware.

**Intent boundary.** An explicit service stop preserves workflow IDs, checkpoints and the user's production intent. A restart rechecks the same generation and pending work. A cancelled production leaves sibling runs and services intact. Reset and deletion require their own governed requests. R1 tests routing with a synthetic owner and never exposes an unimplemented production action as successful.

**State contract.** Report `absent`, `stopped`, `starting`, `ready`, `degraded`, `draining`, `blocked` or `unknown`. Include component health and freshness separately. A successful status query can report a stopped service. A degraded stack accepts only requests with an eligible execution path. A busy worker pool can coexist with a healthy stack. On wake, invalidate cached readiness. After reboot, resume on the next authorized start without requiring a login agent. An unresolved stop or uncertain ownership keeps intake closed until reconciled.

**Deferred automation.** Explicit stop avoids losing work and repeated cold starts but retains some idle memory. Measure idle use before adding automatic shutdown. An idle timer would need to account for waiting workflows, active clients, maintenance and queued work. Automatic login startup and idle shutdown are deferred. No automatic force-stop or destructive repair is permitted.

![Mandatory checks, optional capability degradation and reverse shutdown](../V2_r1_start.png)

[Editable draw.io source](../v2/r1_start.drawio) · [Full-size PNG](../V2_r1_start.png)

Propose a single `memory-curator local` command family in `build_parser()` and `main()`. Dispatch before trip discovery or configuration loading. Both console and module entry points share the handler. The skill invokes these same operations for an explicit lifecycle request. No additional interaction surface is required.

| Operation             | Contract                                                                                                                                                                                                                            |
| --------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `setup`               | Select, verify and install the approved bundle, start the managed stack and return readiness. Repetition preserves data, identities and a healthy running stack.                                                                    |
| `start`               | Reuse or start the verified installation under lock. After reboot, revalidate credentials, versions, space and old process identities. An initial start invokes the same acquisition and setup policy.                              |
| `status` and `doctor` | Read-only liveness, readiness and capability probes. Report absent or stopped services without starting them. Doctor adds dependency and remediation details. Help remains service-free.                                            |
| `stop`                | Close probe admission, drain within a deadline, stop managed workers, Temporal, then PostgreSQL. Repeated stop succeeds. On timeout report a hold and preserve dependent stores. Closing the client leaves a healthy stack running. |

Proposed `--json` result fields are `schema_version`, `operation_id`, `state`, `ready`, `observed_at`, `fresh_until`, `admission`, `effective_profile`, `failure_class`, `components[]`, `capabilities[]`, `reason_code`, `retryable`, `next_action` and `elapsed_ms`. Exit 0 means the requested operation succeeded, including a successful stop or a ready CPU fallback. Preserve usage exit 2. Nonzero operational failures distinguish busy, blocked and failed checks. Read-only status reports the observed state even when readiness is false. Bound all waits and retries. Publish tested deadlines in the target lock before qualification.

**Readiness sequence.** Check authenticated SQL, schema levels, extension and writable space. Verify Temporal RPC, namespace and visibility. Start a native probe worker and demonstrate task completion. Use a separate liveness signal for each process. Report worker poll age, queue delay, storage pressure, codecs and optional capabilities. Missing GPU or model can yield degraded readiness. A missing mandatory service, mismatched identity or stale worker cannot. Status reads the most recent probe result with a freshness limit and never creates a workflow.

**Bounded repair.** Under lock, recheck ownership and diagnose the failed component. Allow one restart of a stopped managed service or one replacement of a missing immutable component from verified bytes per readiness request. Retest once within the total deadline. Persist the failed attempt and retry deadline by installation, component and failure class. A new client cannot reset that deadline. Expiry permits a fresh check before any further repair. Hold on unknown ownership, schema mismatch, credential failure, insufficient space or suspected data corruption. Never reset persistent state, terminate foreign processes, escalate privileges or change provider policy as a repair.

**Persistence test.** Submit a unique synthetic workflow that records one operation through an idempotent SQL activity, then waits for a signal. Capture workflow ID, run ID and SQL digest. Interrupt after SQL commit but before acknowledgement. Retry using the same key and compare the digest on conflict. Restart the stack, find the same workflow, signal it and verify one row, one terminal result and matching visibility within a bounded interval. A mismatch blocks the run. This tests failure handling without moving business state into Temporal.

**Observability.** Emit local OpenTelemetry-compatible durations, retry counts, readiness transitions and bounded reason codes. Keep correlation IDs in logs and traces. Restrict access and rotate by size. Inject path, token and transcript canaries and check logs, JSON and histories. No remote telemetry, provider calls or publication. Only the authorized acquisition paths can fetch packages or models. A telemetry outage cannot turn a blocked probe green.

**Failure classification.** Map each reason to a stable class, retry permission and safe next action. Examples include `capacity` (defer), `transient` (bounded retry), `optional_capability` (eligible fallback), `incompatible` (hold for reviewed upgrade), `authorization` (hold for permission) and `integrity` (isolate and investigate). Unknown failures block the affected action. Log the component, class, duration and outcome locally. Never use diagnostics as a substitute for the governance audit record.

## R1.6 · Local upgrade safety and fresh starts

**Scope decision.** On a replacement machine, install MemoryCurator normally and point the skill or CLI at the available media folder. Run discovery and analysis again. A fresh installation has no access to preferences, approvals, edits or unfinished workflows stored only on the old machine. Previous exports remain usable if the user still has the files. New edits may differ. MemoryCurator does not manage disaster recovery, media backups or transfer of device state.

![Choose between a fresh run, a restart with intact state and a local software rollback](../V2_r1_fresh.png)

[Editable draw.io source](../v2/r1_fresh.drawio) · [Full-size PNG](../V2_r1_fresh.png)

- **New installation.** Follow R1-Z01 through R1-Z06. No prior database, recovery key, backup destination or account is required. Preserve originals and existing editions. Do not inherit publication grants or replay old external actions. R1 tests bootstrap and synthetic input isolation. Production curation stays on the existing path until its V2 cutover.
- **Interrupted run on the same machine.** Keep the accepted R1-D05 through R1-D08 behavior. With intact state, resume verified work after a crash or reboot. Unexpected missing or conflicting state in a known installation blocks that operation. Never silently reset it as a fresh install.
- **Failed local upgrade.** Use R1-D10 compatibility checks before activation. Preserve the previous verified software generation. Reuse it only when it can read current schemas and workflow histories. Otherwise hold for diagnosis. Never rewind committed edits, downgrade a database automatically or overwrite media.

## R1.7 · Qualification and governance

![Engineering evidence flows to a separate maintainer decision](../V2_r1_qualification.png)

[Editable draw.io source](../v2/r1_qualification.drawio) · [Full-size PNG](../V2_r1_qualification.png) · [Detailed qualification procedure](../release/R1_QUALIFICATION.md)

The first column identifies accepted requirements. The last column identifies proposed commits and verification evidence. A passing design review alone grants no engineering pass.

| ID     | Accepted requirement                                                                      | Implementation and proof                                                        |
| ------ | ----------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------- |
| R1-Q01 | Preserve R0 compatibility, regression checks and mandatory aggregate status.              | C01, C14, C19 · L09 and unchanged baseline selections                           |
| R1-Q02 | Layer static, unit, contract, integration, end-to-end, resilience and operational checks. | C01, C17–C19 · registry maps each layer to a running suite                      |
| R1-Q03 | Exercise actual PostgreSQL, pgvector and persistent Temporal.                             | C02, C07–C10 · L03, L04, L14, L18                                               |
| R1-Q04 | Prove clean installation without user configuration on each supported target.             | C03–C05, C16–C17 · L01, L07, L10, L11                                           |
| R1-Q05 | Inject faults in disposable environments with synthetic data.                             | C10, C12, C17 · L02, L04, L12, L14, L19                                         |
| R1-Q06 | Require concurrency, resource exhaustion and stability checks.                            | C11–C12, C17 · L02, L15, L19, L20, L21 and sustained work                       |
| R1-Q07 | Measure platform-specific baselines and review limits before enforcement.                 | C17–C18 · L15, L20 and measurement report                                       |
| R1-Q08 | Use tiered CI with configurable execution budgets.                                        | C19 · change, scheduled and candidate jobs plus budget exhaustion test          |
| R1-Q09 | Run qualification independently on controlled physical and disposable hosts.              | C17 · L01, L04, L10, L19 and actual boot evidence                               |
| R1-Q10 | Allow agent-assisted diagnosis and enforce gates deterministically.                       | C18 · reject false success claims and retain failure history                    |
| R1-Q11 | Version machine-readable evidence and derive readable summaries.                          | C01, C18 · validate schema and recompute totals                                 |
| R1-Q12 | Hold acceptance on missing mandatory evidence.                                            | C18–C19 · inject missing targets, skipped jobs and stale digests                |
| R1-Q13 | Separate engineering checks, maintainer acceptance and software release.                  | C19 · record independent dispositions against the exact SHA                     |
| R1-Q14 | Trace each decision to implementation files, tests and results.                           | C01, C18–C19 · cross-check this register, the commit plan and the case registry |

The 22 functional cases and qualification controls are complementary. Governance checks such as rejecting stale evidence are mandatory even though they do not add a media scenario. [Performance figures](../release/R1_QUALIFICATION.md#measurement-and-budget-policy) remain provisional.

## Acceptance matrix

Proposed service tests live under `tests/integration/` with fault and resource workloads in `tests/resilience/` and `tests/performance/`. Run them through a dedicated runner with real services in disposable environments. Preserve the fast R0 suite on installations without local extras. A missing mandatory host or skipped integration case leaves R1 unverified.

| ID and suite                        | Exercise                                                                                                                                  | Required evidence                                                                                                                             |
| ----------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| L01 · `test_local_bundle.py`        | Fresh offline host per target, deny outbound traffic at host level, install twice, corrupt one file and use wrong target                  | Zero external connections or manual DB steps. Same cluster and namespace on repeat. Invalid inputs never execute.                             |
| L02 · `test_local_lifecycle.py`     | Race two clients, interrupt each setup boundary, seed a foreign listener and stale PID                                                    | One owned stack, no leaked worker, no foreign process changed, retry converges or returns a specific hold.                                    |
| L03 · `test_local_storage.py`       | Check pgvector, text search, migration replay, denied role access and incompatible schemas                                                | Expected synthetic matches, one migration per version, zero unauthorized writes and no destructive fallback.                                  |
| L04 · `test_local_lifecycle.py`     | Crash worker, restart SQL and Temporal, reboot a real disposable host, then resume the waiting probe                                      | Same run and row digest, one completed operation, zero lost histories. A simulated restart alone cannot pass reboot.                          |
| L05 · `test_local_health.py`        | Remove optional models and GPU, stall worker, exhaust space, deny namespace access and expire a certificate                               | CPU probe passes when eligible. Each mandatory failure returns a distinct blocked result within deadline.                                     |
| L06 · `test_local_lifecycle.py`     | Stop twice, drain timeout, CLI exit and subsequent restart                                                                                | Retained volumes and state, reverse stop order, zero unrelated processes signalled.                                                           |
| L07 · `test_local_lifecycle.py`     | Start with a clean user profile and synthetic media, then compare with a known installation missing its database.                         | Fresh setup requires no previous state. Unexpected loss in a known installation blocks automatic reset.                                       |
| L08 · `test_observability.py`       | Inject canaries and disconnect local telemetry                                                                                            | No sensitive values or unapproved export. Diagnostics identify the failing component.                                                         |
| L09 · R0 and CLI contracts          | Run the complete R0 matrix and both entry points with services absent, healthy and unavailable                                            | Existing commands and skill retain behavior. No lifecycle side effects from help, status or existing media workflows.                         |
| L10 · `test_bootstrap.py`           | Start on both clean targets as an ordinary user without Python, Docker, PostgreSQL, Temporal or models. Exercise an unsupported host too. | Correct locked release, zero manual configuration, no privilege escalation or system modifications. Unsupported host stops before activation. |
| L11 · `test_acquisition.py`         | Exercise approved download via a controlled distribution fixture, denied origin, unsafe redirect, interruption, tamper and cached reuse.  | Only approved requests, no personal data sent, zero network traffic offline and no activation of incomplete or invalid bytes.                 |
| L12 · `test_local_repair.py`        | Stop a managed service, remove a runtime file, repeat failure and inject unknown data identity.                                           | Bounded repair and retest, cooldown on repeat, zero cluster resets and unchanged data identity.                                               |
| L13 · `test_model_provisioning.py`  | Exercise unused, allowed, cached, denied, oversized and offline model fixtures.                                                           | No eager model fetch, one verified installation when allowed, clear fallback or hold, zero implicit cloud calls.                              |
| L14 · `test_probe_recovery.py`      | Lose start reply, crash after SQL commit, retry with matching and conflicting inputs, delay visibility.                                   | Attach without duplicate start, one SQL result, conflict held, no resubmission due to search lag.                                             |
| L15 · `test_local_resources.py`     | Race reservations, constrain RAM, SQL connections, CPU and scratch space, then lose a worker.                                             | No overcommit of declared budgets. Preserve recovery headroom, reduce concurrency or defer, and reclaim each confirmed reservation once.      |
| L16 · `test_local_compatibility.py` | Rehearse a supported upgrade and inject schema skew, incompatible payloads and divergent workflow replay.                                 | Old histories resume with one committed result. Unsafe builds never activate. Existing data and the compatible generation survive.            |
| L17 · `test_local_storage.py`       | Register synthetic original and rendered files. Inspect application rows, workflow payloads and artifact manifest.                        | References and digests match. No media bytes in SQL, history or manifest. Originals stay unchanged.                                           |
| L18 · `test_local_health.py`        | Leave the recovery fixture waiting. Start the short probe independently. Expire its evidence and query status repeatedly.                 | Startup completes without signalling the waiting fixture. Stale readiness becomes unknown. Observation launches zero workflows.               |
| L19 · `test_local_lifecycle.py`     | Race stop with start, exhaust drain deadline, sleep and resume, then retry stop.                                                          | No admission during drain, no stale process control or dependency loss. Recheck health before reopening intake.                               |
| L20 · `test_local_resources.py`     | Omit a profile, then request Background and Performance under load.                                                                       | Balanced is automatic. Each profile respects recovery reserves and reports effective limits.                                                  |
| L21 · `test_local_lifecycle.py`     | Stop and restart services with a pending probe, then cancel one synthetic run among siblings.                                             | Stop never cancels the probe. Cancellation leaves siblings, store and services intact.                                                        |
| L22 · `test_observability.py`       | Inject each failure class, restart during cooldown and disconnect the local sink.                                                         | Consistent redacted reasons and retry semantics, persistent cooldown, no hidden success or unauthorized export.                               |

## Exit decision

For each target record the candidate SHA, bundle digest, OS and CPU, dependency lock, isolation method, L01–L22 results, actual reboot evidence, cold and repeated setup duration, time to readiness, drain time, peak disk and memory, and outstanding defects. Keep reports free of personal paths and credentials. Compare measurements before setting performance objectives.

Require the R0 gate, real-service integration results, clean-host offline setup and local rollback evidence, and explicit maintainer review of the exact revision. Where hosted runners cannot reboot or enforce isolation, attach a controlled lab run for the same signed bundle. A missing result blocks acceptance. R2 owns tenant policy, application state and effect fencing. R3 owns production orchestration and P0 recovery checks. R4B owns model routing and hardware qualification. R6 retains the release decision.
