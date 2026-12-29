# R1 qualification procedure

[End-to-end development review](IMPLEMENTATION_REVIEW.md) · [Editable managed service diagram](../v2/r1_services_lab.drawio)

[Accepted controls](../plans/R1_LOCAL_FOUNDATIONS.md#r17--qualification-and-governance) · [Case definitions](../plans/R1_LOCAL_FOUNDATIONS.md#acceptance-matrix) · [Implementation plan](../plans/R1_IMPLEMENTATION_PLAN.md)

**Development checks implemented locally.** No R1 candidate has been qualified. The [registry](../../tests/qualification/cases.json) defines the two required targets and expected tests. Run `python -m unittest discover -s tests/qualification` for the isolated runner checks and `python scripts/check_r1.py --registry-only` for metadata validation. Without that option the [inventory](../../scripts/check_r1.py) returns a nonzero status and reports each case as unverified. Finding a method never proves it passed.

**Qualification requirements.** This is the specification for C01 and C17–C19. Existing [R0 evidence](R0_BASELINE.md) remains separate. A phase pass requires all 22 cases and the controls below, including the required target and subcase combinations.

![Evidence from R0, real services and clean hosts converges before maintainer review](../V2_r1_qualification.png)

[Editable draw.io source](../v2/r1_qualification.drawio) · [Full-size PNG](../V2_r1_qualification.png)

The [native Mac exercise](MAC_RELEASE.md) covers development versions of L01, L10 and L11. The [C06 L13 method](../../tests/integration/test_model_provisioning.py) now exercises signed synthetic model provisioning on Apple Silicon. [Cost previews](../../tests/integration/test_cost_previews.py) use simulated rates. The [C07 lab](../plans/C07_POSTGRES.md#apple-silicon-development-evidence) contributes the database portion of L03. The [C08 lab](../plans/C08_PERSISTENCE.md) adds application migrations and the SQL portions of L14 and L17. These development checks do not issue a release pass.

The [Linux development matrix](LINUX.md) checks the source checkout using synthetic media. Its L1–L9 work phases are distinct from the L01–L22 release cases. Passing Actions cannot grant release approval.

![Linux development checks](../V2_linux_checks.png)

[Edit the Linux checks in draw.io](../v2/linux_checks.drawio)

## Run sequence

1. **Freeze inputs.** Record candidate Git SHA, registry version and digest, fixture versions, dependency locks and the trusted build identity. Build one signed bundle per target. Use the same target-specific bytes for all candidate installation and lab runs. Tie the base installation and R0 wheel to their own artifact identities on the same SHA.
2. **Verify compatibility.** Preserve the Linux and macOS base matrix on Python 3.10–3.12, Linux release packaging, wheel execution outside checkout and repeated smoke checks on Linux release and macOS 3.12. Inspect the [existing runner](../../scripts/check_r0.py). The runner explicitly excludes the integration, resilience, performance and qualification directories. It continues to reject skips. Keep service suites outside default discovery via explicit collection boundaries. Assert the original test IDs remain selected. Never suppress failures to achieve separation.
3. **Exercise the actual stack.** Run the packaged launcher and real PostgreSQL, pgvector and persistent Temporal on both target architectures. Separate installed-package imports from checkout-only skill checks. Use synthetic images, videos, model fixtures, operation keys and worker histories. Disable publication and live inference. Simulated services count only for unit and contract tests.
4. **Collect host evidence.** Run the same case definitions through a disposable-host controller when hosted CI lacks the required capabilities. Confirm assigned test identity, isolation, allowed operations and a cleanup deadline first. Refuse to run power, disk, network or process fault tests against an ordinary developer machine. Use a bounded test volume and signal only owned processes.
5. **Validate and decide.** Match rows to the frozen expected set, verify provenance and retain all attempts. Render a readable summary and JSON from the same results. The engineering gate can only recommend acceptance. Record a separate maintainer disposition on the exact candidate. Production release remains at R6.

## Required experiments

Every L case runs on macOS arm64 and Linux x86-64 for the proposed native targets. L09 additionally requires the original R0 matrix. The grouping gives each case one primary evidence owner. Required subcases can run in different jobs with the same candidate identity.

| Evidence owner             | Cases                             | Required observation                                                                                                                                                                                                                                                                            |
| -------------------------- | --------------------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Clean installation lab     | L01, L07, L10, L11, L13           | Standard user, absent application dependencies, fresh install, repeat install and unsupported-host rejection. Separate the controlled authorized origin test from the host-enforced offline test. Allow loopback for local services. Record blocked attempts as well as successful connections. |
| Service integration        | L03, L14, L16, L17, L18           | Real role restrictions, search, retries, upgrade compatibility, reference-only media storage and independent probes. Match the SQL digest and run ID before and after a lost acknowledgement.                                                                                                   |
| Lifecycle and host faults  | L02, L04, L05, L06, L12, L19, L21 | Race clients, restart services, kill the owned worker, interrupt setup, drain, sleep and wake. For actual reboot, capture distinct boot identities, then explicitly start on the same installation and resume the waiting workflow. A process restart cannot substitute.                        |
| Privacy and diagnostics    | L08, L22                          | Seed unique synthetic canaries. Inspect telemetry, reports, logs and workflow history. Verify cooldown survives client replacement. A disconnected sink never disables safety checks.                                                                                                           |
| Compatibility              | L09                               | Test the console, module and skill contract in each required service state. Run the complete R0 matrix in the absent, healthy and unavailable states for qualification. Help and existing production paths cannot provision services.                                                           |
| Resource and stability lab | L15, L20                          | Exercise all profiles, conflicting reservations and constrained CPU, RAM, connections and scratch. Repeat start, probe, stop and worker loss under a predeclared workload. Report trends, stuck reservations, leaked processes and cleanup.                                                     |

For the no-Python test, the controller prepares the target externally. Do not preinstall the application or Python test runner on the target. Record OS build and CPU, verify clean prerequisites, launch the native executable and collect results externally. For sensitive host identifiers retain only run-scoped aliases or the verified change of boot identity. A new machine is a fresh install. No cross-device restoration is part of these experiments.

## Measurement and budget policy

| Measure          | Definition                                                                          | Initial hypothesis |
| ---------------- | ----------------------------------------------------------------------------------- | ------------------ |
| Warm readiness   | Request to valid report on a healthy running stack                                  | Under 2 seconds    |
| Cold start       | Installed, stopped stack to completed short probe                                   | Under 15 seconds   |
| Idle CPU         | Sum across owned core services as a fraction of total host capacity                 | Under 3%           |
| Idle core memory | Sum of resident memory of owned core services, with shared-page counting documented | Under 1 GB         |
| Graceful stop    | Stop request to verified exit with no active work                                   | Under 15 seconds   |

These numbers are provisional. Compare like hosts and record sample count, raw timings, median, maximum, OS, CPU, RAM, power mode, cache state and measurement tools. Separate installation and download time from startup. Capture first and repeated setup, disk footprint, peak scratch and memory, connection peaks, worker readiness, repair and drain duration. Record the duration and cycle count for sustained tests before running. Missing required measurements must be visible. Only reviewed, versioned limits become performance gates. Zero unauthorized egress, original changes, duplicate committed effects and duplicate owned stacks are mandatory immediately.

| Trigger              | Minimum work                                                                                                                                    | Budget behavior                                                                                                                  |
| -------------------- | ----------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| Each change          | Existing R0 checks, static checks, unit and contract suites, available real-service integration as it lands, targeted installer and fault cases | Bound job time and parallelism. Report incomplete checks.                                                                        |
| Configurable nightly | Extended integration, installation, faults, resource pressure, stability and upgrade tests                                                      | Set host minutes, maximum concurrency, wall time and artifact retention before enabling the schedule. Stop on budget exhaustion. |
| Candidate            | Full registry, both supported targets, actual reboot and every required lab subcase                                                             | Hold if evidence is absent. Never silently reduce the matrix or allocate paid capacity.                                          |

Pin the workload, deadlines and budget policy with the candidate. A scheduled run can supply evidence only when identity, inputs, environment and full required coverage match. A shorter development run is never sufficient.

## Evidence contract

Run `python scripts/check_r1.py --verify REPORT_DIRECTORY` to verify a signed lab report and its referenced evidence. The [controller](../../scripts/qualify_local.py) accepts only a pinned driver. Its allowlist is empty until independent lab provisioning. The verifier holds when the public key or any mandatory observation is unavailable. The CI candidate job uses the manually supplied evidence run ID. Skipped jobs never qualify a release.

| Record            | Required fields                                                                                                                                       |
| ----------------- | ----------------------------------------------------------------------------------------------------------------------------------------------------- |
| Expected manifest | Schema and registry versions, decision IDs, implementation paths, test IDs, cases, subcases, targets, fixtures, approved exclusions and policy digest |
| Run identity      | SHA, platform and architecture, bundle or R0 artifact digest, lock digest, tool versions, trusted job or lab provenance, isolation method, timestamps |
| Observation       | Case, subcase, target, attempt, outcome, expected and observed facts, measurements with units, failure code, sanitized evidence reference and digest  |
| Summary           | Derived counts by status and target, missing evidence, failures, deltas, open risks, engineering decision and links to source jobs                    |
| Human disposition | Reviewer, date, exact candidate and report digest, decision, rationale and unresolved limitations. Kept separate from automated results.              |

Compare the required set of case, subcase and target keys with validated observations. Reject unknown keys, duplicated attempt IDs, stale identities, untrusted provenance and malformed evidence. The gate recomputes totals from observations. Never trust a submitted pass count. Retain failed attempts and the reason for rerun. An unexplained failure stays open even if a later retry passes.

| Status           | Meaning                                                     | Acceptance                             |
| ---------------- | ----------------------------------------------------------- | -------------------------------------- |
| `PASS`           | All required observations match                             | Eligible                               |
| `FAIL`           | A checked invariant failed                                  | Hold                                   |
| `BLOCKED`        | A prerequisite, safety check or budget prevented execution  | Hold                                   |
| `UNVERIFIED`     | Missing, skipped, cancelled, expired or mismatched evidence | Hold                                   |
| `NOT APPLICABLE` | Predeclared and reviewed exclusion for an optional subcase  | Never removes a mandatory case or host |

**Negative controls.** Remove a target result, duplicate a row, replace a digest, skip a required job, supply stale evidence, corrupt totals and submit a false pass after a failed attempt. Each must prevent acceptance. Disconnect telemetry and verify the gate still enforces privacy and safety. Agents may reproduce and explain failures and make authorized fixes. They cannot edit the expected set to clear a failure or authorize their own baseline changes.

**Handoff.** Store sanitized evidence outside the source tree, linked to the exact revision. The [release checklist](OPEN_SOURCE_CHECKLIST.md) includes the candidate gate. Record engineering status, R1 acceptance and any later software release separately. No gate authorizes external publication.

## Private Apple Silicon host evidence

For a private Mac-only review, run `python scripts/check_r1.py --verify-private-mac REPORT_DIRECTORY`. The separately signed report must contain `"scope": "private-mac"`, exactly the macOS target and all its registered cases and subcases. The verifier requires a clean candidate checkout, the reviewed public key, the candidate SHA, unique evidence receipts and the same isolation, freshness, integrity and failure checks as the distribution report. Success reports `PRIVATE_MAC_HOST_PASS` with distribution disabled and Linux unverified. This scope cannot satisfy `--verify` or promote a release.

The approved external controller and trusted signing authority must remain independent of the implementation. Neither is provisioned in this checkout. Do not reboot or inject destructive host failures on the user's Mac. The [renderer soak](../../scripts/check_mac_recovery.py) exercises 24 real encoder interruptions over at least 120 seconds in disposable directories. It is development evidence only.
