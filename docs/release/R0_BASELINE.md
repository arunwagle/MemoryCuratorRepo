# R0 compatibility evidence and review

**Status** — The maintainer accepted fixture v1 and the tested R0 baseline. [R1 design review](../plans/R1_LOCAL_FOUNDATIONS.md) is next. Runtime, CLI and skill behavior remain unchanged.

[Work order](../plans/R0_COMPATIBILITY_PLAN.md) · [Execution diagrams](../v2/01-baseline.md) · [Scenario contracts](../v2/06-experiences.md)

## Reference and isolation

- Source revision `acebf7f53f39118bf3ecf0cfb62ca30668602e9a` extracted via Git archive into a disposable directory. The documentation commit `53b810b` leaves production code, tests, skill and CI identical to that reference.
- macOS 27.3.1 on arm64, Python 3.12.16, FFmpeg 9.0. Existing local virtual environment with Pillow 13.0.0, NumPy 2.5.5, OpenCV headless 5.1.0.95, imageio-ffmpeg 0.8.2, ReportLab 5.2.0, PyAV 18.0.0 and PyYAML 6.0.5.
- The clean reference used the archived package on the Python import path, an isolated model cache and Hugging Face offline mode. No personal media or production workspace was used. This does not establish network isolation or a clean wheel installation.

## Compatibility inventory

The [CLI vocabulary test](../../tests/contracts/test_cli.py) lists the reference options for all 16 commands. The shared parser accepts a global `--config` and supports console and module execution. The [skill](../../.agents/skills/memory-curator/SKILL.md) keeps working directory, input path and product scope consistent through plan, review and deliver.

| Contract | Source or entry point                                                                                                                      | Reference behavior and evidence                                                                                                                                                                                                                                                                                                                                                                                    |
| -------- | ------------------------------------------------------------------------------------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| C01      | Console and module                                                                                                                         | Both display help with no arguments or with `--help`. Bad stage, conflicting flags, missing input and unconfigured phase filters returned exit 2. Neither invocation created a file in the disposable working directory.                                                                                                                                                                                           |
| C02      | [CLI dispatch](../../memory_curator_engine/cli.py)                                                                                         | Five scopes and three explicit stages. Unconfigured `run-all` plans in the current directory unless executed. Direct creation can deliver. The [existing album rerun test](../../tests/test_automatic.py) protects this baseline until the reviewed ADR-003 transition.                                                                                                                                            |
| C03      | Repository skill and [metadata](../../.agents/skills/memory-curator/agents/openai.yaml)                                                    | Source inspection confirms a folder-only workflow, private revisions, output inspection and original protection. The [skill tests](../../tests/contracts/test_skill.py) exercise the staged edit and out-of-order review. See the manual exercise below.                                                                                                                                                           |
| C04–C05  | [Phase definitions](../../memory_curator_engine/common/phases.py) and [generic runner](../../memory_curator_engine/common/phase_runner.py) | Eleven configured phases including inventory. Intelligence and capsule phases use private automatic workspaces. The other commands are create, discover-stories, prompt-guide, reset and run-all. The [configured fixture](../../tests/contracts/test_legacy.py) runs the eleven phases in order, with separate checks for overrides, skips and reset. It uses the legacy rafting set name for timeline and reels. |
| C06      | [Editorial stages](../../tests/test_editorial.py)                                                                                          | Planning creates a brief and editable plans. Review records hashes. Stale sources, plans or renders block delivery. The smoke test verifies two intentional deliveries.                                                                                                                                                                                                                                            |
| C07–C08  | [Synthetic collections](../../tests/contracts/test_experiences.py) and [existing safeguards](../../tests/test_safeguards.py)               | Test mixed input order, cross-midnight dates, copies, private stage boundaries, scoped PDF delivery and original integrity.                                                                                                                                                                                                                                                                                        |
| C09      | [Smoke test](../../scripts/smoke_trip.py)                                                                                                  | Two dates, an exact copy, one recording with audio and one silent. The [offline test](../../tests/contracts/test_offline.py) blocks Python connections and DNS during unavailable-model and stubbed planning.                                                                                                                                                                                                      |

## Results

| Check                              | Observed on this host                                                                                                                                                     |
| ---------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Reference dependency check         | No broken requirements                                                                                                                                                    |
| Reference tests                    | 60 passed                                                                                                                                                                 |
| Reference and candidate smoke runs | Each produced seven verified files in each of two editions. Originals unchanged.                                                                                          |
| Installed candidate                | 71 tests passed with no skips. The 11 new contracts passed a second time. The scenario method runs five cases twice in fresh roots.                                       |
| CLI                                | Both entry points passed six cases each. All 16 commands exposed the expected minimum options. Parsed all 15 stage and scope combinations.                                |
| Synthetic album runs               | Ten runs delivered 20 PDFs with matching review digests. No changed originals. Negative controls detected reversed or missing captures, changed scope and damaged copies. |

The [fixture manifest](../../tests/contracts/expected/v1.json) provides the input recipe. Expected sequences are capture order, independent of file creation order. Album runs disable native vision observations to isolate chronology, selection and delivery. These tests do not measure visual understanding or recognition of weddings and other activities.

| Scenario           | Unique captures per run | Distinct dates | Evidence                                           |
| ------------------ | ----------------------- | -------------- | -------------------------------------------------- |
| H01 · Hiking       | 2                       | 2              | No spoken markers required                         |
| W01 · Wedding      | 4                       | 2              | Three moments before midnight and one after        |
| V01 · Vacation     | 4                       | 1              | Camera B and A interleaved by capture time         |
| B01 · Birthday     | 3                       | 1              | One additional exact copy excluded from candidates |
| U01 · Unclassified | 1                       | 1              | No domain label or configuration                   |

The first comparator treated a timestamp with six zero fractional digits as different from the same whole second. Parsing and serializing ISO timestamps now preserves nonzero fractions and ignores that formatting difference. The runtime was unchanged. OpenCV also emitted target-selection warnings on this host without failing assertions.

## Reproduce

From the checkout with its editable installation, run the following commands. For an isolated reference run, extract the pinned revision into a fresh temporary directory, change to that directory, set its absolute path as `PYTHONPATH` and use the same environment's Python. Run the dependency check, original unit suite and smoke test there. The new contract suite exists only in the R0 worktree.

```sh
source .venv/bin/activate
export HF_HUB_OFFLINE=1
python -m pip check
python -m unittest discover -s tests/contracts -t tests -v
python scripts/check_r0.py --smoke
ruff check .
```

## Measurements and scope

The pre-commit macOS wheel run used Python 3.12.16 and PyAV 19.1.0 in a separate environment. The source archive and wheel passed strict package checks. The installed command ran outside the checkout. The full run took 34.561 seconds. The CI summary binds results to the pushed SHA. Local measurements describe the working tree based on `53b810b`.

| Dimension    | Per two-day run, repeated twice                                                                                                                   | Interpretation                                                                                                                             |
| ------------ | ------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------ |
| Narrative    | 2 of 2 eligible dates, two distinct reel selections                                                                                               | Coverage only. Viewer engagement remains unmeasured.                                                                                       |
| Visual       | 4 of 4 MP4s at 1920 × 1080, 30 fps, 540 decoded frames total, zero priority findings                                                              | [Film tests](../../tests/test_film_review.py) distinguish persistent borders from fades and exercise obstruction detection.                |
| Audio        | Three audible products and one silent product. Maximum decoded duration difference 0 ms, limit one frame at 30 fps                                | The offline test distinguishes missing speech evidence from silence. Its bilingual marker is synthetic.                                    |
| Authenticity | 6 of 6 references matched their source, day and time bounds                                                                                       | No real dialogue or quote accuracy measurement.                                                                                            |
| Delivery     | 7 of 7 files in each of two editions, two structurally checked PDFs, four videos and one readable ZIP per edition. All original hashes preserved. | [Scoped runs](../../tests/contracts/test_products.py) also check unreadable media, symlink exclusion and preservation of earlier editions. |

Plan took 1.218 and 1.216 seconds. Review took 3.993 seconds both times. Maximum workspace sizes at stage boundaries were 4,342,602 and 4,342,599 bytes. Transient scratch peaks, process memory and accelerator utilization were unmeasured. Caches were not flushed between runs. These samples establish no performance budget.

The network guard covers the Python planning calls under test. Native processes and system-wide egress remain outside this measurement. No provider account, external publication or real private collection was used. R3 owns runtime enforcement.

## Manual skill exercise

Using the W01 fixture, request an album spanning midnight in the same working directory. Run `memory-curator create "$collection" --only albums --stage plan` and inspect the printed workspace. The sheet mapped `p00001` through `p00004` to `A/01.jpg` through `A/04.jpg`. The last two captures crossed from 23:55 to 00:05. Edit the album draft title to “Across Midnight” and subtitle to “FOUR MOMENTS”. Repeat the command with `--stage review`. All five Complete and three Highlights pages were inspected before `--stage deliver`. Both PDFs in Edition 01 matched their reviewed SHA-256 digests. This checks the handoff on synthetic imagery. Real wedding storytelling remains unevaluated.

## Maintainer decision

**Accepted for R1.** The repository maintainer approved [`55af2a568f956754d600f33808fe6792a1b7f1f5`](https://github.com/arunwagle/MemoryCuratorRepo/commit/55af2a568f956754d600f33808fe6792a1b7f1f5) in this project conversation. The [GitHub Actions run](https://github.com/arunwagle/MemoryCuratorRepo/actions/runs/52224946661) passed all six base jobs, the release build and the aggregate R0 gate. Fixture v1 establishes the initial expectations against `acebf7f`. No prior baseline was overwritten. The measurement limits above remain open, including host-level egress verification in R1. This decision authorizes the next design phase. Repository branch protection is managed separately.

For any baseline refresh, retain the prior evidence, document affected contract IDs and rationale, review the fixture and comparator diff, then rerun the complete matrix. Never regenerate expectations from the candidate automatically. Production release and external publication require separate authorization.
