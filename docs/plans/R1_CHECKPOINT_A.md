# Checkpoint A · Native feasibility

> Planning record. For what runs today, see the [private studio architecture](../v2/README.md).

[Implementation sequence](R1_IMPLEMENTATION_PLAN.md) · [Qualification rules](../release/R1_QUALIFICATION.md) · [Design pushed to main](https://github.com/arunwagle/MemoryCuratorRepo/commit/bd5ce2079a03417b8aba7dc3b6dd3834006488d8)

**Accepted for macOS arm64 feasibility only.** The maintainer accepted C01 and C02 through `39f249f` on the local branch. The Apple Silicon probe passed. Linux execution is unverified by maintainer direction. Distribution clearance and minimum host versions remain open. No installer, production worker or user database was provisioned.

## Local evidence

| Check         | Result                                                                                                                                       | Boundary                                                                                                                     |
| ------------- | -------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- |
| C01 discovery | Same 71 R0 test IDs before and after. All passed with zero skips, including the 11 contracts which also passed on repeat.                    | R0 CLI and installed wheel outside the checkout on macOS. Both full smoke runs passed.                                       |
| Registry      | 22 cases across two target names. Five registry tests passed.                                                                                | [Metadata validation](../../scripts/check_r1.py) cannot approve execution. All 22 future service cases remain unverified.    |
| C02 integrity | Six bundle tests passed, including modified inputs, wrong lock, unsafe paths and foreign CPU headers.                                        | Static packaging tests use small fixtures.                                                                                   |
| macOS arm64   | 342,882,494 bytes. Verified test signature and native headers. Two builds of the normalized ZIP produced identical bytes.                    | macOS 27.3.1 arm64. The proposed macOS 14 floor was not exercised.                                                           |
| Linux x86-64  | 411,232,809 bytes. Verified test signature and native headers for the interpreter, database tools, extensions, Temporal server and SQL tool. | Cross-packaged on macOS. No Linux code executed. No Linux dependency, CPU feature, glibc, RPC or clean-host pass is claimed. |

At this checkpoint the Linux CI jobs exercised R0 only. See the [later Linux development tests](../release/LINUX.md). They cannot qualify these local bundles.

| Target                                                   | SHA-256 of the final test ZIP                                      |
| -------------------------------------------------------- | ------------------------------------------------------------------ |
| [macOS lock](../../deploy/local/locks/macos-arm64.json)  | `d2cc47c1a41c384124d9097704cf4e53b76fb2197f00add017392c88366eb50f` |
| [Linux lock](../../deploy/local/locks/linux-x86_64.json) | `43672463e3fb4d6125be0d2de2d782e34117d0d7b133403dd636b2a2e2e52ac4` |

### What ran on the Mac

The [build tool](../../scripts/build_local_bundle.py) verified locked input hashes, assembled the archive, generated an ephemeral test signing key, checked the detached signature and compared all members with the checkout lock. The private key was discarded. This demonstrates the mechanics of signing. A public key beside its own archive provides no independent release trust.

The [probe](../../scripts/probe_local_bundle.py) used standalone CPython 3.12.16, a local wheelhouse, an offline pip dependency check, disposable PostgreSQL 16.16 with pgvector 0.6.2 and Temporal Server 1.33.0. It ran a vector distance query, initialized Temporal persistence schema 1.19 and visibility schema 1.15 and received one namespace via the Temporal SDK. The fixture stopped both services and discarded the temporary data. It exercised neither the user's originals nor an existing database.

The probe requires shared memory and loopback sockets. It uses an ephemeral local PostgreSQL administrator and a test-only loopback Temporal endpoint without authorization. Run only on an isolated development host with synthetic data. Production credentials, authenticated RPC, role separation, namespace ownership and workflow replay remain future checks. No OS-level offline assertion is made.

### Findings that affect the plan

1. The pgserver wheel lacks `btree_gin`, required by the selected visibility schema. The probe uses the Zonky PostgreSQL 16.16 binaries and only the PG16 vector library and extension files from pgserver 0.1.4. The feasibility ZIP contains the original input archives, including unused components. Review the extension version, build compatibility and redistribution rights before choosing production packages.
2. An ephemeral membership port above 32767 failed a PostgreSQL `smallint` write. The harness selects available loopback ports from 10000 through 31999. C09 must retain a valid port range and handle bind races.
3. Importing PyAV and OpenCV together produced duplicate Objective-C classes from different FFmpeg libraries. The final probe loaded PyAV separately without the warning. Production media coexistence still needs a compatible dependency selection or process boundary.
4. The [target manifest](../../deploy/local/targets.json) proposes macOS 14 arm64 and Linux x86-64 with glibc 2.35. These are candidate floors. Test on representative machines before promising support. Package metadata is an inventory, not legal clearance. Inspect bundled libraries, SciPy notices, codecs, PostgreSQL extensions and signing requirements. PostgreSQL and source archive hashes were recorded from downloaded inputs. They require independent provenance review before release.

## Reproducing the build

Use a build host with Python 3.12 and OpenSSL 3. Prepare a private cache outside the checkout. For each artifact in the selected lock, place the exact bytes from its `url` at `cache/path` using the relative `path` field. The builder consumes only a prepared cache. Example for an authorized connected build with `TARGET`, `CACHE` and a new `OUTPUT` directory path set in the shell.

```sh
python3.12 - <<'PY'
import json, os, subprocess
from pathlib import Path
target = os.environ["TARGET"]
assert target in {"macos-arm64", "linux-x86_64"}
lock = json.loads(Path(f"deploy/local/locks/{target}.json").read_text())
for item in lock["artifacts"]:
    path = Path(os.environ["CACHE"]) / item["path"]
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        subprocess.run(["curl", "--fail", "--location", "--proto", "=https",
                        "--output", str(path), item["url"]], check=True)
PY
python3.12 scripts/build_local_bundle.py "$TARGET" --cache "$CACHE" --output "$OUTPUT"
```

Append `--probe` only for an authorized disposable native run, selecting a fresh output directory. The tool rejects a mismatched host. The ZIP, detached signature, temporary public test key and summary stay outside Git. The checkout provides the test harness. The launcher and installation channel start after this checkpoint.

## Review disposition

Keep both targets in the registry. Linux execution remains required for full R1 qualification. The [C03 technology and distribution choices](C03_BOOTSTRAP_REVIEW.md) are accepted. Test signing does not grant release authority. No automatic fallback to a container, cloud host or alternate product scope.
