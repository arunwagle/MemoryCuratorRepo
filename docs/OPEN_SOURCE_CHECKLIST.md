# Open-source release checklist

MemoryCurator uses the [MIT license](../LICENSE). Review these items before each release.

## Privacy and licensing

- [ ] Inspect the staged diff for personal media, credentials, private paths and device metadata.
- [ ] Exclude `.hikes/`, `MemoryCurator Output/`, local configurations, reports and model caches.
- [ ] Check publication rights for sample media, documentation assets and bundled models.
- [ ] Verify the [security policy](../SECURITY.md) and private reporting route.

## Installation and testing

- [ ] Follow the [development setup](../CONTRIBUTING.md#development-setup) in a clean environment.
- [ ] Verify the console command and run the test suite.
- [ ] Check public dependencies separately from the Databricks proxy configuration.
- [ ] Run `$memory-curator` on an isolated collection without YAML. Review plans, drafts, the archive and the numbered delivery.
- [ ] Confirm that a second delivery preserves earlier editions and originals.
- [ ] Exercise a missing-model fallback and check the reported limitations.

## Documentation and release

- [ ] Verify the [README](../README.md), [skill](../.agents/skills/memory-curator/SKILL.md) and [editable diagram](MemoryCurator_Flow_Diagram.drawio) against the implemented workflow.
- [ ] Check the [prompt guide](PROMPT_ONLY_WORKFLOW.md) and phase examples with generic paths.
- [ ] Review the [issue templates](../.github/ISSUE_TEMPLATE) and [pull request template](../.github/pull_request_template.md).
- [ ] Match the release version and maturity label to [project metadata](../pyproject.toml). Explain optional model downloads and known limitations.
