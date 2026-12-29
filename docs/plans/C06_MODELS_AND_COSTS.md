# C06 · Model provisioning and cost previews

> Planning record. For what runs today, see the [private studio architecture](../v2/README.md).

[Accepted decisions](R1_LOCAL_FOUNDATIONS.md#accepted-model-and-spending-decisions) · [Implementation plan](R1_IMPLEMENTATION_PLAN.md)

C06 isolates optional model provisioning and estimates synthetic provider costs. A local capability request can return verified local bytes, a labeled preliminary alternative or a hold. It cannot call a provider. Cost estimates confer no authority. Linux remains unverified.

## What C06 does locally

![Local model selection and fallback](../V2_r1_models.png)

[Editable diagram](../v2/r1_models.drawio) · [Resolver](../../memory_curator_engine/operations/models.py) · [Signed fixture tests](../../tests/integration/test_model_provisioning.py)

The internal `ensure_capability` interface accepts a capability, a quality floor and a requirement level. The default is required. Core readiness and installation request no models. Neither the CLI nor the skill calls this development interface yet.

1. Trusted lifecycle code supplies the signed catalog, verifier, policy, private cache descriptor and optional preload directory or acquisition adapter. No media text, agent or package can supply the grants. C06 uses disposable signing keys, a synthetic MIT fixture and in-memory transfers. Production trust provisioning and real downloads are outside this test.
2. Bind capability, model, revision, platform, license, expiration, memory, quality, exact bytes and SHA-256 to the signature. Require independent approval of that exact descriptor. The download grant is narrower than use permission. Denying downloads still permits an otherwise approved cached model.
3. Filter by target, license, quality and memory. Prefer a verified cached candidate, then a supplied local kit. A supplied kit suppresses all downloads even when incomplete. In connected mode only approved descriptors can reach the distribution adapter. The adapter receives a digest and must bound transport time. A real implementation must enforce origin, redirect and transfer limits separately.
4. Within a source, prefer higher eligible quality, then lower memory and smaller size. Bind ties to a stable descriptor digest. If available storage excludes the largest candidate, try a smaller eligible one. This uses supplied capacity limits. C11 measures actual pressure, reserves headroom and controls concurrency.
5. Serialize writers with a five-second lock wait on an owner-only directory. Account for existing files and check free space before fetching. Stream into a private partial file, enforce exact length and digest, sync and publish without overwriting. Rehash on reuse. The result contains the signed descriptor for subsequent checks. C06 never executes downloaded bytes.
6. Return `ready`, `first_cut` or `hold`. An optional request must explicitly permit a first cut. Missing required capabilities hold the affected output. Tampering or unsafe storage causes a hold. Continue independent work where possible. No outcome automatically changes providers, permissions or spending.

## Preview before paid execution

![Forecast, authorization and future settlement](../V2_r1_cost.png)

[Editable diagram](../v2/r1_cost.drawio) · [Forecast arithmetic](../../memory_curator_engine/operations/costs.py) · [Synthetic scenarios](../../tests/integration/test_cost_previews.py)

The trusted planner supplies the expected stage set including mandatory evaluations, a scope digest covering input classification and policy, retry and revision limits, and bounded work units. Real media inventory and inference are absent from C06. An offer identifies a capability, model, quality score and every billable unit. The caller supplies an explicit provider and model allowlist. A versioned price card must be current at the trusted clock time. No credential lookup, price lookup or account balance is needed for a synthetic preview.

- Count each stage once. Reject missing or duplicate stages, unpriced units, ambiguous offers, stale prices, invalid ranges and absent maxima. Minimize bounded cost among eligible offers for the selected provider.
- Use integer billionths of a US dollar. For each unit, subtract only confirmed reusable work from low, high and maximum counts. The low estimate assumes one pass. The upper estimate and maximum include up to `(1 + retries) × (1 + revisions)` attempts. Sum before rounding up for display. These are planning bounds for declared linear rates. Real provider minimums, rounding and additional fees must be modeled before that route can be qualified.
- Bind the quote fingerprint to the production scope, work, rates, validity window and model permissions. Changing any of these invalidates previous review. Report every stage, total range, maximum and proposed ceiling separately. The proposed ceiling is optional and must be an exact whole-cent amount. C06 never issues a spending grant, even if the ceiling covers the maximum.

### Example from the test fixture

These are invented rates and workload counts for testing. They do not represent current OpenAI pricing or a forecast for a trip.

| Stage                                           | Estimated range | Bounded maximum |
| ----------------------------------------------- | --------------- | --------------- |
| Scene selection including retries and revisions | $0.01–$0.12     | $0.20           |
| Required evaluation                             | $0.01–$0.02     | $0.03           |
| **Total**                                       | **$0.02–$0.14** | **$0.23**       |

A proposed $0.15 ceiling covers the estimate but leaves $0.08 of the maximum uncovered. Show this before asking for approval. Reduce discretionary work and reprice, or request a higher ceiling. Preserve mandatory evaluation. No API balance, subscription or default monthly limit is inferred.

## Enforcement roadmap

| Phase | Responsibility                                                                                                                                                                                                                                    |
| ----- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| C11   | Dynamic local resource budgets. Preserve quality floors while reducing concurrency.                                                                                                                                                               |
| R2    | Protect provider credentials and scoped egress permissions. Bind explicit approval to quote, ceiling, scope and expiry. Reserve period, experience, product, agent and request budgets in a single transaction. Protect required QA capacity.     |
| R3    | Recheck prices, authority and remaining balance before each paid effect. Record idempotency keys, retain unresolved reservations after timeouts, reconcile billed usage and pause safely for new approval. Never automatically purchase credits.  |
| R4A   | Derive validated reuse from governed evidence fingerprints and invalidate only affected work.                                                                                                                                                     |
| R4B   | Qualify OpenAI first through an independent provider gateway with explicit hybrid authorization, minimal payloads, bounded requests and real usage reporting. Keep the default local.                                                             |
| R5    | Enforce independent delivery checks. Compare estimated and reconciled stage costs, range coverage, absolute error and systematic underestimation by model and workload. Exclude unresolved charges from calibration and disclose them separately. |

## Apple Silicon development evidence

From the repository root run `python -B -m unittest discover -s tests/integration -v`. The L13 fixture uses macOS OpenSSL for temporary test signatures. Ten tests passed under macOS network denial. Four concurrent requests acquired one model. Replays, offline preloads, bad signatures, links, altered bytes, insufficient capacity, denied licenses and missing QA were exercised. The C01 registry inventories the L13 method separately and remains unverified pending formal qualification.

The 14 qualification runner and journal checks, 71 R0 tests, 11 repeats and both decoded smoke runs passed. No paid API calls, real model downloads or changes to existing media dispatch occurred. Linux execution remains unverified.
