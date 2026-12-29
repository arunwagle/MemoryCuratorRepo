# Open-source release checklist

MemoryCurator uses the [MIT license](../../LICENSE). Review these items before each release.

## Privacy and licensing

- [ ] Inspect the staged diff for personal media, credentials, private paths and device metadata.
- [ ] Exclude `.hikes/`, `MemoryCurator Output/`, local configurations, reports and model caches.
- [ ] Check publication rights for sample media, documentation assets and bundled models.
- [ ] Verify the [security policy](../../SECURITY.md) and private reporting route.

## V2 release governance

- [ ] Require [signed qualification evidence](R1_QUALIFICATION.md) for the exact candidate and both targets before V2 promotion. Confirm the R0 gate and R1 candidate evidence job succeeded. Missing, cancelled and skipped results block promotion.
- [ ] Review privacy, quality, migration, rollback and resource measurements independently. Record the maintainer, disposition, candidate and report digest. Engineering success alone grants no publishing permission.

## Installation and testing

- [ ] Follow the [development setup](../../CONTRIBUTING.md#development-setup) in a clean environment.
- [ ] Verify the console command and run `python scripts/check_r0.py --smoke`.
- [ ] Require the **R0 release checks** job on the candidate SHA. Inspect all six base jobs and the release build. Missing, skipped or cancelled evidence blocks approval.
- [ ] Record the reviewer, SHA, fixture version, job links, expectation changes and disposition per the [baseline review](R0_BASELINE.md#maintainer-decision). Review expectation changes independently of generated results.
- [ ] Check public dependencies separately from the Databricks proxy configuration.
- [ ] Run `$memory-curator` on an isolated collection without YAML. Review plans, drafts, the archive and the numbered delivery.
- [ ] Confirm that a second delivery preserves earlier editions and originals.
- [ ] Exercise a missing-model fallback and check the reported limitations.

## Documentation and release

- [ ] Verify the [README](../../README.md), [skill](../../.agents/skills/memory-curator/SKILL.md) and [editable diagram](../MemoryCurator_Flow_Diagram.drawio) against the implemented workflow.
- [ ] Check the [prompt guide](../PROMPT_ONLY_WORKFLOW.md) and phase examples with generic paths.
- [ ] Review the [issue templates](../../.github/ISSUE_TEMPLATE) and [pull request template](../../.github/pull_request_template.md).
- [ ] Match the release version and maturity label to [project metadata](../../pyproject.toml). Explain optional model downloads and known limitations.

## Build and verify a release candidate

Start with a clean checkout and the [development environment](../../CONTRIBUTING.md#development-setup). Keep one build in `dist/` so the checks can identify the exact pair of artifacts.

```sh
python -m build
python -m twine check --strict dist/*
python scripts/check_release.py dist
```

The [CI workflow](../../.github/workflows/ci.yml) installs the base package on Linux and macOS. A separate job builds the source distribution and wheel, tests the installed wheel outside the checkout, and checks two offline deliveries. A green workflow is a prerequisite for release. Publishing is a separate maintainer decision.

The source archive includes the repository skill, guides and prompt library. The wheel provides the Python CLI, Swift helper, YuNet detector and notices. Use a checkout for Codex skill discovery and the prompt guide. Review the [third-party notices](../../NOTICE.md) before redistribution.
