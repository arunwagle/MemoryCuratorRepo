# R0 · Compatibility and regression

[Design index](README.md) · [R0 work packages and case definitions](../plans/R0_COMPATIBILITY_PLAN.md#work-packages)

## Existing dispatch at acebf7f

![Current production path](../V2_current.png)

[Editable draw.io source](current.drawio) · [Full-size PNG](../V2_current.png)

The diagram follows [CLI dispatch](../../memory_curator_engine/cli.py) and [automatic production](../../memory_curator_engine/automatic.py). Unconfigured `run-all` uses the working directory, plans by default and takes the direct path with `--execute`. Some [configured phases](../../memory_curator_engine/common/phase_runner.py) call the automatic engine for a narrower private workspace.

| Boundary | Current observation                                                                                                                    | Regression case |
| -------- | -------------------------------------------------------------------------------------------------------------------------------------- | --------------- |
| Entry    | Both command forms accept the same parser options. The skill keeps the same source, scope and working directory.                       | C01–C03         |
| Legacy   | Check configured dispatch, reports and reset preview in a temporary project.                                                           | C04–C05         |
| Planning | A fresh `--plan-only` does not supply the staged brief. Read the printed workspace path.                                               | C02, C06        |
| Review   | Change an editable title and verify its persistence. A private review should create no numbered edition.                               | C06–C07         |
| Delivery | Compare bytes to [review fingerprints](../../memory_curator_engine/editorial.py). Change one bound input and expect rejection.         | C06, C08        |
| Offline  | Isolate caches, remove provider keys and block Python DNS and socket connections during analysis. Record degraded evidence explicitly. | C09             |

## Regression comparison

![Regression evidence flow](../V2_baseline.png)

[Editable draw.io source](baseline.drawio) · [Full-size PNG](../V2_baseline.png)

The [scenario tests](../../tests/contracts/test_experiences.py) run each fixture twice in separate roots. They detect changed ordering, omitted captures, scope drift and damaged copies. [Editorial tests](../../tests/test_editorial.py) check changes to originals. Normalize root paths while retaining relative relationships and capture order. Compare bytes within a run, then compare typed facts between environments.

The [two-day smoke scenario](../../scripts/smoke_trip.py) expects two intentional editions of seven files each. A retry after an interrupted commit is a separate V2 case. Record direct delivery as current behavior, then require private first cuts when the ADR-003 change is qualified. Never silently rewrite a baseline to absorb a safety change.

## Qualification and release review

![Installed package checks converge on the R0 gate before maintainer review](../V2_qualification.png)

[Editable draw.io source](qualification.drawio) · [Full-size PNG](../V2_qualification.png)

The [workflow](../../.github/workflows/ci.yml) runs the installed package outside the checkout. It reads tests and skill files from the checkout. Each job reports its environment, revision and case results. Linux release and macOS 3.12 also repeat the contracts and compare two decoded smoke runs. Check the [baseline report](../release/R0_BASELINE.md) for interpretation and sign-off.
