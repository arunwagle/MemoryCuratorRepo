# Contributing to MemoryCurator

Start with the [skill workflow](docs/trip-editions.md). The default experience takes a folder of media and requires no configuration. The [technical design](docs/v1/REFERENCE.md) also covers the optional YAML pipeline.

## Development setup

Use Python 3.10 or newer. From the repository root on macOS or Linux, run the following commands.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e '.[dev,discovery]'
memory-curator --help
python -m pip check
ruff check .
git ls-files -z '*.md' | xargs -0 python -m mdformat --check --number
python scripts/check_release.py
python scripts/check_r0.py --smoke
```

The [R0 runner](docs/release/R0_BASELINE.md) runs the full suite. With `--smoke` it also repeats the contract tests and compares two disposable two-day productions. Use `python -m unittest discover -s tests/contracts -t tests -v` for a focused pass. See the [release checklist](docs/release/OPEN_SOURCE_CHECKLIST.md) for packaging. For a Databricks proxy, see the [installation notes](docs/v1/REFERENCE.md#installation).

## Contribution guidelines

- Preserve originals and prior deliveries. Test changes on an isolated collection.
- Support new trips without hardcoding a specific person, camera, filename or itinerary.
- Keep model use optional. Report fallbacks and skipped files.
- Preserve contracts between stages, including JSON plans and configured CSV manifests.
- Keep private media, transcripts, archives, configurations and caches out of Git. Only add cleared documentation assets under `docs/`.

## Good first issues

- Improve capture-time handling for mixed cameras.
- Add synthetic test cases for duplicates or missing metadata.
- Improve face and landmark framing in album layouts.
- Test phase handoffs and configuration validation.

## Before opening a pull request

- [ ] Add regression tests and run the suite.
- [ ] Update the [skill](.agents/skills/memory-curator/SKILL.md), guides and phase prompts affected by the change.
- [ ] Document any new configuration keys and defaults.
- [ ] Check the diff for sensitive data and generated files. See the [security policy](SECURITY.md).
